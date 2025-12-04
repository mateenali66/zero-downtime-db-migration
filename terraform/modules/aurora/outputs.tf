#------------------------------------------------------------------------------
# Cluster Outputs
#------------------------------------------------------------------------------
output "cluster_id" {
  description = "Aurora cluster identifier"
  value       = aws_rds_cluster.this.cluster_identifier
}

output "cluster_arn" {
  description = "Aurora cluster ARN"
  value       = aws_rds_cluster.this.arn
}

output "cluster_endpoint" {
  description = "Aurora cluster writer endpoint"
  value       = aws_rds_cluster.this.endpoint
}

output "cluster_reader_endpoint" {
  description = "Aurora cluster reader endpoint"
  value       = aws_rds_cluster.this.reader_endpoint
}

output "cluster_port" {
  description = "Aurora cluster port"
  value       = aws_rds_cluster.this.port
}

output "database_name" {
  description = "Database name"
  value       = aws_rds_cluster.this.database_name
}

#------------------------------------------------------------------------------
# Instance Outputs
#------------------------------------------------------------------------------
output "writer_instance_id" {
  description = "Writer instance identifier"
  value       = aws_rds_cluster_instance.writer.id
}

output "writer_instance_endpoint" {
  description = "Writer instance endpoint"
  value       = aws_rds_cluster_instance.writer.endpoint
}

output "reader_instance_ids" {
  description = "List of reader instance identifiers"
  value       = aws_rds_cluster_instance.readers[*].id
}

output "reader_instance_endpoints" {
  description = "List of reader instance endpoints"
  value       = aws_rds_cluster_instance.readers[*].endpoint
}

#------------------------------------------------------------------------------
# Network Outputs
#------------------------------------------------------------------------------
output "subnet_group_name" {
  description = "DB subnet group name"
  value       = aws_db_subnet_group.this.name
}

#------------------------------------------------------------------------------
# Parameter Group Outputs
#------------------------------------------------------------------------------
output "cluster_parameter_group_name" {
  description = "Cluster parameter group name"
  value       = aws_rds_cluster_parameter_group.this.name
}

output "instance_parameter_group_name" {
  description = "Instance parameter group name"
  value       = aws_db_parameter_group.this.name
}
