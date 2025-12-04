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
  description = "List of subnet IDs for DMS replication instance"
  type        = list(string)
}

variable "security_group_ids" {
  description = "List of security group IDs for DMS"
  type        = list(string)
}

#------------------------------------------------------------------------------
# DMS Instance Configuration
#------------------------------------------------------------------------------
variable "replication_instance_class" {
  description = "DMS replication instance class"
  type        = string
  default     = "dms.r5.4xlarge"
}

variable "allocated_storage" {
  description = "Allocated storage in GB for DMS instance"
  type        = number
  default     = 500
}

variable "engine_version" {
  description = "DMS engine version"
  type        = string
  default     = "3.5.2"
}

variable "multi_az" {
  description = "Enable Multi-AZ for DMS instance"
  type        = bool
  default     = true
}

variable "maintenance_window" {
  description = "Preferred maintenance window"
  type        = string
  default     = "sun:05:00-sun:06:00"
}

variable "kms_key_arn" {
  description = "KMS key ARN for encryption"
  type        = string
  default     = null
}

#------------------------------------------------------------------------------
# Source Database Configuration
#------------------------------------------------------------------------------
variable "source_db_host" {
  description = "Source PostgreSQL host"
  type        = string
}

variable "source_db_port" {
  description = "Source PostgreSQL port"
  type        = number
  default     = 5432
}

variable "source_db_name" {
  description = "Source database name"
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
# Target Database Configuration
#------------------------------------------------------------------------------
variable "target_db_host" {
  description = "Target Aurora PostgreSQL host"
  type        = string
}

variable "target_db_port" {
  description = "Target Aurora PostgreSQL port"
  type        = number
  default     = 5432
}

variable "target_db_name" {
  description = "Target database name"
  type        = string
}

variable "target_db_username" {
  description = "Target database username"
  type        = string
  sensitive   = true
}

variable "target_db_password" {
  description = "Target database password"
  type        = string
  sensitive   = true
}

#------------------------------------------------------------------------------
# Migration Configuration
#------------------------------------------------------------------------------
variable "ssl_mode" {
  description = "SSL mode for database connections"
  type        = string
  default     = "require"
}

variable "table_mappings" {
  description = "JSON table mappings for DMS task"
  type        = string
  default     = <<EOF
{
  "rules": [
    {
      "rule-type": "selection",
      "rule-id": "1",
      "rule-name": "include-all-tables",
      "object-locator": {
        "schema-name": "public",
        "table-name": "%"
      },
      "rule-action": "include"
    }
  ]
}
EOF
}

variable "task_settings" {
  description = "JSON task settings for DMS task"
  type        = string
  default     = <<EOF
{
  "TargetMetadata": {
    "SupportLobs": true,
    "FullLobMode": false,
    "LobChunkSize": 64,
    "LimitedSizeLobMode": true,
    "LobMaxSize": 32768,
    "BatchApplyEnabled": true,
    "ParallelLoadThreads": 8,
    "ParallelLoadBufferSize": 500
  },
  "FullLoadSettings": {
    "TargetTablePrepMode": "TRUNCATE_BEFORE_LOAD",
    "CreatePkAfterFullLoad": false,
    "TransactionConsistencyTimeout": 600,
    "MaxFullLoadSubTasks": 8,
    "CommitRate": 50000
  },
  "Logging": {
    "EnableLogging": true,
    "LogComponents": [
      {"Id": "SOURCE_UNLOAD", "Severity": "LOGGER_SEVERITY_DEFAULT"},
      {"Id": "SOURCE_CAPTURE", "Severity": "LOGGER_SEVERITY_DEFAULT"},
      {"Id": "TARGET_LOAD", "Severity": "LOGGER_SEVERITY_DEFAULT"},
      {"Id": "TARGET_APPLY", "Severity": "LOGGER_SEVERITY_DEFAULT"}
    ],
    "CloudWatchLogGroup": null,
    "CloudWatchLogStream": null
  },
  "ControlTablesSettings": {
    "historyTimeslotInMinutes": 5,
    "HistoryStateLogEnabled": true,
    "HistoryStatePurgeEnabled": true
  },
  "StreamBufferSettings": {
    "StreamBufferCount": 3,
    "StreamBufferSizeInMB": 8
  },
  "ChangeProcessingTuning": {
    "BatchApplyPreserveTransaction": true,
    "BatchApplyTimeoutMin": 1,
    "BatchApplyTimeoutMax": 30,
    "BatchSplitSize": 0,
    "MinTransactionSize": 1000,
    "CommitTimeout": 1,
    "MemoryLimitTotal": 1024,
    "MemoryKeepTime": 60,
    "StatementCacheSize": 50
  },
  "ErrorBehavior": {
    "DataErrorPolicy": "LOG_ERROR",
    "DataTruncationErrorPolicy": "LOG_ERROR",
    "DataErrorEscalationPolicy": "SUSPEND_TABLE",
    "DataErrorEscalationCount": 50,
    "TableErrorPolicy": "SUSPEND_TABLE",
    "TableErrorEscalationPolicy": "STOP_TASK",
    "TableErrorEscalationCount": 5,
    "RecoverableErrorCount": 0,
    "RecoverableErrorInterval": 5,
    "RecoverableErrorThrottling": true,
    "RecoverableErrorThrottlingMax": 1800,
    "ApplyErrorDeletePolicy": "IGNORE_RECORD",
    "ApplyErrorInsertPolicy": "LOG_ERROR",
    "ApplyErrorUpdatePolicy": "LOG_ERROR",
    "ApplyErrorEscalationPolicy": "LOG_ERROR",
    "ApplyErrorEscalationCount": 0,
    "FullLoadIgnoreConflicts": true
  },
  "ValidationSettings": {
    "EnableValidation": true,
    "ThreadCount": 5,
    "PartitionSize": 10000,
    "FailureMaxCount": 1000,
    "RecordFailureDelayInMinutes": 5,
    "RecordSuspendDelayInMinutes": 30,
    "MaxKeyColumnSize": 8096,
    "TableFailureMaxCount": 10000
  }
}
EOF
}

#------------------------------------------------------------------------------
# Monitoring Configuration
#------------------------------------------------------------------------------
variable "replication_lag_threshold_seconds" {
  description = "Threshold in seconds for replication lag alarm"
  type        = number
  default     = 60
}

variable "alarm_sns_topic_arns" {
  description = "List of SNS topic ARNs for alarm notifications"
  type        = list(string)
  default     = []
}
