# Zero-Downtime Database Migration Pipeline

[![Terraform](https://img.shields.io/badge/Terraform-1.6+-623CE4?logo=terraform)](https://terraform.io)
[![AWS](https://img.shields.io/badge/AWS-DMS-FF9900?logo=amazonaws)](https://aws.amazon.com/dms/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-336791?logo=postgresql)](https://postgresql.org)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python)](https://python.org)

A production-ready framework for migrating PostgreSQL databases to Aurora PostgreSQL with zero downtime using AWS DMS, Terraform, and automated validation.

## Architecture

![Migration Architecture](diagrams/architecture.png)

This pipeline implements a blue-green migration strategy:

1. **Full Load**: Initial bulk data transfer from source PostgreSQL to Aurora
2. **CDC (Change Data Capture)**: Continuous replication of ongoing changes
3. **Validation**: Automated checks to verify data integrity
4. **Cutover**: Orchestrated switch with health checks and rollback capability

## Features

- **Zero Downtime**: Applications continue running during migration
- **Automated Validation**: Row counts, checksums, and schema verification
- **Safe Cutover**: Phased approach with automatic rollback on failure
- **Full Observability**: CloudWatch dashboards and alerting
- **Infrastructure as Code**: Complete Terraform modules for reproducibility
- **CI/CD Integration**: GitHub Actions workflows for all operations

## Quick Start

### Prerequisites

- AWS CLI configured with appropriate permissions
- Terraform >= 1.5.0
- Python >= 3.11
- Source PostgreSQL with logical replication enabled

### 1. Clone and Configure

```bash
git clone https://github.com/mateenali66/zero-downtime-db-migration.git
cd zero-downtime-db-migration

# Copy and edit configuration
cp terraform/environments/prod/terraform.tfvars.example terraform/environments/prod/terraform.tfvars
cp scripts/.env.example scripts/.env
```

### 2. Deploy Infrastructure

```bash
cd terraform/environments/prod

terraform init
terraform plan
terraform apply
```

### 3. Start Migration

```bash
# Start DMS replication task via AWS Console or CLI
aws dms start-replication-task \
  --replication-task-arn <task-arn> \
  --start-replication-task-type start-replication
```

### 4. Monitor and Validate

```bash
cd scripts
pip install -r requirements.txt

# Check DMS status
python validation.py --dms

# Run full validation
python validation.py --full
```

### 5. Execute Cutover

```bash
# Dry run first
python cutover.py --dry-run

# Execute cutover
python cutover.py --execute
```

## Project Structure

```
zero-downtime-db-migration/
├── terraform/
│   ├── modules/
│   │   ├── dms/              # DMS replication instance & tasks
│   │   ├── aurora/           # Aurora PostgreSQL cluster
│   │   ├── networking/       # Security groups & network rules
│   │   └── monitoring/       # CloudWatch dashboards & alarms
│   └── environments/
│       ├── dev/
│       ├── staging/
│       └── prod/
├── scripts/
│   ├── validation.py         # Data validation tool
│   ├── cutover.py           # Cutover orchestration
│   ├── rollback.py          # Rollback procedures
│   ├── db_utils.py          # Database utilities
│   └── dms_utils.py         # DMS utilities
├── .github/workflows/
│   ├── terraform-plan.yaml   # PR validation
│   ├── terraform-apply.yaml  # Infrastructure deployment
│   ├── validation.yaml       # Validation workflow
│   └── cutover.yaml         # Cutover workflow
└── docs/
    └── runbook.md           # Operational runbook
```

## Cutover Process

![Cutover Flow](diagrams/cutover_flow.png)

The cutover script orchestrates a safe transition:

| Phase | Action | Rollback Possible |
|-------|--------|-------------------|
| 1. Pre-validation | Verify DMS status, row counts | Yes |
| 2. Wait for sync | Ensure CDC lag < threshold | Yes |
| 3. Drain connections | Terminate app connections to source | Yes |
| 4. Final sync | Wait for remaining changes | Yes |
| 5. Stop replication | Stop DMS task | Manual |
| 6. Post-validation | Verify final data integrity | Manual |

### Cutover Commands

```bash
# Dry run (recommended first)
python cutover.py --dry-run

# Execute with all validations
python cutover.py --execute

# Skip pre-validation (use with caution)
python cutover.py --execute --skip-validation

# Resume from saved state
python cutover.py --execute --resume
```

## Validation

![Validation Pipeline](diagrams/validation_pipeline.png)

The validation script performs comprehensive checks:

```bash
# Quick validation (row counts using estimates)
python validation.py --quick

# Full validation (exact counts, checksums, sequences)
python validation.py --full

# Checksum validation only
python validation.py --checksum

# DMS status check only
python validation.py --dms

# Export results to JSON
python validation.py --full --output results.json
```

### Validation Checks

| Check | Description | Quick | Full |
|-------|-------------|-------|------|
| DMS Status | Task running, lag < threshold | Yes | Yes |
| Row Counts | Table row count comparison | Yes | Yes |
| Checksums | MD5 hash of sample data | No | Yes |
| Sequences | Sequence value synchronization | No | Yes |
| Primary Keys | PK existence on all tables | No | Yes |
| Sample Queries | Query performance on target | No | Yes |

## Rollback

If issues occur after cutover:

```bash
# Check rollback readiness
python rollback.py --status

# Dry run
python rollback.py --dry-run

# Execute rollback
python rollback.py --execute
```

## Terraform Modules

### DMS Module

```hcl
module "dms" {
  source = "./modules/dms"

  project     = "db-migration"
  environment = "prod"

  subnet_ids         = var.private_subnet_ids
  security_group_ids = [module.networking.dms_security_group_id]

  replication_instance_class = "dms.r5.4xlarge"
  multi_az                   = true

  source_db_host     = var.source_db_host
  source_db_username = var.source_db_username
  source_db_password = var.source_db_password

  target_db_host     = module.aurora.cluster_endpoint
  target_db_username = var.aurora_master_username
  target_db_password = var.aurora_master_password
}
```

### Aurora Module

```hcl
module "aurora" {
  source = "./modules/aurora"

  project     = "db-migration"
  environment = "prod"

  subnet_ids         = var.private_subnet_ids
  security_group_ids = [module.networking.aurora_security_group_id]

  instance_class        = "db.r6g.4xlarge"
  reader_instance_class = "db.r6g.2xlarge"
  reader_count          = 2

  backup_retention_days = 35
  deletion_protection   = true
}
```

## Configuration

### Environment Variables

```bash
# Source Database
DB_SOURCE_HOST=source-db.example.com
DB_SOURCE_PORT=5432
DB_SOURCE_NAME=myapp
DB_SOURCE_USERNAME=migration_user
DB_SOURCE_PASSWORD=secret

# Target Database (Aurora)
DB_TARGET_HOST=aurora.cluster-xxx.region.rds.amazonaws.com
DB_TARGET_PORT=5432
DB_TARGET_NAME=myapp
DB_TARGET_USERNAME=postgres
DB_TARGET_PASSWORD=secret

# DMS
DMS_REPLICATION_TASK_ARN=arn:aws:dms:region:account:task:xxx
DMS_REPLICATION_INSTANCE_ARN=arn:aws:dms:region:account:rep:xxx
DMS_AWS_REGION=us-east-1

# Migration Settings
MIGRATION_MAX_REPLICATION_LAG_SECONDS=5
MIGRATION_ROW_COUNT_TOLERANCE_PERCENT=0.0
```

## Monitoring

The monitoring module creates:

- **CloudWatch Dashboard**: Real-time view of DMS and Aurora metrics
- **Alarms**: Replication lag, CPU, memory, table errors
- **SNS Notifications**: Email/Slack alerts for critical events

Key metrics to watch:

| Metric | Threshold | Action |
|--------|-----------|--------|
| CDCLatencyTarget | > 60s | Investigate DMS instance capacity |
| TablesErrored | > 0 | Check DMS logs for failed tables |
| CPUUtilization | > 80% | Consider larger instance class |
| FreeableMemory | < 1GB | Scale up or reduce batch size |

## Best Practices

1. **Test in lower environments first**: Always run through dev and staging before prod
2. **Schedule during low traffic**: Cutover when application load is minimal
3. **Have a rollback plan**: Keep source database ready for 24-48 hours post-cutover
4. **Monitor extensively**: Watch error rates and latency after cutover
5. **Communicate with stakeholders**: Notify teams before and after cutover

## Troubleshooting

### DMS Task Not Starting

```bash
# Check endpoint connectivity
aws dms test-connection \
  --replication-instance-arn <instance-arn> \
  --endpoint-arn <endpoint-arn>
```

### High Replication Lag

1. Check DMS instance CPU/memory
2. Verify network throughput between VPCs
3. Consider increasing `ParallelLoadThreads`
4. Check for long-running transactions on source

### Validation Failures

```bash
# Get detailed validation output
python validation.py --full --output results.json
cat results.json | jq '.checks[] | select(.passed == false)'
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Submit a pull request

## License

MIT License
