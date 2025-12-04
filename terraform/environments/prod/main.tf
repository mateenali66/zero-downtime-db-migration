#------------------------------------------------------------------------------
# Production Database Migration
# Zero-downtime PostgreSQL to Aurora migration
#------------------------------------------------------------------------------

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket         = "your-terraform-state-bucket"
    key            = "db-migration/prod/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = "zero-downtime-db-migration"
    }
  }
}

#------------------------------------------------------------------------------
# Data Sources
#------------------------------------------------------------------------------
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

data "aws_vpc" "main" {
  id = var.vpc_id
}

data "aws_subnets" "private" {
  filter {
    name   = "vpc-id"
    values = [var.vpc_id]
  }

  tags = {
    Tier = "private"
  }
}

data "aws_kms_key" "rds" {
  key_id = var.kms_key_alias
}

#------------------------------------------------------------------------------
# Networking Module
#------------------------------------------------------------------------------
module "networking" {
  source = "../../modules/networking"

  project     = var.project
  environment = var.environment

  vpc_id                      = var.vpc_id
  source_db_port              = 5432
  target_db_port              = 5432
  source_db_security_group_id = var.source_db_security_group_id
  app_security_group_ids      = var.app_security_group_ids

  tags = var.tags
}

#------------------------------------------------------------------------------
# Aurora Target Cluster
#------------------------------------------------------------------------------
module "aurora" {
  source = "../../modules/aurora"

  project     = var.project
  environment = var.environment

  subnet_ids         = data.aws_subnets.private.ids
  security_group_ids = [module.networking.aurora_security_group_id]

  database_name   = var.database_name
  master_username = var.aurora_master_username
  master_password = var.aurora_master_password

  engine_version         = "15.4"
  parameter_group_family = "aurora-postgresql15"

  instance_class        = "db.r6g.4xlarge"
  reader_instance_class = "db.r6g.2xlarge"
  reader_count          = 2

  kms_key_arn         = data.aws_kms_key.rds.arn
  deletion_protection = true

  backup_retention_days = 35
  monitoring_interval   = 60

  alarm_sns_topic_arns = [module.monitoring.sns_topic_arn]

  tags = var.tags

  depends_on = [module.networking]
}

#------------------------------------------------------------------------------
# DMS Migration
#------------------------------------------------------------------------------
module "dms" {
  source = "../../modules/dms"

  project     = var.project
  environment = var.environment

  subnet_ids         = data.aws_subnets.private.ids
  security_group_ids = [module.networking.dms_security_group_id]

  replication_instance_class = "dms.r5.4xlarge"
  allocated_storage          = 500
  multi_az                   = true

  # Source PostgreSQL
  source_db_host     = var.source_db_host
  source_db_port     = 5432
  source_db_name     = var.database_name
  source_db_username = var.source_db_username
  source_db_password = var.source_db_password

  # Target Aurora
  target_db_host     = module.aurora.cluster_endpoint
  target_db_port     = module.aurora.cluster_port
  target_db_name     = var.database_name
  target_db_username = var.aurora_master_username
  target_db_password = var.aurora_master_password

  kms_key_arn = data.aws_kms_key.rds.arn

  replication_lag_threshold_seconds = 60
  alarm_sns_topic_arns              = [module.monitoring.sns_topic_arn]

  tags = var.tags

  depends_on = [module.aurora, module.networking]
}

#------------------------------------------------------------------------------
# Monitoring
#------------------------------------------------------------------------------
module "monitoring" {
  source = "../../modules/monitoring"

  project     = var.project
  environment = var.environment
  aws_region  = var.aws_region

  dms_instance_id   = module.dms.replication_instance_id
  dms_task_id       = module.dms.replication_task_id
  aurora_cluster_id = module.aurora.cluster_id

  alert_emails      = var.alert_emails
  slack_webhook_url = var.slack_webhook_url

  log_retention_days = 90

  tags = var.tags

  depends_on = [module.dms, module.aurora]
}
