#------------------------------------------------------------------------------
# SNS Outputs
#------------------------------------------------------------------------------
output "sns_topic_arn" {
  description = "ARN of the migration alerts SNS topic"
  value       = aws_sns_topic.migration_alerts.arn
}

output "sns_topic_name" {
  description = "Name of the migration alerts SNS topic"
  value       = aws_sns_topic.migration_alerts.name
}

#------------------------------------------------------------------------------
# Dashboard Outputs
#------------------------------------------------------------------------------
output "dashboard_name" {
  description = "Name of the CloudWatch dashboard"
  value       = aws_cloudwatch_dashboard.migration.dashboard_name
}

output "dashboard_arn" {
  description = "ARN of the CloudWatch dashboard"
  value       = aws_cloudwatch_dashboard.migration.dashboard_arn
}

#------------------------------------------------------------------------------
# Log Group Outputs
#------------------------------------------------------------------------------
output "dms_log_group_name" {
  description = "Name of the DMS log group"
  value       = aws_cloudwatch_log_group.dms.name
}

output "dms_log_group_arn" {
  description = "ARN of the DMS log group"
  value       = aws_cloudwatch_log_group.dms.arn
}

output "automation_log_group_name" {
  description = "Name of the automation log group"
  value       = aws_cloudwatch_log_group.migration_automation.name
}
