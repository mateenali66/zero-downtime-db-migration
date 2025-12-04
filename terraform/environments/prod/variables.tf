#------------------------------------------------------------------------------
# Project Configuration
#------------------------------------------------------------------------------
variable "project" {
  description = "Project name"
  type        = string
  default     = "db-migration"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "prod"
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "tags" {
  description = "Additional tags"
  type        = map(string)
  default     = {}
}

#------------------------------------------------------------------------------
# Network Configuration
#------------------------------------------------------------------------------
variable "vpc_id" {
  description = "VPC ID for the migration"
  type        = string
}

variable "source_db_security_group_id" {
  description = "Security group ID of the source database"
  type        = string
}

variable "app_security_group_ids" {
  description = "List of application security group IDs that need Aurora access"
  type        = list(string)
  default     = []
}

#------------------------------------------------------------------------------
# Encryption
#------------------------------------------------------------------------------
variable "kms_key_alias" {
  description = "KMS key alias for encryption"
  type        = string
  default     = "alias/aws/rds"
}

#------------------------------------------------------------------------------
# Source Database
#------------------------------------------------------------------------------
variable "source_db_host" {
  description = "Source PostgreSQL host"
  type        = string
}

variable "source_db_username" {
  description = "Source database username"
  type        = string
  sensitive   = true
}

variable "source_db_password" {
  description = "Source database password"
  type        = string
  sensitive   = true
}

#------------------------------------------------------------------------------
# Target Database (Aurora)
#------------------------------------------------------------------------------
variable "database_name" {
  description = "Database name (same for source and target)"
  type        = string
}

variable "aurora_master_username" {
  description = "Aurora master username"
  type        = string
  sensitive   = true
}

variable "aurora_master_password" {
  description = "Aurora master password"
  type        = string
  sensitive   = true
}

#------------------------------------------------------------------------------
# Alerting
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
