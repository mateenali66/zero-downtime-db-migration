#------------------------------------------------------------------------------
# Security Group Outputs
#------------------------------------------------------------------------------
output "dms_security_group_id" {
  description = "Security group ID for DMS replication instance"
  value       = aws_security_group.dms.id
}

output "aurora_security_group_id" {
  description = "Security group ID for Aurora cluster"
  value       = aws_security_group.aurora.id
}

output "lambda_security_group_id" {
  description = "Security group ID for Lambda functions"
  value       = aws_security_group.lambda.id
}

output "dms_security_group_arn" {
  description = "Security group ARN for DMS replication instance"
  value       = aws_security_group.dms.arn
}

output "aurora_security_group_arn" {
  description = "Security group ARN for Aurora cluster"
  value       = aws_security_group.aurora.arn
}

output "lambda_security_group_arn" {
  description = "Security group ARN for Lambda functions"
  value       = aws_security_group.lambda.arn
}
