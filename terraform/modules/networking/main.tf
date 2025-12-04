#------------------------------------------------------------------------------
# Security Groups for Database Migration
# Controls access between source, DMS, and target
#------------------------------------------------------------------------------

locals {
  name_prefix = "${var.project}-${var.environment}"
}

#------------------------------------------------------------------------------
# DMS Security Group
#------------------------------------------------------------------------------
resource "aws_security_group" "dms" {
  name        = "${local.name_prefix}-dms-sg"
  description = "Security group for DMS replication instance"
  vpc_id      = var.vpc_id

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-dms-sg"
  })
}

# Egress to source database
resource "aws_security_group_rule" "dms_to_source" {
  type                     = "egress"
  from_port                = var.source_db_port
  to_port                  = var.source_db_port
  protocol                 = "tcp"
  source_security_group_id = var.source_db_security_group_id
  security_group_id        = aws_security_group.dms.id
  description              = "Allow DMS to connect to source PostgreSQL"
}

# Egress to target Aurora
resource "aws_security_group_rule" "dms_to_target" {
  type                     = "egress"
  from_port                = var.target_db_port
  to_port                  = var.target_db_port
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.aurora.id
  security_group_id        = aws_security_group.dms.id
  description              = "Allow DMS to connect to target Aurora"
}

# Egress for HTTPS (AWS APIs, Secrets Manager, etc.)
resource "aws_security_group_rule" "dms_https_egress" {
  type              = "egress"
  from_port         = 443
  to_port           = 443
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.dms.id
  description       = "Allow DMS to access AWS APIs"
}

#------------------------------------------------------------------------------
# Aurora Security Group
#------------------------------------------------------------------------------
resource "aws_security_group" "aurora" {
  name        = "${local.name_prefix}-aurora-sg"
  description = "Security group for Aurora PostgreSQL cluster"
  vpc_id      = var.vpc_id

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-aurora-sg"
  })
}

# Ingress from DMS
resource "aws_security_group_rule" "aurora_from_dms" {
  type                     = "ingress"
  from_port                = var.target_db_port
  to_port                  = var.target_db_port
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.dms.id
  security_group_id        = aws_security_group.aurora.id
  description              = "Allow DMS to connect to Aurora"
}

# Ingress from application layer
resource "aws_security_group_rule" "aurora_from_app" {
  count = length(var.app_security_group_ids)

  type                     = "ingress"
  from_port                = var.target_db_port
  to_port                  = var.target_db_port
  protocol                 = "tcp"
  source_security_group_id = var.app_security_group_ids[count.index]
  security_group_id        = aws_security_group.aurora.id
  description              = "Allow application to connect to Aurora"
}

# Ingress from validation Lambda
resource "aws_security_group_rule" "aurora_from_lambda" {
  count = var.lambda_security_group_id != null ? 1 : 0

  type                     = "ingress"
  from_port                = var.target_db_port
  to_port                  = var.target_db_port
  protocol                 = "tcp"
  source_security_group_id = var.lambda_security_group_id
  security_group_id        = aws_security_group.aurora.id
  description              = "Allow validation Lambda to connect to Aurora"
}

# Self-referencing rule for cluster communication
resource "aws_security_group_rule" "aurora_self" {
  type              = "ingress"
  from_port         = var.target_db_port
  to_port           = var.target_db_port
  protocol          = "tcp"
  self              = true
  security_group_id = aws_security_group.aurora.id
  description       = "Allow Aurora cluster internal communication"
}

#------------------------------------------------------------------------------
# Lambda Security Group (for validation/cutover functions)
#------------------------------------------------------------------------------
resource "aws_security_group" "lambda" {
  name        = "${local.name_prefix}-lambda-sg"
  description = "Security group for Lambda validation functions"
  vpc_id      = var.vpc_id

  tags = merge(var.tags, {
    Name = "${local.name_prefix}-lambda-sg"
  })
}

# Egress to source database
resource "aws_security_group_rule" "lambda_to_source" {
  type                     = "egress"
  from_port                = var.source_db_port
  to_port                  = var.source_db_port
  protocol                 = "tcp"
  source_security_group_id = var.source_db_security_group_id
  security_group_id        = aws_security_group.lambda.id
  description              = "Allow Lambda to connect to source PostgreSQL"
}

# Egress to Aurora
resource "aws_security_group_rule" "lambda_to_aurora" {
  type                     = "egress"
  from_port                = var.target_db_port
  to_port                  = var.target_db_port
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.aurora.id
  security_group_id        = aws_security_group.lambda.id
  description              = "Allow Lambda to connect to Aurora"
}

# Egress for HTTPS
resource "aws_security_group_rule" "lambda_https_egress" {
  type              = "egress"
  from_port         = 443
  to_port           = 443
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.lambda.id
  description       = "Allow Lambda to access AWS APIs"
}

#------------------------------------------------------------------------------
# Source Database Security Group Rule
# Add ingress from DMS to existing source DB security group
#------------------------------------------------------------------------------
resource "aws_security_group_rule" "source_from_dms" {
  type                     = "ingress"
  from_port                = var.source_db_port
  to_port                  = var.source_db_port
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.dms.id
  security_group_id        = var.source_db_security_group_id
  description              = "Allow DMS to connect to source PostgreSQL"
}

resource "aws_security_group_rule" "source_from_lambda" {
  type                     = "ingress"
  from_port                = var.source_db_port
  to_port                  = var.source_db_port
  protocol                 = "tcp"
  source_security_group_id = aws_security_group.lambda.id
  security_group_id        = var.source_db_security_group_id
  description              = "Allow Lambda to connect to source PostgreSQL for validation"
}
