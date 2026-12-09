output "function_name" {
  value = aws_lambda_function.fuse.function_name
}

output "state_table" {
  value = aws_dynamodb_table.state.name
}

output "agent_status_reader_policy_arn" {
  description = "Attach to your AI agent's role so `spendfuse mcp --status-table` can read live status (read-only)."
  value       = aws_iam_policy.agent_status_reader.arn
}

output "alert_topic_arn" {
  description = "Set this as notify.sns_topic in spendfuse.yml to receive SNS/email alerts."
  value       = aws_sns_topic.alerts.arn
}
