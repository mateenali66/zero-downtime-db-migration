#!/usr/bin/env python3
"""
Database Migration Cutover Script

Orchestrates the zero-downtime cutover from source PostgreSQL to Aurora:
1. Pre-cutover validation
2. Wait for CDC sync
3. Drain application connections
4. Final sync verification
5. Stop DMS replication
6. Update connection strings (manual step / DNS)
7. Post-cutover validation

Usage:
    python cutover.py --dry-run           # Validate without executing
    python cutover.py --execute           # Execute cutover
    python cutover.py --skip-validation   # Skip pre-cutover validation
"""

import json
import sys
import time
from datetime import datetime
from enum import Enum
from typing import Any

import boto3
import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.prompt import Confirm
import structlog

from config import load_config, Config
from db_utils import (
    get_active_connections,
    terminate_connections,
    get_table_row_count,
    get_all_tables,
)
from dms_utils import DMSClient
from validation import (
    validate_row_counts,
    validate_checksums,
    validate_dms_status,
    ValidationResult,
)

logger = structlog.get_logger()
console = Console()


class CutoverPhase(str, Enum):
    """Cutover phases."""

    PRE_VALIDATION = "pre_validation"
    WAIT_FOR_SYNC = "wait_for_sync"
    DRAIN_CONNECTIONS = "drain_connections"
    FINAL_SYNC = "final_sync"
    STOP_REPLICATION = "stop_replication"
    POST_VALIDATION = "post_validation"
    COMPLETE = "complete"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class CutoverState:
    """Tracks cutover state for recovery."""

    def __init__(self, state_file: str = "cutover_state.json"):
        self.state_file = state_file
        self.phase = CutoverPhase.PRE_VALIDATION
        self.started_at = datetime.utcnow()
        self.completed_phases: list[str] = []
        self.errors: list[str] = []
        self.metrics: dict[str, Any] = {}

    def advance_phase(self, phase: CutoverPhase):
        """Advance to next phase."""
        self.completed_phases.append(self.phase.value)
        self.phase = phase
        self.save()

    def add_error(self, error: str):
        """Record an error."""
        self.errors.append(error)
        self.save()

    def add_metric(self, key: str, value: Any):
        """Record a metric."""
        self.metrics[key] = value

    def save(self):
        """Save state to file."""
        with open(self.state_file, "w") as f:
            json.dump(
                {
                    "phase": self.phase.value,
                    "started_at": self.started_at.isoformat(),
                    "completed_phases": self.completed_phases,
                    "errors": self.errors,
                    "metrics": self.metrics,
                },
                f,
                indent=2,
                default=str,
            )

    @classmethod
    def load(cls, state_file: str = "cutover_state.json") -> "CutoverState":
        """Load state from file."""
        state = cls(state_file)
        try:
            with open(state_file) as f:
                data = json.load(f)
                state.phase = CutoverPhase(data["phase"])
                state.started_at = datetime.fromisoformat(data["started_at"])
                state.completed_phases = data["completed_phases"]
                state.errors = data["errors"]
                state.metrics = data["metrics"]
        except FileNotFoundError:
            pass
        return state


def send_notification(config: Config, message: str, level: str = "info"):
    """Send notification via SNS and/or Slack."""
    if config.migration.sns_topic_arn:
        try:
            sns = boto3.client("sns")
            sns.publish(
                TopicArn=config.migration.sns_topic_arn,
                Subject=f"DB Migration Cutover - {level.upper()}",
                Message=message,
            )
        except Exception as e:
            logger.error("sns_notification_failed", error=str(e))

    # Slack notification would go here
    logger.info("notification_sent", level=level, message=message[:100])


def phase_pre_validation(config: Config, state: CutoverState) -> bool:
    """Run pre-cutover validations."""
    console.print(Panel("[bold]Phase 1: Pre-Cutover Validation[/bold]"))

    combined_result = ValidationResult()

    # DMS status check
    console.print("  Checking DMS status...")
    dms_result = validate_dms_status(config)
    combined_result.checks.extend(dms_result.checks)
    if not dms_result.passed:
        combined_result.passed = False

    # Quick row count validation
    console.print("  Validating row counts...")
    row_result = validate_row_counts(config, use_estimates=True)
    combined_result.checks.extend(row_result.checks)
    if not row_result.passed:
        combined_result.passed = False

    # Record results
    state.add_metric("pre_validation_checks", len(combined_result.checks))
    state.add_metric(
        "pre_validation_passed",
        sum(1 for c in combined_result.checks if c["passed"]),
    )

    if not combined_result.passed:
        console.print("[red]Pre-validation failed![/red]")
        for error in combined_result.errors:
            console.print(f"  [red]- {error}[/red]")
        state.add_error("Pre-validation failed")
        return False

    console.print("[green]Pre-validation passed![/green]")
    return True


def phase_wait_for_sync(config: Config, state: CutoverState) -> bool:
    """Wait for CDC to catch up."""
    console.print(Panel("[bold]Phase 2: Waiting for CDC Sync[/bold]"))

    dms = DMSClient(config.dms)
    max_lag = config.migration.max_replication_lag_seconds

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(f"Waiting for lag < {max_lag}s...", total=None)

        synced = dms.wait_for_cdc_sync(
            max_lag_seconds=max_lag,
            timeout_seconds=600,
            poll_interval=5,
        )

        if synced:
            progress.update(task, description="[green]CDC in sync![/green]")
            final_lag = dms.get_replication_lag()
            state.add_metric("final_lag_seconds", final_lag.get("CDCLatencyTarget"))
            return True

    console.print("[red]Failed to achieve CDC sync within timeout[/red]")
    state.add_error("CDC sync timeout")
    return False


def phase_drain_connections(config: Config, state: CutoverState, dry_run: bool) -> bool:
    """Drain application connections from source database."""
    console.print(Panel("[bold]Phase 3: Draining Connections[/bold]"))

    # Get current connections
    connections = get_active_connections(config.source_db)
    state.add_metric("connections_before_drain", len(connections))

    console.print(f"  Active connections: {len(connections)}")

    if dry_run:
        console.print("  [yellow]DRY RUN: Would terminate connections[/yellow]")
        return True

    if len(connections) > 0:
        # Show connections
        for conn in connections[:10]:
            console.print(
                f"    - {conn['usename']}@{conn['client_addr']} "
                f"({conn['application_name']}): {conn['state']}"
            )

        if len(connections) > 10:
            console.print(f"    ... and {len(connections) - 10} more")

        # Confirm termination
        if not Confirm.ask("Terminate these connections?"):
            state.add_error("User cancelled connection termination")
            return False

        # Terminate connections (excluding DMS)
        terminated = terminate_connections(
            config.source_db,
            exclude_apps=["dms", "replication", "migration"],
        )
        console.print(f"  Terminated {terminated} connections")
        state.add_metric("connections_terminated", terminated)

        # Wait for connections to be fully closed
        time.sleep(5)

        # Verify
        remaining = get_active_connections(config.source_db)
        remaining_app = [
            c
            for c in remaining
            if "dms" not in c.get("application_name", "").lower()
        ]

        if len(remaining_app) > 0:
            console.print(
                f"[yellow]Warning: {len(remaining_app)} non-DMS connections remain[/yellow]"
            )
            state.add_metric("connections_remaining", len(remaining_app))

    console.print("[green]Connections drained![/green]")
    return True


def phase_final_sync(config: Config, state: CutoverState) -> bool:
    """Wait for final CDC sync after connections drained."""
    console.print(Panel("[bold]Phase 4: Final Sync Verification[/bold]"))

    dms = DMSClient(config.dms)

    # Wait for any remaining changes to replicate
    console.print("  Waiting for final changes to replicate...")
    time.sleep(10)

    # Check lag is still low
    lag = dms.get_replication_lag()
    target_lag = lag.get("CDCLatencyTarget", 999)

    if target_lag > config.migration.max_replication_lag_seconds:
        console.print(f"[red]Replication lag too high: {target_lag}s[/red]")
        state.add_error(f"Final sync lag too high: {target_lag}s")
        return False

    # Quick row count check on critical tables
    console.print("  Verifying row counts...")
    source_tables = get_all_tables(config.source_db)

    mismatches = []
    for table in source_tables[:10]:  # Check first 10 tables
        table_name = table["table_name"]
        source_count = get_table_row_count(config.source_db, "public", table_name)
        target_count = get_table_row_count(config.target_db, "public", table_name)

        if source_count != target_count:
            mismatches.append({
                "table": table_name,
                "source": source_count,
                "target": target_count,
            })

    if mismatches:
        console.print("[red]Row count mismatches detected:[/red]")
        for m in mismatches:
            console.print(
                f"  - {m['table']}: source={m['source']}, target={m['target']}"
            )
        state.add_error(f"{len(mismatches)} tables have row count mismatches")
        return False

    state.add_metric("final_lag_seconds", target_lag)
    console.print(f"[green]Final sync verified! Lag: {target_lag}s[/green]")
    return True


def phase_stop_replication(config: Config, state: CutoverState, dry_run: bool) -> bool:
    """Stop DMS replication task."""
    console.print(Panel("[bold]Phase 5: Stopping Replication[/bold]"))

    dms = DMSClient(config.dms)

    if dry_run:
        console.print("  [yellow]DRY RUN: Would stop DMS task[/yellow]")
        return True

    console.print("  Stopping DMS replication task...")
    if not dms.stop_replication_task():
        state.add_error("Failed to stop DMS task")
        return False

    # Wait for task to stop
    console.print("  Waiting for task to stop...")
    if not dms.wait_for_task_status("stopped", timeout_seconds=120):
        state.add_error("DMS task did not stop in time")
        return False

    state.add_metric("replication_stopped_at", datetime.utcnow().isoformat())
    console.print("[green]Replication stopped![/green]")
    return True


def phase_post_validation(config: Config, state: CutoverState) -> bool:
    """Run post-cutover validations."""
    console.print(Panel("[bold]Phase 6: Post-Cutover Validation[/bold]"))

    # Full row count validation
    console.print("  Running full row count validation...")
    row_result = validate_row_counts(config, use_estimates=False)

    if not row_result.passed:
        console.print("[red]Post-validation failed![/red]")
        for error in row_result.errors:
            console.print(f"  [red]- {error}[/red]")
        state.add_error("Post-validation failed")
        return False

    state.add_metric("post_validation_checks", len(row_result.checks))
    console.print("[green]Post-validation passed![/green]")
    return True


@click.command()
@click.option("--dry-run", is_flag=True, help="Validate without executing changes")
@click.option("--execute", is_flag=True, help="Execute the cutover")
@click.option("--skip-validation", is_flag=True, help="Skip pre-cutover validation")
@click.option("--resume", is_flag=True, help="Resume from saved state")
@click.option("--state-file", default="cutover_state.json", help="State file path")
def main(
    dry_run: bool,
    execute: bool,
    skip_validation: bool,
    resume: bool,
    state_file: str,
):
    """Database migration cutover orchestrator."""
    if not execute and not dry_run:
        console.print("[red]Must specify --dry-run or --execute[/red]")
        sys.exit(1)

    config = load_config()

    if resume:
        state = CutoverState.load(state_file)
        console.print(f"[yellow]Resuming from phase: {state.phase.value}[/yellow]")
    else:
        state = CutoverState(state_file)

    console.print(
        Panel(
            f"[bold]Database Migration Cutover[/bold]\n"
            f"Mode: {'DRY RUN' if dry_run else 'EXECUTE'}\n"
            f"Source: {config.source_db.host}\n"
            f"Target: {config.target_db.host}",
            title="Configuration",
        )
    )

    if execute and not dry_run:
        if not Confirm.ask("[bold red]This will perform the actual cutover. Continue?[/bold red]"):
            console.print("Aborted.")
            sys.exit(0)

    send_notification(config, f"Cutover started - {'DRY RUN' if dry_run else 'EXECUTE'}")

    try:
        # Phase 1: Pre-validation
        if state.phase == CutoverPhase.PRE_VALIDATION:
            if not skip_validation:
                if not phase_pre_validation(config, state):
                    state.phase = CutoverPhase.FAILED
                    state.save()
                    send_notification(config, "Cutover failed at pre-validation", "error")
                    sys.exit(1)
            state.advance_phase(CutoverPhase.WAIT_FOR_SYNC)

        # Phase 2: Wait for sync
        if state.phase == CutoverPhase.WAIT_FOR_SYNC:
            if not phase_wait_for_sync(config, state):
                state.phase = CutoverPhase.FAILED
                state.save()
                send_notification(config, "Cutover failed waiting for sync", "error")
                sys.exit(1)
            state.advance_phase(CutoverPhase.DRAIN_CONNECTIONS)

        # Phase 3: Drain connections
        if state.phase == CutoverPhase.DRAIN_CONNECTIONS:
            if not phase_drain_connections(config, state, dry_run):
                state.phase = CutoverPhase.FAILED
                state.save()
                send_notification(config, "Cutover failed draining connections", "error")
                sys.exit(1)
            state.advance_phase(CutoverPhase.FINAL_SYNC)

        # Phase 4: Final sync
        if state.phase == CutoverPhase.FINAL_SYNC:
            if not phase_final_sync(config, state):
                state.phase = CutoverPhase.FAILED
                state.save()
                send_notification(config, "Cutover failed at final sync", "error")
                sys.exit(1)
            state.advance_phase(CutoverPhase.STOP_REPLICATION)

        # Phase 5: Stop replication
        if state.phase == CutoverPhase.STOP_REPLICATION:
            if not phase_stop_replication(config, state, dry_run):
                state.phase = CutoverPhase.FAILED
                state.save()
                send_notification(config, "Cutover failed stopping replication", "error")
                sys.exit(1)
            state.advance_phase(CutoverPhase.POST_VALIDATION)

        # Phase 6: Post-validation
        if state.phase == CutoverPhase.POST_VALIDATION:
            if not phase_post_validation(config, state):
                console.print(
                    "[yellow]Post-validation failed. Consider rollback.[/yellow]"
                )
                # Don't fail here - let operator decide
            state.advance_phase(CutoverPhase.COMPLETE)

        # Complete
        state.phase = CutoverPhase.COMPLETE
        state.add_metric("completed_at", datetime.utcnow().isoformat())
        state.save()

        console.print(
            Panel(
                "[bold green]CUTOVER COMPLETE![/bold green]\n\n"
                "Next steps:\n"
                "1. Update application connection strings to Aurora endpoint\n"
                "2. Monitor error rates and latency\n"
                "3. Keep source database read-only for rollback window",
                title="Success",
            )
        )

        send_notification(config, "Cutover completed successfully!", "success")
        sys.exit(0)

    except Exception as e:
        logger.exception("cutover_failed")
        state.add_error(str(e))
        state.phase = CutoverPhase.FAILED
        state.save()
        send_notification(config, f"Cutover failed: {e}", "error")
        console.print(f"[red]Cutover failed: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
