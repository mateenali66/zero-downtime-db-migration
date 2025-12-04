"""
AWS DMS utility functions for migration operations.
"""

import time
from typing import Any

import boto3
from botocore.exceptions import ClientError
import structlog

from config import DMSConfig

logger = structlog.get_logger()


class DMSClient:
    """Client for AWS DMS operations."""

    def __init__(self, config: DMSConfig):
        self.config = config
        self.client = boto3.client("dms", region_name=config.aws_region)

    def get_replication_task_status(self) -> dict[str, Any]:
        """Get current status of the replication task."""
        response = self.client.describe_replication_tasks(
            Filters=[
                {
                    "Name": "replication-task-arn",
                    "Values": [self.config.replication_task_arn],
                }
            ]
        )

        if not response["ReplicationTasks"]:
            raise ValueError(
                f"Replication task not found: {self.config.replication_task_arn}"
            )

        task = response["ReplicationTasks"][0]
        return {
            "status": task["Status"],
            "stop_reason": task.get("StopReason"),
            "replication_task_stats": task.get("ReplicationTaskStats", {}),
            "cdc_start_position": task.get("CdcStartPosition"),
            "cdc_stop_position": task.get("CdcStopPosition"),
        }

    def get_replication_lag(self) -> dict[str, float]:
        """Get CDC replication lag in seconds."""
        cloudwatch = boto3.client("cloudwatch", region_name=self.config.aws_region)

        # Extract task ID from ARN
        task_id = self.config.replication_task_arn.split(":")[-1]
        instance_id = self.config.replication_instance_arn.split(":")[-1]

        metrics = {}
        for metric_name in ["CDCLatencySource", "CDCLatencyTarget"]:
            response = cloudwatch.get_metric_statistics(
                Namespace="AWS/DMS",
                MetricName=metric_name,
                Dimensions=[
                    {"Name": "ReplicationInstanceIdentifier", "Value": instance_id},
                    {"Name": "ReplicationTaskIdentifier", "Value": task_id},
                ],
                StartTime=time.time() - 300,  # Last 5 minutes
                EndTime=time.time(),
                Period=60,
                Statistics=["Average"],
            )

            if response["Datapoints"]:
                # Get most recent datapoint
                latest = max(response["Datapoints"], key=lambda x: x["Timestamp"])
                metrics[metric_name] = latest["Average"]
            else:
                metrics[metric_name] = None

        return metrics

    def get_table_statistics(self) -> list[dict[str, Any]]:
        """Get table-level statistics for the replication task."""
        response = self.client.describe_table_statistics(
            ReplicationTaskArn=self.config.replication_task_arn,
            MaxRecords=500,
        )

        return [
            {
                "schema": table["SchemaName"],
                "table": table["TableName"],
                "inserts": table.get("Inserts", 0),
                "updates": table.get("Updates", 0),
                "deletes": table.get("Deletes", 0),
                "full_load_rows": table.get("FullLoadRows", 0),
                "full_load_condtnl_chk_failed": table.get(
                    "FullLoadCondtnlChkFailedRows", 0
                ),
                "full_load_error_rows": table.get("FullLoadErrorRows", 0),
                "last_update_time": table.get("LastUpdateTime"),
                "state": table.get("TableState"),
                "validation_state": table.get("ValidationState"),
                "validation_failures": table.get("ValidationFailedRecords", 0),
                "validation_pending": table.get("ValidationPendingRecords", 0),
            }
            for table in response.get("TableStatistics", [])
        ]

    def get_pending_changes(self) -> int:
        """Get number of pending CDC changes."""
        status = self.get_replication_task_status()
        stats = status.get("replication_task_stats", {})
        return (
            stats.get("TablesLoading", 0)
            + stats.get("TablesQueued", 0)
            + stats.get("FullLoadProgressPercent", 0) < 100
        )

    def start_replication_task(self, start_type: str = "start-replication") -> bool:
        """
        Start the replication task.

        Args:
            start_type: One of 'start-replication', 'resume-processing', 'reload-target'
        """
        try:
            self.client.start_replication_task(
                ReplicationTaskArn=self.config.replication_task_arn,
                StartReplicationTaskType=start_type,
            )
            logger.info("replication_task_started", start_type=start_type)
            return True
        except ClientError as e:
            logger.error("failed_to_start_replication", error=str(e))
            return False

    def stop_replication_task(self) -> bool:
        """Stop the replication task."""
        try:
            self.client.stop_replication_task(
                ReplicationTaskArn=self.config.replication_task_arn
            )
            logger.info("replication_task_stopped")
            return True
        except ClientError as e:
            logger.error("failed_to_stop_replication", error=str(e))
            return False

    def wait_for_task_status(
        self,
        target_status: str,
        timeout_seconds: int = 300,
        poll_interval: int = 10,
    ) -> bool:
        """Wait for the replication task to reach a specific status."""
        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            status = self.get_replication_task_status()
            current_status = status["status"]

            logger.info(
                "waiting_for_task_status",
                current=current_status,
                target=target_status,
            )

            if current_status == target_status:
                return True

            if current_status in ["failed", "stopped"] and target_status not in [
                "failed",
                "stopped",
            ]:
                logger.error("task_in_unexpected_state", status=current_status)
                return False

            time.sleep(poll_interval)

        logger.error("timeout_waiting_for_status", target=target_status)
        return False

    def wait_for_cdc_sync(
        self,
        max_lag_seconds: float = 5,
        timeout_seconds: int = 600,
        poll_interval: int = 10,
    ) -> bool:
        """Wait for CDC to catch up to near-zero lag."""
        start_time = time.time()
        consecutive_low_lag = 0
        required_consecutive = 3  # Require 3 consecutive low-lag readings

        while time.time() - start_time < timeout_seconds:
            lag = self.get_replication_lag()
            target_lag = lag.get("CDCLatencyTarget")

            if target_lag is not None:
                logger.info("cdc_lag_check", target_lag_seconds=target_lag)

                if target_lag <= max_lag_seconds:
                    consecutive_low_lag += 1
                    if consecutive_low_lag >= required_consecutive:
                        logger.info("cdc_in_sync", lag_seconds=target_lag)
                        return True
                else:
                    consecutive_low_lag = 0

            time.sleep(poll_interval)

        logger.error("timeout_waiting_for_cdc_sync")
        return False

    def run_validation(self) -> dict[str, Any]:
        """Trigger DMS validation and wait for results."""
        # Reload table statistics with validation
        self.client.reload_tables(
            ReplicationTaskArn=self.config.replication_task_arn,
            TablesToReload=[{"SchemaName": "%", "TableName": "%"}],
            ReloadOption="validate-only",
        )

        # Wait for validation to complete
        time.sleep(30)

        # Get validation results
        stats = self.get_table_statistics()
        return {
            "total_tables": len(stats),
            "validated": sum(1 for t in stats if t["validation_state"] == "Validated"),
            "pending": sum(
                1 for t in stats if t["validation_state"] == "Pending records"
            ),
            "failed": sum(1 for t in stats if t["validation_state"] == "Mismatched records"),
            "not_enabled": sum(
                1 for t in stats if t["validation_state"] == "Not enabled"
            ),
            "tables": stats,
        }
