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
variable "vpc_id" {
  description = "VPC ID for security groups"
  type        = string
}

#------------------------------------------------------------------------------
# Port Configuration
#------------------------------------------------------------------------------
variable "source_db_port" {
  description = "Source database port"
  type        = number
  default     = 5432
}

variable "target_db_port" {
  description = "Target database port"
  type        = number
  default     = 5432
}

#------------------------------------------------------------------------------
# Security Group References
#------------------------------------------------------------------------------
variable "source_db_security_group_id" {
  description = "Security group ID of the source database"
  type        = string
}

variable "app_security_group_ids" {
  description = "List of application layer security group IDs"
  type        = list(string)
  default     = []
}

variable "lambda_security_group_id" {
  description = "Security group ID for Lambda functions (if pre-existing)"
  type        = string
  default     = null
}
