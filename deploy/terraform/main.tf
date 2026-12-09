terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = { source = "hashicorp/aws", version = ">= 5.0" }
  }
}

locals {
  name = var.name_prefix
  # Fuse permissions come from the generated, tested policy file. The broad
  # state/notify statement is replaced below with one scoped to our resources.
  fuse_policy = jsondecode(file("${path.module}/../iam-policy.json"))
  fuse_statements = [
    for s in local.fuse_policy.Statement : s if s.Sid != "StateAndNotify"
  ]
  break_glass_statements = var.break_glass ? [{
    Sid      = "BreakGlassDeactivateKeys"
    Effect   = "Allow"
    Action   = ["iam:UpdateAccessKey"]
    Resource = "*"
  }] : []
}

resource "aws_dynamodb_table" "state" {
  name         = "${local.name}-state"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }

  point_in_time_recovery { enabled = true }
}

resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  count     = var.alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "fuse" {
  name               = "${local.name}-role"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy" "fuse" {
  name = "${local.name}-policy"
  role = aws_iam_role.fuse.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(local.fuse_statements, local.break_glass_statements, [
      {
        Sid      = "StateScoped"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:Query"]
        Resource = aws_dynamodb_table.state.arn
      },
      {
        Sid      = "NotifyScoped"
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = aws_sns_topic.alerts.arn
      },
    ])
  })
}

resource "aws_iam_role_policy_attachment" "logs" {
  role       = aws_iam_role.fuse.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_cloudwatch_log_group" "fuse" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 90
}

resource "aws_lambda_function" "fuse" {
  function_name    = local.name
  role             = aws_iam_role.fuse.arn
  runtime          = "python3.12"
  handler          = "spendfuse.handler.lambda_handler"
  filename         = var.lambda_zip
  source_code_hash = filebase64sha256(var.lambda_zip)
  timeout          = 120
  memory_size      = 256
  # One evaluation at a time; the fuse must never race itself.
  reserved_concurrent_executions = 1

  environment {
    variables = {
      SPENDFUSE_CONFIG        = "spendfuse.yml"
      SPENDFUSE_TABLE         = aws_dynamodb_table.state.name
      SPENDFUSE_CE_POLL_HOURS = tostring(var.cost_explorer_poll_hours)
      SLACK_WEBHOOK           = var.slack_webhook
    }
  }

  depends_on = [aws_cloudwatch_log_group.fuse, aws_iam_role_policy_attachment.logs]
}

resource "aws_cloudwatch_event_rule" "tick" {
  name                = "${local.name}-tick"
  schedule_expression = "rate(5 minutes)"
}

resource "aws_cloudwatch_event_target" "tick" {
  rule = aws_cloudwatch_event_rule.tick.name
  arn  = aws_lambda_function.fuse.arn
}

# ---- Dead-man's switch: a fuse that silently stopped is worse than no fuse ----

resource "aws_cloudwatch_metric_alarm" "fuse_errors" {
  alarm_name          = "${local.name}-errors"
  alarm_description   = "SpendFuse is failing. You are NOT protected until this clears."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.fuse.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "fuse_silent" {
  alarm_name          = "${local.name}-silent"
  alarm_description   = "SpendFuse has not run for 15 minutes. You are NOT protected."
  namespace           = "AWS/Lambda"
  metric_name         = "Invocations"
  dimensions          = { FunctionName = aws_lambda_function.fuse.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_log_metric_filter" "degraded" {
  name           = "${local.name}-degraded"
  log_group_name = aws_cloudwatch_log_group.fuse.name
  pattern        = "\"spendfuse_degraded\""
  metric_transformation {
    name      = "Degraded"
    namespace = "SpendFuse"
    value     = "1"
  }
}

resource "aws_cloudwatch_metric_alarm" "fuse_degraded" {
  alarm_name          = "${local.name}-degraded"
  alarm_description   = "SpendFuse is running with partial visibility (a collector, notifier or Cost Explorer is failing). Check the function logs."
  namespace           = "SpendFuse"
  metric_name         = "Degraded"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 3
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# ---- Read-only policy for AI agents using the MCP server (--status-table) ----
# Query only. An agent must never be able to write the table: it could re-arm the fuse.

resource "aws_iam_policy" "agent_status_reader" {
  name = "${local.name}-agent-status-reader"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadFuseStatusOnly"
      Effect   = "Allow"
      Action   = ["dynamodb:Query"]
      Resource = aws_dynamodb_table.state.arn
    }]
  })
}

resource "aws_lambda_permission" "events" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.fuse.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.tick.arn
}
