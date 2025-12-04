#------------------------------------------------------------------------------
# AWS DMS Replication Instance and Tasks
# Zero-downtime migration from PostgreSQL to Aurora PostgreSQL
#------------------------------------------------------------------------------

locals {
  name_prefix = "${var.project}-${var.environment}"
}

#------------------------------------------------------------------------------
# DMS Replication Subnet Group
#------------------------------------------------------------------------------
resource "aws_dms_replication_subnet_group" "this" {
  replication_subnet_group_id          = "${local.name_prefix}-dms-subnet-group"
  replication_subnet_group_description = "DMS subnet group for ${var.project}"
  subnet_ids                           = var.subnet_ids

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-dms-subnet-group"
  })
}

#------------------------------------------------------------------------------
# DMS Replication Instance
#------------------------------------------------------------------------------
resource "aws_dms_replication_instance" "this" {
  replication_instance_id     = "${local.name_prefix}-dms-instance"
  replication_instance_class  = var.replication_instance_class
  allocated_storage           = var.allocated_storage
  engine_version              = var.engine_version
  multi_az                    = var.multi_az
  publicly_accessible         = false
  auto_minor_version_upgrade  = true
  allow_major_version_upgrade = false

  replication_subnet_group_id = aws_dms_replication_subnet_group.this.id
  vpc_security_group_ids      = var.security_group_ids

  kms_key_arn = var.kms_key_arn

  preferred_maintenance_window = var.maintenance_window

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-dms-instance"
  })

  depends_on = [aws_dms_replication_subnet_group.this]
}

#------------------------------------------------------------------------------
# Source Endpoint (PostgreSQL)
#------------------------------------------------------------------------------
resource "aws_dms_endpoint" "source" {
  endpoint_id   = "${local.name_prefix}-source-postgres"
  endpoint_type = "source"
  engine_name   = "postgres"

  server_name   = var.source_db_host
  port          = var.source_db_port
  database_name = var.source_db_name
  username      = var.source_db_username
  password      = var.source_db_password

  ssl_mode = var.ssl_mode

  extra_connection_attributes = join(";", [
    "heartbeatEnable=true",
    "heartbeatFrequency=5",
    "pluginName=pglogical",
    "slotName=${local.name_prefix}_slot",
  ])

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-source-endpoint"
  })
}

#------------------------------------------------------------------------------
# Target Endpoint (Aurora PostgreSQL)
#------------------------------------------------------------------------------
resource "aws_dms_endpoint" "target" {
  endpoint_id   = "${local.name_prefix}-target-aurora"
  endpoint_type = "target"
  engine_name   = "aurora-postgresql"

  server_name   = var.target_db_host
  port          = var.target_db_port
  database_name = var.target_db_name
  username      = var.target_db_username
  password      = var.target_db_password

  ssl_mode = var.ssl_mode

  extra_connection_attributes = join(";", [
    "maxFileSize=1048576",
    "parallelLoadThreads=8",
    "executeTimeout=3600",
  ])

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-target-endpoint"
  })
}

#------------------------------------------------------------------------------
# DMS Replication Task - Full Load + CDC
#------------------------------------------------------------------------------
resource "aws_dms_replication_task" "full_load_cdc" {
  replication_task_id       = "${local.name_prefix}-full-load-cdc"
  migration_type            = "full-load-and-cdc"
  replication_instance_arn  = aws_dms_replication_instance.this.replication_instance_arn
  source_endpoint_arn       = aws_dms_endpoint.source.endpoint_arn
  target_endpoint_arn       = aws_dms_endpoint.target.endpoint_arn
  table_mappings            = var.table_mappings
  replication_task_settings = var.task_settings

  start_replication_task = false  # Manual start for safety

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-replication-task"
  })

  depends_on = [
    aws_dms_replication_instance.this,
    aws_dms_endpoint.source,
    aws_dms_endpoint.target,
  ]
}

#------------------------------------------------------------------------------
# CloudWatch Alarms for DMS Monitoring
#------------------------------------------------------------------------------
resource "aws_cloudwatch_metric_alarm" "replication_lag" {
  alarm_name          = "${local.name_prefix}-dms-replication-lag"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CDCLatencyTarget"
  namespace           = "AWS/DMS"
  period              = 60
  statistic           = "Average"
  threshold           = var.replication_lag_threshold_seconds
  alarm_description   = "DMS replication lag exceeds ${var.replication_lag_threshold_seconds} seconds"

  dimensions = {
    ReplicationInstanceIdentifier = aws_dms_replication_instance.this.replication_instance_id
    ReplicationTaskIdentifier     = aws_dms_replication_task.full_load_cdc.replication_task_id
  }

  alarm_actions = var.alarm_sns_topic_arns
  ok_actions    = var.alarm_sns_topic_arns

  tags = var.tags
}

resource "aws_cloudwatch_metric_alarm" "task_errors" {
  alarm_name          = "${local.name_prefix}-dms-task-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "TablesErrored"
  namespace           = "AWS/DMS"
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "DMS task has errored tables"

  dimensions = {
    ReplicationInstanceIdentifier = aws_dms_replication_instance.this.replication_instance_id
    ReplicationTaskIdentifier     = aws_dms_replication_task.full_load_cdc.replication_task_id
  }

  alarm_actions = var.alarm_sns_topic_arns

  tags = var.tags
}

resource "aws_cloudwatch_metric_alarm" "cpu_utilization" {
  alarm_name          = "${local.name_prefix}-dms-cpu-high"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "CPUUtilization"
  namespace           = "AWS/DMS"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  alarm_description   = "DMS instance CPU utilization above 80%"

  dimensions = {
    ReplicationInstanceIdentifier = aws_dms_replication_instance.this.replication_instance_id
  }

  alarm_actions = var.alarm_sns_topic_arns

  tags = var.tags
}

resource "aws_cloudwatch_metric_alarm" "freeable_memory" {
  alarm_name          = "${local.name_prefix}-dms-memory-low"
  comparison_operator = "LessThanThreshold"
  evaluation_periods  = 2
  metric_name         = "FreeableMemory"
  namespace           = "AWS/DMS"
  period              = 300
  statistic           = "Average"
  threshold           = 1073741824  # 1GB in bytes
  alarm_description   = "DMS instance freeable memory below 1GB"

  dimensions = {
    ReplicationInstanceIdentifier = aws_dms_replication_instance.this.replication_instance_id
  }

  alarm_actions = var.alarm_sns_topic_arns

  tags = var.tags
}
