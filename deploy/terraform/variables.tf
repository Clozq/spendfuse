variable "name_prefix" {
  description = "Prefix for every resource SpendFuse creates."
  type        = string
  default     = "spendfuse"
}

variable "lambda_zip" {
  description = "Path to the zip built by scripts/build_lambda.sh (bundles your spendfuse.yml)."
  type        = string
  default     = "../../dist/spendfuse-lambda.zip"
}

variable "slack_webhook" {
  description = "Slack incoming webhook URL; referenced as $${SLACK_WEBHOOK} in spendfuse.yml."
  type        = string
  default     = ""
  sensitive   = true
}

variable "alert_email" {
  description = "Optional email subscribed to the SNS alert topic."
  type        = string
  default     = ""
}

variable "cost_explorer_poll_hours" {
  description = "Hours between Cost Explorer polls (each call is billed ~$0.01)."
  type        = number
  default     = 6
}

variable "break_glass" {
  description = "Grant iam:UpdateAccessKey so the break-glass level can deactivate listed keys."
  type        = bool
  default     = false
}
