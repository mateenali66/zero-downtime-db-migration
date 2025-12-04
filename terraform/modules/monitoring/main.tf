#------------------------------------------------------------------------------
# Monitoring Infrastructure for Database Migration
# CloudWatch dashboards, alarms, and SNS notifications
#------------------------------------------------------------------------------

locals {
  name_prefix = "${var.project}-${var.environment}"
}

#------------------------------------------------------------------------------
# SNS Topic for Alerts
#------------------------------------------------------------------------------
resource "aws_sns_topic" "migration_alerts" {
  name = "${local.name_prefix}-migration-alerts"

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-migration-alerts"
  })
}

resource "aws_sns_topic_subscription" "email" {
  for_each = toset(var.alert_emails)

  topic_arn = aws_sns_topic.migration_alerts.arn
  protocol  = "email"
  endpoint  = each.value
}

resource "aws_sns_topic_subscription" "slack" {
  count = var.slack_webhook_url != null ? 1 : 0

  topic_arn = aws_sns_topic.migration_alerts.arn
  protocol  = "https"
  endpoint  = var.slack_webhook_url
}

#------------------------------------------------------------------------------
# CloudWatch Dashboard
#------------------------------------------------------------------------------
resource "aws_cloudwatch_dashboard" "migration" {
  dashboard_name = "${local.name_prefix}-db-migration"

  dashboard_body = jsonencode({
    widgets = [
      # Header
      {
        type   = "text"
        x      = 0
        y      = 0
        width  = 24
        height = 1
        properties = {
          markdown = "# Database Migration Dashboard - ${var.project} (${var.environment})"
        }
      },
      # DMS Replication Status
      {
        type   = "metric"
        x      = 0
        y      = 1
        width  = 8
        height = 6
        properties = {
          title  = "DMS Replication Lag"
          region = var.aws_region
          metrics = [
            ["AWS/DMS", "CDCLatencyTarget", "ReplicationInstanceIdentifier", var.dms_instance_id, "ReplicationTaskIdentifier", var.dms_task_id, { stat = "Average", period = 60 }],
            [".", "CDCLatencySource", ".", ".", ".", ".", { stat = "Average", period = 60 }]
          ]
          view    = "timeSeries"
          stacked = false
          yAxis = {
            left = {
              min   = 0
              label = "Seconds"
            }
          }
        }
      },
      {
        type   = "metric"
        x      = 8
        y      = 1
        width  = 8
        height = 6
        properties = {
          title  = "DMS Tables Status"
          region = var.aws_region
          metrics = [
            ["AWS/DMS", "TablesLoaded", "ReplicationInstanceIdentifier", var.dms_instance_id, "ReplicationTaskIdentifier", var.dms_task_id],
            [".", "TablesLoading", ".", ".", ".", "."],
            [".", "TablesQueued", ".", ".", ".", "."],
            [".", "TablesErrored", ".", ".", ".", "."]
          ]
          view    = "timeSeries"
          stacked = true
        }
      },
      {
        type   = "metric"
        x      = 16
        y      = 1
        width  = 8
        height = 6
        properties = {
          title  = "DMS Throughput"
          region = var.aws_region
          metrics = [
            ["AWS/DMS", "CDCIncomingChanges", "ReplicationInstanceIdentifier", var.dms_instance_id, "ReplicationTaskIdentifier", var.dms_task_id, { stat = "Sum", period = 60 }],
            [".", "CDCChangesMemorySource", ".", ".", ".", ".", { stat = "Average", period = 60 }],
            [".", "CDCChangesMemoryTarget", ".", ".", ".", ".", { stat = "Average", period = 60 }]
          ]
          view = "timeSeries"
        }
      },
      # DMS Instance Health
      {
        type   = "metric"
        x      = 0
        y      = 7
        width  = 12
        height = 6
        properties = {
          title  = "DMS Instance CPU & Memory"
          region = var.aws_region
          metrics = [
            ["AWS/DMS", "CPUUtilization", "ReplicationInstanceIdentifier", var.dms_instance_id, { stat = "Average", period = 60 }],
            [".", "FreeableMemory", ".", ".", { stat = "Average", period = 60, yAxis = "right" }]
          ]
          view = "timeSeries"
          yAxis = {
            left = {
              min   = 0
              max   = 100
              label = "CPU %"
            }
            right = {
              min   = 0
              label = "Bytes"
            }
          }
        }
      },
      {
        type   = "metric"
        x      = 12
        y      = 7
        width  = 12
        height = 6
        properties = {
          title  = "DMS Storage"
          region = var.aws_region
          metrics = [
            ["AWS/DMS", "FreeStorageSpace", "ReplicationInstanceIdentifier", var.dms_instance_id, { stat = "Average", period = 60 }],
            [".", "SwapUsage", ".", ".", { stat = "Average", period = 60 }]
          ]
          view = "timeSeries"
        }
      },
      # Aurora Target Health
      {
        type   = "text"
        x      = 0
        y      = 13
        width  = 24
        height = 1
        properties = {
          markdown = "## Aurora Target Cluster"
        }
      },
      {
        type   = "metric"
        x      = 0
        y      = 14
        width  = 8
        height = 6
        properties = {
          title  = "Aurora CPU Utilization"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBClusterIdentifier", var.aurora_cluster_id, { stat = "Average", period = 60 }]
          ]
          view = "timeSeries"
          yAxis = {
            left = {
              min = 0
              max = 100
            }
          }
        }
      },
      {
        type   = "metric"
        x      = 8
        y      = 14
        width  = 8
        height = 6
        properties = {
          title  = "Aurora Connections"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "DatabaseConnections", "DBClusterIdentifier", var.aurora_cluster_id, { stat = "Average", period = 60 }]
          ]
          view = "timeSeries"
        }
      },
      {
        type   = "metric"
        x      = 16
        y      = 14
        width  = 8
        height = 6
        properties = {
          title  = "Aurora Write IOPS"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "WriteIOPS", "DBClusterIdentifier", var.aurora_cluster_id, { stat = "Average", period = 60 }],
            [".", "WriteThroughput", ".", ".", { stat = "Average", period = 60, yAxis = "right" }]
          ]
          view = "timeSeries"
        }
      },
      {
        type   = "metric"
        x      = 0
        y      = 20
        width  = 12
        height = 6
        properties = {
          title  = "Aurora Latency"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "WriteLatency", "DBClusterIdentifier", var.aurora_cluster_id, { stat = "Average", period = 60 }],
            [".", "ReadLatency", ".", ".", { stat = "Average", period = 60 }],
            [".", "CommitLatency", ".", ".", { stat = "Average", period = 60 }]
          ]
          view = "timeSeries"
        }
      },
      {
        type   = "metric"
        x      = 12
        y      = 20
        width  = 12
        height = 6
        properties = {
          title  = "Aurora Storage"
          region = var.aws_region
          metrics = [
            ["AWS/RDS", "VolumeBytesUsed", "DBClusterIdentifier", var.aurora_cluster_id, { stat = "Average", period = 300 }],
            [".", "VolumeWriteIOPs", ".", ".", { stat = "Average", period = 60, yAxis = "right" }]
          ]
          view = "timeSeries"
        }
      }
    ]
  })
}

#------------------------------------------------------------------------------
# Log Groups
#------------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "dms" {
  name              = "/aws/dms/${local.name_prefix}"
  retention_in_days = var.log_retention_days

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "migration_automation" {
  name              = "/aws/lambda/${local.name_prefix}-migration"
  retention_in_days = var.log_retention_days

  tags = var.tags
}

#------------------------------------------------------------------------------
# Metric Filters for Log-based Alerts
#------------------------------------------------------------------------------
resource "aws_cloudwatch_log_metric_filter" "dms_errors" {
  name           = "${local.name_prefix}-dms-errors"
  log_group_name = aws_cloudwatch_log_group.dms.name
  pattern        = "?ERROR ?Error ?error ?FATAL ?Fatal ?fatal"

  metric_transformation {
    name          = "DMSErrorCount"
    namespace     = "${var.project}/Migration"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_metric_alarm" "dms_log_errors" {
  alarm_name          = "${local.name_prefix}-dms-log-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "DMSErrorCount"
  namespace           = "${var.project}/Migration"
  period              = 300
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "DMS logs contain errors"

  alarm_actions = [aws_sns_topic.migration_alerts.arn]

  tags = var.tags
}

#------------------------------------------------------------------------------
# Custom Metrics for Migration Progress
#------------------------------------------------------------------------------
resource "aws_cloudwatch_metric_alarm" "migration_complete" {
  alarm_name          = "${local.name_prefix}-migration-ready-for-cutover"
  comparison_operator = "LessThanOrEqualToThreshold"
  evaluation_periods  = 5
  metric_name         = "CDCLatencyTarget"
  namespace           = "AWS/DMS"
  period              = 60
  statistic           = "Maximum"
  threshold           = 1  # Less than 1 second lag
  alarm_description   = "Migration is in sync and ready for cutover"

  dimensions = {
    ReplicationInstanceIdentifier = var.dms_instance_id
    ReplicationTaskIdentifier     = var.dms_task_id
  }

  alarm_actions = [aws_sns_topic.migration_alerts.arn]
  ok_actions    = [aws_sns_topic.migration_alerts.arn]

  tags = var.tags
}
