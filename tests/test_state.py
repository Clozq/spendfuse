from spendfuse.events import AuditRecord
from spendfuse.state import DynamoState


class FakeDynamo:
    """Minimal in-memory DynamoDB: put_item + query on pk, with pagination."""

    def __init__(self, page_size=2):
        self.items = {}
        self.page_size = page_size

    def put_item(self, TableName, Item):
        self.items[(Item["pk"]["S"], Item["sk"]["S"])] = Item

    def query(self, TableName, KeyConditionExpression, ExpressionAttributeValues,
              ExclusiveStartKey=None):
        pk = ExpressionAttributeValues[":k"]["S"]
        rows = sorted((k, v) for k, v in self.items.items() if k[0] == pk)
        start = ExclusiveStartKey or 0
        page = rows[start:start + self.page_size]
        resp = {"Items": [v for _, v in page]}
        if start + self.page_size < len(rows):
            resp["LastEvaluatedKey"] = start + self.page_size
        return resp


def test_cold_start_restores_baselines_streaks_and_cooldowns():
    db = FakeDynamo(page_size=2)
    first = DynamoState("t", db)
    for svc, rate in [("lambda", 1.0), ("ec2", 3.0), ("nat", 0.5)]:  # 3 rows -> 2 pages
        first.update_baseline(svc, rate)
    first.bump_streak("lambda")
    first.bump_streak("lambda")
    first.record_trip("velocity_cap", now=1000.0)

    cold = DynamoState("t", db)  # new container, same table
    assert cold.get_baseline("ec2") == 3.0 and cold.get_baseline("nat") == 0.5
    assert cold.bump_streak("lambda") == 3
    assert cold.in_cooldown("velocity_cap", 30, now=1000.0 + 60)


def test_audit_records_persist():
    db = FakeDynamo()
    s = DynamoState("t", db)
    s.append_audit(AuditRecord("stop_ec2", "ec2.stop_instances", "i-1", {"state": "running"},
                               applied=True, timestamp=5.0))
    assert ("audit", "5.0:i-1") in db.items
