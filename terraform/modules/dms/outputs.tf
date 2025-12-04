#------------------------------------------------------------------------------
# DMS Instance Outputs
#------------------------------------------------------------------------------
output "replication_instance_arn" {
  description = "ARN of the DMS replication instance"
  value       = aws_dms_replication_instance.this.replication_instance_arn
}

output "replication_instance_id" {
  description = "ID of the DMS replication instance"
  value       = aws_dms_replication_instance.this.replication_instance_id
}

output "replication_instance_private_ips" {
  description = "Private IP addresses of the DMS replication instance"
  value       = aws_dms_replication_instance.this.replication_instance_private_ips
}

#------------------------------------------------------------------------------
# Endpoint Outputs
#------------------------------------------------------------------------------
output "source_endpoint_arn" {
  description = "ARN of the source endpoint"
  value       = aws_dms_endpoint.source.endpoint_arn
}

output "target_endpoint_arn" {
  description = "ARN of the target endpoint"
  value       = aws_dms_endpoint.target.endpoint_arn
}

#------------------------------------------------------------------------------
# Replication Task Outputs
#------------------------------------------------------------------------------
output "replication_task_arn" {
  description = "ARN of the replication task"
  value       = aws_dms_replication_task.full_load_cdc.replication_task_arn
}

output "replication_task_id" {
  description = "ID of the replication task"
  value       = aws_dms_replication_task.full_load_cdc.replication_task_id
}

#------------------------------------------------------------------------------
# Subnet Group Outputs
#------------------------------------------------------------------------------
output "subnet_group_id" {
  description = "ID of the DMS subnet group"
  value       = aws_dms_replication_subnet_group.this.replication_subnet_group_id
}
