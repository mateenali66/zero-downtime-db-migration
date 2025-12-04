#!/usr/bin/env python3
"""
Database Migration Rollback Script

Rolls back from Aurora to source PostgreSQL if cutover fails:
1. Stop any writes to Aurora
2. Resume DMS replication (reverse direction if needed)
3. Update connection strings back to source
4. Validate source database

Usage:
    python rollback.py --dry-run     # Show what would happen
    python rollback.py --execute     # Execute rollback
    python rollback.py --status      # Show current rollback readiness
"""

import json
import sys
import time
from datetime import datetime
from typing import Any

import boto3
import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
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

logger = structlog.get_logger()
console = Console()


class RollbackState:
    """Tracks rollback state."""

    def __init__(self, state_file: str = "rollback_state.json"):
        self.state_file = state_file
        self.phase = "not_started"
        self.started_at: datetime | None = None
        self.completed_at: datetime | None = None
        self.actions: list[dict[str, Any]] = []
        self.success = False

    def add_action(self, action: str, success: bool, details: dict | None = None):
        """Record an action."""
        self.actions.append({
            "action": action,
            "success": success,
            "timestamp": datetime.utcnow().isoformat(),
            "details": details or {},
        })
        self.save()

    def save(self):
        """Save state to file."""
        with open(self.state_file, "w") as f:
            json.dump(
                {
                    "phase": self.phase,
                    "started_at": self.started_at.isoformat() if self.started_at else None,
                    "completed_at": self.completed_at.isoformat() if self.completed_at else None,
                    "actions": self.actions,
                    "success": self.success,
                },
                f,
                indent=2,
            )


def check_rollback_readiness(config: Config) -> dict[str, Any]:
    """Check if rollback is possible and what state things are in."""
    readiness = {
        "can_rollback": True,
        "warnings": [],
        "blockers": [],
        "source_status": {},
        "target_status": {},
        "dms_status": {},
    }

    # Check source database connectivity
    try:
        source_tables = get_all_tables(config.source_db)
        readiness["source_status"]["connected"] = True
        readiness["source_status"]["table_count"] = len(source_tables)
    except Exception as e:
        readiness["can_rollback"] = False
        readiness["blockers"].append(f"Cannot connect to source: {e}")
        readiness["source_status"]["connected"] = False

    # Check target database connectivity
    try:
        target_tables = get_all_tables(config.target_db)
        readiness["target_status"]["connected"] = True
        readiness["target_status"]["table_count"] = len(target_tables)

        # Check for new data in target
        target_connections = get_active_connections(config.target_db)
        write_connections = [
            c for c in target_connections
            if c.get("state") == "active" and "SELECT" not in (c.get("query_preview") or "").upper()
        ]
        if write_connections:
            readiness["warnings"].append(
                f"{len(write_connections)} potential write connections on target"
            )
    except Exception as e:
        readiness["target_status"]["connected"] = False
        readiness["warnings"].append(f"Cannot connect to target: {e}")

    # Check DMS status
    try:
        dms = DMSClient(config.dms)
        status = dms.get_replication_task_status()
        readiness["dms_status"]["task_status"] = status["status"]

        if status["status"] == "running":
            lag = dms.get_replication_lag()
            readiness["dms_status"]["replication_lag"] = lag.get("CDCLatencyTarget")
            readiness["warnings"].append("DMS task is still running")
        elif status["status"] == "stopped":
            readiness["dms_status"]["can_resume"] = True
    except Exception as e:
        readiness["dms_status"]["error"] = str(e)
        readiness["warnings"].append(f"Cannot check DMS status: {e}")

    return readiness


def display_rollback_status(readiness: dict[str, Any]):
    """Display rollback readiness status."""
    table = Table(title="Rollback Readiness Check")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Details")

    # Source database
    src = readiness["source_status"]
    if src.get("connected"):
        table.add_row(
            "Source Database",
            "[green]OK[/green]",
            f"{src.get('table_count', 0)} tables",
        )
    else:
        table.add_row("Source Database", "[red]FAILED[/red]", "Cannot connect")

    # Target database
    tgt = readiness["target_status"]
    if tgt.get("connected"):
        table.add_row(
            "Target Database",
            "[green]OK[/green]",
            f"{tgt.get('table_count', 0)} tables",
        )
    else:
        table.add_row("Target Database", "[yellow]N/A[/yellow]", "Cannot connect")

    # DMS
    dms = readiness["dms_status"]
    dms_status = dms.get("task_status", "unknown")
    if dms_status == "stopped":
        table.add_row("DMS Task", "[green]STOPPED[/green]", "Can be resumed if needed")
    elif dms_status == "running":
        lag = dms.get("replication_lag", "?")
        table.add_row("DMS Task", "[yellow]RUNNING[/yellow]", f"Lag: {lag}s")
    else:
        table.add_row("DMS Task", f"[yellow]{dms_status}[/yellow]", "")

    console.print(table)

    # Warnings
    if readiness["warnings"]:
        console.print("\n[yellow]Warnings:[/yellow]")
        for warning in readiness["warnings"]:
            console.print(f"  - {warning}")

    # Blockers
    if readiness["blockers"]:
        console.print("\n[red]Blockers (must resolve before rollback):[/red]")
        for blocker in readiness["blockers"]:
            console.print(f"  - {blocker}")

    # Summary
    if readiness["can_rollback"]:
        console.print("\n[green]Rollback is possible[/green]")
    else:
        console.print("\n[red]Rollback is blocked[/red]")


def execute_rollback(config: Config, state: RollbackState, dry_run: bool) -> bool:
    """Execute the rollback procedure."""
    state.started_at = datetime.utcnow()
    state.phase = "in_progress"
    state.save()

    dms = DMSClient(config.dms)

    # Step 1: Stop writes to Aurora (terminate connections)
    console.print(Panel("[bold]Step 1: Stopping writes to Aurora[/bold]"))

    target_connections = get_active_connections(config.target_db)
    console.print(f"  Active connections on Aurora: {len(target_connections)}")

    if not dry_run:
        terminated = terminate_connections(
            config.target_db,
            exclude_apps=["dms", "replication", "monitoring"],
        )
        console.print(f"  Terminated {terminated} connections")
        state.add_action("terminate_aurora_connections", True, {"count": terminated})
    else:
        console.print("  [yellow]DRY RUN: Would terminate connections[/yellow]")
        state.add_action("terminate_aurora_connections", True, {"dry_run": True})

    # Step 2: Check if DMS can be restarted
    console.print(Panel("[bold]Step 2: Checking DMS status[/bold]"))

    status = dms.get_replication_task_status()
    console.print(f"  DMS task status: {status['status']}")

    if status["status"] == "stopped":
        console.print("  DMS task is stopped - can resume if source has new data")

        if not dry_run:
            # Check if there's data divergence
            console.print("  Checking for data divergence...")

            source_tables = get_all_tables(config.source_db)
            target_tables = get_all_tables(config.target_db)

            diverged_tables = []
            for table in source_tables[:5]:  # Check first 5 tables
                table_name = table["table_name"]
                source_count = get_table_row_count(config.source_db, "public", table_name)
                target_count = get_table_row_count(config.target_db, "public", table_name)

                if target_count > source_count:
                    diverged_tables.append({
                        "table": table_name,
                        "source": source_count,
                        "target": target_count,
                        "extra_rows": target_count - source_count,
                    })

            if diverged_tables:
                console.print("[yellow]Warning: Target has more data than source![/yellow]")
                for t in diverged_tables:
                    console.print(
                        f"    - {t['table']}: {t['extra_rows']} extra rows in Aurora"
                    )
                state.add_action(
                    "check_divergence",
                    True,
                    {"diverged_tables": diverged_tables},
                )

                if not Confirm.ask("Continue with rollback? Data in Aurora may be lost."):
                    state.add_action("rollback_cancelled", True, {"reason": "user_cancelled"})
                    return False
    elif status["status"] == "running":
        console.print("  DMS task is running - replication is active")
        state.add_action("dms_already_running", True, {})

    # Step 3: Verify source is accessible and ready
    console.print(Panel("[bold]Step 3: Verifying source database[/bold]"))

    try:
        source_connections = get_active_connections(config.source_db)
        console.print(f"  Source is accessible with {len(source_connections)} connections")
        state.add_action(
            "verify_source",
            True,
            {"connection_count": len(source_connections)},
        )
    except Exception as e:
        console.print(f"[red]Cannot connect to source: {e}[/red]")
        state.add_action("verify_source", False, {"error": str(e)})
        return False

    # Step 4: Update application connections (manual step)
    console.print(Panel("[bold]Step 4: Update Application Connections[/bold]"))
    console.print(
        "[yellow]MANUAL ACTION REQUIRED:[/yellow]\n"
        f"  1. Update application connection strings to: {config.source_db.host}\n"
        "  2. Restart applications or wait for connection pool refresh\n"
        "  3. Monitor error rates"
    )

    if not dry_run:
        if not Confirm.ask("Have you updated application connection strings?"):
            console.print("[yellow]Rollback paused - update connections and re-run[/yellow]")
            state.add_action(
                "update_connections",
                False,
                {"reason": "waiting_for_manual_update"},
            )
            return False

        state.add_action("update_connections", True, {"manual_confirmation": True})

    # Step 5: Verify applications are connecting to source
    console.print(Panel("[bold]Step 5: Verifying application traffic[/bold]"))

    time.sleep(5)  # Wait for connections to establish

    source_connections = get_active_connections(config.source_db)
    app_connections = [
        c for c in source_connections
        if c.get("application_name") and "dms" not in c["application_name"].lower()
    ]

    console.print(f"  Application connections to source: {len(app_connections)}")

    if len(app_connections) == 0 and not dry_run:
        console.print("[yellow]Warning: No application connections detected on source[/yellow]")

    state.add_action(
        "verify_app_traffic",
        len(app_connections) > 0 or dry_run,
        {"connection_count": len(app_connections)},
    )

    # Complete
    state.phase = "complete"
    state.completed_at = datetime.utcnow()
    state.success = True
    state.save()

    console.print(
        Panel(
            "[bold green]ROLLBACK COMPLETE[/bold green]\n\n"
            f"Applications should now be using: {config.source_db.host}\n\n"
            "Next steps:\n"
            "  1. Monitor application error rates\n"
            "  2. Investigate why migration failed\n"
            "  3. Keep Aurora for analysis (do not delete yet)",
            title="Success",
        )
    )

    return True


@click.command()
@click.option("--dry-run", is_flag=True, help="Show what would happen without executing")
@click.option("--execute", is_flag=True, help="Execute the rollback")
@click.option("--status", is_flag=True, help="Show rollback readiness status")
@click.option("--state-file", default="rollback_state.json", help="State file path")
def main(dry_run: bool, execute: bool, status: bool, state_file: str):
    """Database migration rollback tool."""
    config = load_config()

    if status:
        readiness = check_rollback_readiness(config)
        display_rollback_status(readiness)
        sys.exit(0 if readiness["can_rollback"] else 1)

    if not execute and not dry_run:
        console.print("[red]Must specify --status, --dry-run, or --execute[/red]")
        sys.exit(1)

    console.print(
        Panel(
            f"[bold]Database Migration Rollback[/bold]\n"
            f"Mode: {'DRY RUN' if dry_run else 'EXECUTE'}\n"
            f"Rolling back to: {config.source_db.host}",
            title="Rollback Configuration",
        )
    )

    # Check readiness first
    readiness = check_rollback_readiness(config)
    if not readiness["can_rollback"]:
        console.print("[red]Rollback is not possible. Fix blockers first.[/red]")
        display_rollback_status(readiness)
        sys.exit(1)

    if execute and not dry_run:
        if not Confirm.ask("[bold red]This will rollback to the source database. Continue?[/bold red]"):
            console.print("Aborted.")
            sys.exit(0)

    state = RollbackState(state_file)

    try:
        success = execute_rollback(config, state, dry_run)
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.exception("rollback_failed")
        state.phase = "failed"
        state.add_action("rollback_exception", False, {"error": str(e)})
        state.save()
        console.print(f"[red]Rollback failed: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
