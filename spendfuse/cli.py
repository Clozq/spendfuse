"""spendfuse CLI.

  validate    check a spendfuse.yml
  simulate    offline runaway demo (no AWS)
  status      show the fuse status (deployed table or status file)
  rearm       clear a tripped fuse (does not undo actions)
  restore     undo the actions the fuse took (from the table or a JSONL audit file)
  mcp         run the MCP budget server for AI agents
  iam-policy  print the least-privilege IAM policy
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Callable, List, Optional

from . import __version__

# Overridable in tests; returns a boto3-style client for a service name.
client_factory: Optional[Callable[[str], object]] = None


def _client(name: str):
    if client_factory is not None:
        return client_factory(name)
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError as exc:
        raise SystemExit("this command needs boto3: pip install 'spendfuse[aws]'") from exc
    return boto3.client(name)


def _cmd_validate(args: argparse.Namespace) -> int:
    from .config import ConfigError, load_config

    try:
        cfg = load_config(args.config)
    except (ConfigError, OSError) as exc:
        print(f"invalid: {exc}", file=sys.stderr)
        return 1
    print(f"ok: mode={cfg.response.mode} monthly_cap=${cfg.budget.monthly_cap:.2f} "
          f"velocity_cap=${cfg.budget.hourly_velocity_cap:.2f}/hr "
          f"ladder={[lvl.name.lower() for lvl in cfg.response.ladder]} "
          f"targeting={cfg.response.targeting}")
    if cfg.response.dry_run:
        print("note: dry-run mode — SpendFuse will report, not act. Set response.mode: enforce to arm.")
    return 0


def _cmd_simulate(args: argparse.Namespace) -> int:
    from . import simulator
    from .config import load_config

    cfg = load_config(args.config) if args.config else None
    sim = simulator.run(config=cfg, growth_per_window=args.growth)
    print(simulator.render(sim))
    if args.status_out:
        simulator.write_status(sim, args.status_out)
        print(f"\nstatus snapshot written to {args.status_out} (feed it to `spendfuse mcp`)")
    return 0 if sim.detected_minute is not None else 2


def _table_state(table: str):
    from .state import DynamoState

    return DynamoState(table, _client("dynamodb"))


def _read_status_file(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _cmd_status(args: argparse.Namespace) -> int:
    status = _table_state(args.table).get_status() if args.table else _read_status_file(args.status_file)
    if not status:
        print("no status found — is the fuse deployed and running?", file=sys.stderr)
        return 1
    print(json.dumps(status, indent=2))
    return 0


def _cmd_rearm(args: argparse.Namespace) -> int:
    if args.table:
        from .engine import rearm

        cleared = rearm(_table_state(args.table))
    else:
        status = _read_status_file(args.status_file)
        if status is None:
            print(f"cannot read {args.status_file}", file=sys.stderr)
            return 1
        cleared = {"reason": status.get("trip_reason")} if status.get("tripped") else None
        status.update(tripped=False, trip_reason=None, trip_level=None, tripped_since=None)
        with open(args.status_file, "w", encoding="utf-8") as fh:
            json.dump(status, fh, indent=2)
    if cleared:
        print(f"re-armed (was tripped: {cleared.get('reason')}). "
              "Actions taken are still in place: run `spendfuse restore` to undo them.")
    else:
        print("fuse was not tripped; nothing to re-arm")
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    from .events import AuditRecord
    from .responder import SafeCaller, restore

    if args.table:
        records = _table_state(args.table).load_audit()
    else:
        with open(args.audit_file, "r", encoding="utf-8") as fh:
            records = [AuditRecord(**json.loads(line)) for line in fh if line.strip()]
    applied = [r for r in records if r.applied]
    if args.preview or not applied:
        for r in sorted(applied, key=lambda r: -r.timestamp):
            print(f"would revert: {r.action} on {r.resource_id} -> {r.prior_state}")
        print(f"{len(applied)} change(s) to revert")
        return 0
    clients = {name: _client(name) for name in ("lambda", "ec2", "autoscaling", "iam")}
    failures: List[str] = []
    count = restore(SafeCaller(clients, dry_run=False), records,
                    on_error=lambda rec, exc: failures.append(f"{rec.resource_id}: {exc}"))
    print(f"restored {count} change(s)")
    for f in failures:
        print(f"FAILED {f}", file=sys.stderr)
    return 1 if failures else 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import McpServer, dynamo_status_provider, file_status_provider

    provider = (dynamo_status_provider(args.status_table, _client("dynamodb"))
                if args.status_table else file_status_provider(args.status_file))
    McpServer(provider, ledger_path=args.ledger).serve()
    return 0


def _cmd_iam_policy(args: argparse.Namespace) -> int:
    from .iam import policy_json

    sys.stdout.write(policy_json(break_glass=args.break_glass))
    return 0


def _source(p: argparse.ArgumentParser, file_flag: str, file_help: str) -> None:
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--table", help="the deployed fuse's DynamoDB state table")
    group.add_argument(file_flag, help=file_help)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="spendfuse", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"spendfuse {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("validate", help="validate a spendfuse.yml")
    p.add_argument("config")
    p.set_defaults(fn=_cmd_validate)

    p = sub.add_parser("simulate", help="run the offline runaway-loop simulator")
    p.add_argument("--config", help="spendfuse.yml (default: built-in demo config)")
    p.add_argument("--growth", type=float, default=1.6, help="runaway growth per 5-min window")
    p.add_argument("--status-out", help="write the final fuse status JSON here")
    p.set_defaults(fn=_cmd_simulate)

    p = sub.add_parser("status", help="show the fuse status")
    _source(p, "--status-file", "a status JSON file (e.g. from simulate)")
    p.set_defaults(fn=_cmd_status)

    p = sub.add_parser("rearm", help="clear a tripped fuse (does not undo actions)")
    _source(p, "--status-file", "a status JSON file (e.g. from simulate)")
    p.set_defaults(fn=_cmd_rearm)

    p = sub.add_parser("restore", help="undo the actions the fuse took")
    _source(p, "--audit-file", "a JSONL audit log")
    p.add_argument("--preview", action="store_true", help="list what would be reverted; change nothing")
    p.set_defaults(fn=_cmd_restore)

    p = sub.add_parser("mcp", help="run the MCP budget server on stdio")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--status-table", help="read live status from the deployed fuse's table")
    g.add_argument("--status-file", help="read status from a JSON file")
    p.add_argument("--ledger", help="append every decision to this JSONL file")
    p.set_defaults(fn=_cmd_mcp)

    p = sub.add_parser("iam-policy", help="print the least-privilege IAM policy")
    p.add_argument("--break-glass", action="store_true", help="include iam:UpdateAccessKey")
    p.set_defaults(fn=_cmd_iam_policy)

    args = parser.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
