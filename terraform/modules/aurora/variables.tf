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

variable "tags" {
  description = "Additional tags for resources"
  type        = map(string)
  default     = {}
}

#------------------------------------------------------------------------------
# Network Configuration
#------------------------------------------------------------------------------
variable "subnet_ids" {
  description = "List of subnet IDs for Aurora cluster"
  type        = list(string)
}

variable "security_group_ids" {
  description = "List of security group IDs for Aurora"
  type        = list(string)
}

#------------------------------------------------------------------------------
# Database Configuration
#------------------------------------------------------------------------------
variable "database_name" {
  description = "Name of the default database"
  type        = string
}

variable "master_username" {
  description = "Master username for the database"
  type        = string
  sensitive   = true
}

variable "master_password" {
  description = "Master password for the database"
  type        = string
  sensitive   = true
}

variable "engine_version" {
  description = "Aurora PostgreSQL engine version"
  type        = string
  default     = "15.4"
}

variable "parameter_group_family" {
  description = "Aurora PostgreSQL parameter group family"
  type        = string
  default     = "aurora-postgresql15"
}

#------------------------------------------------------------------------------
# Instance Configuration
#------------------------------------------------------------------------------
variable "instance_class" {
  description = "Instance class for writer instance"
  type        = string
  default     = "db.r6g.4xlarge"
}

variable "reader_instance_class" {
  description = "Instance class for reader instances"
  type        = string
  default     = "db.r6g.2xlarge"
}

variable "reader_count" {
  description = "Number of reader instances"
  type        = number
  default     = 2
}

#------------------------------------------------------------------------------
# Serverless v2 Configuration
#------------------------------------------------------------------------------
variable "enable_serverless_v2" {
  description = "Enable Aurora Serverless v2"
  type        = bool
  default     = false
}

variable "serverless_min_capacity" {
  description = "Minimum ACU capacity for Serverless v2"
  type        = number
  default     = 0.5
}

variable "serverless_max_capacity" {
  description = "Maximum ACU capacity for Serverless v2"
  type        = number
  default     = 128
}

#------------------------------------------------------------------------------
# Backup Configuration
#------------------------------------------------------------------------------
variable "backup_retention_days" {
  description = "Number of days to retain backups"
  type        = number
  default     = 7
}

variable "backup_window" {
  description = "Preferred backup window"
  type        = string
  default     = "03:00-04:00"
}

variable "maintenance_window" {
  description = "Preferred maintenance window"
  type        = string
  default     = "sun:05:00-sun:06:00"
}

#------------------------------------------------------------------------------
# Security Configuration
#------------------------------------------------------------------------------
variable "kms_key_arn" {
  description = "KMS key ARN for encryption"
  type        = string
  default     = null
}

variable "deletion_protection" {
  description = "Enable deletion protection"
  type        = bool
  default     = true
}

#------------------------------------------------------------------------------
# Monitoring Configuration
#------------------------------------------------------------------------------
variable "monitoring_interval" {
  description = "Enhanced monitoring interval in seconds (0, 1, 5, 10, 15, 30, 60)"
  type        = number
  default     = 60
}

variable "max_connections_threshold" {
  description = "Threshold for max connections alarm"
  type        = number
  default     = 1000
}

variable "alarm_sns_topic_arns" {
  description = "List of SNS topic ARNs for alarm notifications"
  type        = list(string)
  default     = []
}
