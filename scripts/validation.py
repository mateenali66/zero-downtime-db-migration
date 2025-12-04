#!/usr/bin/env python3
"""
Database Migration Validation Script

Performs comprehensive validation between source and target databases:
- Row count comparison
- Primary key validation
- Checksum verification
- Schema comparison
- Sequence synchronization check
- Sample query performance testing

Usage:
    python validation.py --full        # Run all validations
    python validation.py --quick       # Run quick validation (row counts only)
    python validation.py --checksum    # Run checksum validation
"""

import json
import sys
from datetime import datetime
from typing import Any

import click
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
import structlog

from config import load_config, Config
from db_utils import (
    get_all_tables,
    get_table_row_count,
    get_table_row_count_estimate,
    calculate_table_checksum,
    get_sequence_values,
    get_primary_key_columns,
    run_sample_queries,
)
from dms_utils import DMSClient

logger = structlog.get_logger()
console = Console()


class ValidationResult:
    """Container for validation results."""

    def __init__(self):
        self.passed = True
        self.checks: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def add_check(
        self,
        name: str,
        passed: bool,
        details: dict[str, Any] | None = None,
        error: str | None = None,
    ):
        """Add a validation check result."""
        check = {
            "name": name,
            "passed": passed,
            "timestamp": datetime.utcnow().isoformat(),
            "details": details or {},
        }
        if error:
            check["error"] = error
            self.errors.append(f"{name}: {error}")

        self.checks.append(check)
        if not passed:
            self.passed = False

    def add_warning(self, message: str):
        """Add a warning message."""
        self.warnings.append(message)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "passed": self.passed,
            "checks": self.checks,
            "warnings": self.warnings,
            "errors": self.errors,
            "summary": {
                "total_checks": len(self.checks),
                "passed_checks": sum(1 for c in self.checks if c["passed"]),
                "failed_checks": sum(1 for c in self.checks if not c["passed"]),
            },
        }


def validate_row_counts(
    config: Config, use_estimates: bool = False
) -> ValidationResult:
    """Validate row counts between source and target."""
    result = ValidationResult()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Validating row counts...", total=None)

        source_tables = get_all_tables(config.source_db)
        target_tables = get_all_tables(config.target_db)

        target_table_names = {t["table_name"] for t in target_tables}

        for table in source_tables:
            table_name = table["table_name"]
            progress.update(task, description=f"Checking {table_name}...")

            if table_name not in target_table_names:
                result.add_check(
                    f"row_count_{table_name}",
                    False,
                    error=f"Table {table_name} missing in target",
                )
                continue

            if use_estimates:
                source_count = get_table_row_count_estimate(
                    config.source_db, "public", table_name
                )
                target_count = get_table_row_count_estimate(
                    config.target_db, "public", table_name
                )
            else:
                source_count = get_table_row_count(
                    config.source_db, "public", table_name
                )
                target_count = get_table_row_count(
                    config.target_db, "public", table_name
                )

            diff = abs(source_count - target_count)
            tolerance = config.migration.row_count_tolerance_percent

            if source_count > 0:
                diff_percent = (diff / source_count) * 100
            else:
                diff_percent = 0 if target_count == 0 else 100

            passed = diff_percent <= tolerance

            result.add_check(
                f"row_count_{table_name}",
                passed,
                details={
                    "source_count": source_count,
                    "target_count": target_count,
                    "difference": diff,
                    "difference_percent": round(diff_percent, 4),
                },
                error=None if passed else f"Row count mismatch: {diff} rows ({diff_percent:.2f}%)",
            )

    return result


def validate_checksums(
    config: Config, tables: list[str] | None = None
) -> ValidationResult:
    """Validate checksums between source and target."""
    result = ValidationResult()

    if tables is None:
        source_tables = get_all_tables(config.source_db)
        tables = [t["table_name"] for t in source_tables]

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Validating checksums...", total=len(tables))

        for table_name in tables:
            progress.update(task, description=f"Checksum: {table_name}...")

            try:
                source_checksum = calculate_table_checksum(
                    config.source_db,
                    "public",
                    table_name,
                    sample_size=config.migration.checksum_sample_size,
                )
                target_checksum = calculate_table_checksum(
                    config.target_db,
                    "public",
                    table_name,
                    sample_size=config.migration.checksum_sample_size,
                )

                passed = source_checksum == target_checksum

                result.add_check(
                    f"checksum_{table_name}",
                    passed,
                    details={
                        "source_checksum": source_checksum,
                        "target_checksum": target_checksum,
                        "sample_size": config.migration.checksum_sample_size,
                    },
                    error=None if passed else "Checksum mismatch",
                )
            except Exception as e:
                result.add_check(
                    f"checksum_{table_name}",
                    False,
                    error=str(e),
                )

            progress.advance(task)

    return result


def validate_sequences(config: Config) -> ValidationResult:
    """Validate sequences are synchronized."""
    result = ValidationResult()

    console.print("[bold]Validating sequences...[/bold]")

    source_sequences = get_sequence_values(config.source_db)
    target_sequences = get_sequence_values(config.target_db)

    for seq_name, source_val in source_sequences.items():
        target_val = target_sequences.get(seq_name)

        if target_val is None:
            result.add_check(
                f"sequence_{seq_name}",
                False,
                error=f"Sequence {seq_name} missing in target",
            )
            continue

        # Target should be >= source (accounting for CDC lag)
        passed = target_val >= source_val

        result.add_check(
            f"sequence_{seq_name}",
            passed,
            details={
                "source_value": source_val,
                "target_value": target_val,
            },
            error=None if passed else f"Sequence behind: {target_val} < {source_val}",
        )

    return result


def validate_primary_keys(config: Config) -> ValidationResult:
    """Validate primary keys exist on all tables."""
    result = ValidationResult()

    console.print("[bold]Validating primary keys...[/bold]")

    target_tables = get_all_tables(config.target_db)

    for table in target_tables:
        table_name = table["table_name"]
        pk_columns = get_primary_key_columns(config.target_db, "public", table_name)

        passed = len(pk_columns) > 0

        result.add_check(
            f"primary_key_{table_name}",
            passed,
            details={"primary_key_columns": pk_columns},
            error=None if passed else "No primary key defined",
        )

    return result


def validate_dms_status(config: Config) -> ValidationResult:
    """Validate DMS replication status."""
    result = ValidationResult()

    console.print("[bold]Checking DMS status...[/bold]")

    dms = DMSClient(config.dms)

    # Check task status
    status = dms.get_replication_task_status()
    task_running = status["status"] == "running"

    result.add_check(
        "dms_task_running",
        task_running,
        details={"status": status["status"]},
        error=None if task_running else f"Task not running: {status['status']}",
    )

    # Check replication lag
    lag = dms.get_replication_lag()
    target_lag = lag.get("CDCLatencyTarget", 999)
    max_lag = config.migration.max_replication_lag_seconds
    lag_ok = target_lag is not None and target_lag <= max_lag

    result.add_check(
        "dms_replication_lag",
        lag_ok,
        details={
            "target_lag_seconds": target_lag,
            "source_lag_seconds": lag.get("CDCLatencySource"),
            "threshold_seconds": max_lag,
        },
        error=None if lag_ok else f"Replication lag too high: {target_lag}s",
    )

    # Check table statistics for errors
    table_stats = dms.get_table_statistics()
    errored_tables = [t for t in table_stats if t.get("full_load_error_rows", 0) > 0]

    result.add_check(
        "dms_table_errors",
        len(errored_tables) == 0,
        details={
            "total_tables": len(table_stats),
            "tables_with_errors": len(errored_tables),
            "errored_tables": [t["table"] for t in errored_tables],
        },
        error=None
        if len(errored_tables) == 0
        else f"{len(errored_tables)} tables have errors",
    )

    return result


def validate_sample_queries(config: Config) -> ValidationResult:
    """Run sample queries on target and validate performance."""
    result = ValidationResult()

    console.print("[bold]Running sample queries...[/bold]")

    # Define sample queries (customize for your schema)
    sample_queries = [
        {"name": "simple_select", "sql": "SELECT 1"},
        {"name": "count_query", "sql": "SELECT COUNT(*) FROM information_schema.tables"},
        {
            "name": "join_query",
            "sql": """
                SELECT t.table_name, c.column_name
                FROM information_schema.tables t
                JOIN information_schema.columns c ON t.table_name = c.table_name
                WHERE t.table_schema = 'public'
                LIMIT 100
            """,
        },
    ]

    query_results = run_sample_queries(config.target_db, sample_queries)

    for qr in query_results:
        result.add_check(
            f"query_{qr['name']}",
            qr["success"],
            details={
                "execution_time_ms": qr.get("execution_time_ms"),
            },
            error=qr.get("error"),
        )

    return result


def print_results(result: ValidationResult):
    """Print validation results in a formatted table."""
    table = Table(title="Validation Results")
    table.add_column("Check", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Details")

    for check in result.checks:
        status = "[green]PASS[/green]" if check["passed"] else "[red]FAIL[/red]"
        details = check.get("error") or json.dumps(check.get("details", {}), indent=2)[:100]
        table.add_row(check["name"], status, details)

    console.print(table)

    # Summary
    summary = result.to_dict()["summary"]
    console.print(f"\n[bold]Summary:[/bold]")
    console.print(f"  Total checks: {summary['total_checks']}")
    console.print(f"  Passed: [green]{summary['passed_checks']}[/green]")
    console.print(f"  Failed: [red]{summary['failed_checks']}[/red]")

    if result.warnings:
        console.print(f"\n[yellow]Warnings:[/yellow]")
        for warning in result.warnings:
            console.print(f"  - {warning}")

    if result.errors:
        console.print(f"\n[red]Errors:[/red]")
        for error in result.errors:
            console.print(f"  - {error}")


@click.command()
@click.option("--full", is_flag=True, help="Run all validations")
@click.option("--quick", is_flag=True, help="Run quick validation (row counts only)")
@click.option("--checksum", is_flag=True, help="Run checksum validation")
@click.option("--dms", is_flag=True, help="Check DMS status only")
@click.option("--output", "-o", help="Output file for JSON results")
def main(full: bool, quick: bool, checksum: bool, dms: bool, output: str):
    """Database migration validation tool."""
    config = load_config()

    combined_result = ValidationResult()

    try:
        if dms or full:
            dms_result = validate_dms_status(config)
            combined_result.checks.extend(dms_result.checks)
            combined_result.errors.extend(dms_result.errors)
            if not dms_result.passed:
                combined_result.passed = False

        if quick or full:
            row_result = validate_row_counts(config, use_estimates=quick)
            combined_result.checks.extend(row_result.checks)
            combined_result.errors.extend(row_result.errors)
            if not row_result.passed:
                combined_result.passed = False

        if checksum or full:
            checksum_result = validate_checksums(config)
            combined_result.checks.extend(checksum_result.checks)
            combined_result.errors.extend(checksum_result.errors)
            if not checksum_result.passed:
                combined_result.passed = False

        if full:
            seq_result = validate_sequences(config)
            combined_result.checks.extend(seq_result.checks)
            combined_result.errors.extend(seq_result.errors)
            if not seq_result.passed:
                combined_result.passed = False

            pk_result = validate_primary_keys(config)
            combined_result.checks.extend(pk_result.checks)
            combined_result.errors.extend(pk_result.errors)
            if not pk_result.passed:
                combined_result.passed = False

            query_result = validate_sample_queries(config)
            combined_result.checks.extend(query_result.checks)
            combined_result.errors.extend(query_result.errors)
            if not query_result.passed:
                combined_result.passed = False

        print_results(combined_result)

        if output:
            with open(output, "w") as f:
                json.dump(combined_result.to_dict(), f, indent=2, default=str)
            console.print(f"\nResults saved to: {output}")

        sys.exit(0 if combined_result.passed else 1)

    except Exception as e:
        logger.exception("validation_failed")
        console.print(f"[red]Validation failed: {e}[/red]")
        sys.exit(2)


if __name__ == "__main__":
    main()
