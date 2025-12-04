#------------------------------------------------------------------------------
# Aurora Outputs
#------------------------------------------------------------------------------
output "aurora_cluster_endpoint" {
  description = "Aurora cluster writer endpoint"
  value       = module.aurora.cluster_endpoint
}

output "aurora_reader_endpoint" {
  description = "Aurora cluster reader endpoint"
  value       = module.aurora.cluster_reader_endpoint
}

output "aurora_cluster_id" {
  description = "Aurora cluster identifier"
  value       = module.aurora.cluster_id
}

#------------------------------------------------------------------------------
# DMS Outputs
#------------------------------------------------------------------------------
output "dms_replication_instance_id" {
  description = "DMS replication instance ID"
  value       = module.dms.replication_instance_id
}

output "dms_replication_task_id" {
  description = "DMS replication task ID"
  value       = module.dms.replication_task_id
}

output "dms_replication_task_arn" {
  description = "DMS replication task ARN"
  value       = module.dms.replication_task_arn
}

#------------------------------------------------------------------------------
# Monitoring Outputs
#------------------------------------------------------------------------------
output "sns_topic_arn" {
  description = "SNS topic ARN for migration alerts"
  value       = module.monitoring.sns_topic_arn
}

output "cloudwatch_dashboard_name" {
  description = "CloudWatch dashboard name"
  value       = module.monitoring.dashboard_name
}

#------------------------------------------------------------------------------
# Connection Info
#------------------------------------------------------------------------------
output "connection_info" {
  description = "Connection information for applications"
  value = {
    aurora_writer_endpoint = module.aurora.cluster_endpoint
    aurora_reader_endpoint = module.aurora.cluster_reader_endpoint
    port                   = module.aurora.cluster_port
    database               = module.aurora.database_name
  }
  sensitive = false
}
