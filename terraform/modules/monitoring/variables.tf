#------------------------------------------------------------------------------
# Project Configuration
#------------------------------------------------------------------------------
variable "project" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
}

variable "aws_region" {
  description = "AWS region"
  type        = string
}

variable "tags" {
  description = "Additional tags for resources"
  type        = map(string)
  default     = {}
}

#------------------------------------------------------------------------------
# Resource References
#------------------------------------------------------------------------------
variable "dms_instance_id" {
  description = "DMS replication instance identifier"
  type        = string
}

variable "dms_task_id" {
  description = "DMS replication task identifier"
  type        = string
}

variable "aurora_cluster_id" {
  description = "Aurora cluster identifier"
  type        = string
}

#------------------------------------------------------------------------------
# Alert Configuration
#------------------------------------------------------------------------------
variable "alert_emails" {
  description = "List of email addresses for alerts"
  type        = list(string)
  default     = []
}

variable "slack_webhook_url" {
  description = "Slack webhook URL for alerts"
  type        = string
  default     = null
  sensitive   = true
}

#------------------------------------------------------------------------------
# Logging Configuration
#------------------------------------------------------------------------------
variable "log_retention_days" {
  description = "CloudWatch log retention in days"
  type        = number
  default     = 30
}
