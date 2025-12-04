"""
Database utility functions for migration operations.
"""

import hashlib
from contextlib import contextmanager
from typing import Any, Generator

import psycopg2
from psycopg2.extras import RealDictCursor
import structlog

from config import DatabaseConfig

logger = structlog.get_logger()


@contextmanager
def get_connection(
    config: DatabaseConfig, readonly: bool = False
) -> Generator[psycopg2.extensions.connection, None, None]:
    """
    Context manager for database connections.

    Args:
        config: Database configuration
        readonly: Set connection to read-only mode
    """
    conn = None
    try:
        conn = psycopg2.connect(
            host=config.host,
            port=config.port,
            dbname=config.name,
            user=config.username,
            password=config.password.get_secret_value(),
            sslmode=config.ssl_mode,
            connect_timeout=30,
        )
        if readonly:
            conn.set_session(readonly=True)
        yield conn
    finally:
        if conn:
            conn.close()


def get_table_row_count(
    config: DatabaseConfig, schema: str, table: str
) -> int:
    """Get exact row count for a table."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                f'SELECT COUNT(*) FROM "{schema}"."{table}"'  # noqa: S608
            )
            return cur.fetchone()[0]


def get_table_row_count_estimate(
    config: DatabaseConfig, schema: str, table: str
) -> int:
    """Get estimated row count from pg_stat (faster for large tables)."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT reltuples::bigint AS estimate
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND c.relname = %s
                """,
                (schema, table),
            )
            result = cur.fetchone()
            return result[0] if result else 0


def get_all_tables(config: DatabaseConfig, schema: str = "public") -> list[dict]:
    """Get all tables in a schema with row counts."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    t.table_name,
                    c.reltuples::bigint AS row_estimate,
                    pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size
                FROM information_schema.tables t
                JOIN pg_class c ON c.relname = t.table_name
                JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = t.table_schema
                WHERE t.table_schema = %s
                AND t.table_type = 'BASE TABLE'
                ORDER BY c.reltuples DESC
                """,
                (schema,),
            )
            return cur.fetchall()


def get_primary_key_columns(
    config: DatabaseConfig, schema: str, table: str
) -> list[str]:
    """Get primary key columns for a table."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.attname
                FROM pg_index i
                JOIN pg_attribute a ON a.attrelid = i.indrelid
                    AND a.attnum = ANY(i.indkey)
                JOIN pg_class c ON c.oid = i.indrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE i.indisprimary
                AND n.nspname = %s
                AND c.relname = %s
                ORDER BY array_position(i.indkey, a.attnum)
                """,
                (schema, table),
            )
            return [row[0] for row in cur.fetchall()]


def calculate_table_checksum(
    config: DatabaseConfig,
    schema: str,
    table: str,
    columns: list[str] | None = None,
    sample_size: int | None = None,
) -> str:
    """
    Calculate MD5 checksum for table data.

    Args:
        config: Database configuration
        schema: Schema name
        table: Table name
        columns: Columns to include (all if None)
        sample_size: Number of rows to sample (all if None)
    """
    with get_connection(config, readonly=True) as conn:
        with conn.cursor() as cur:
            # Get columns if not specified
            if columns is None:
                cur.execute(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position
                    """,
                    (schema, table),
                )
                columns = [row[0] for row in cur.fetchall()]

            # Build column expression for hashing
            col_expr = " || ".join(
                [f'COALESCE("{col}"::text, \'NULL\')' for col in columns]
            )

            # Build query
            query = f"""
                SELECT MD5(STRING_AGG(row_hash, '' ORDER BY row_hash))
                FROM (
                    SELECT MD5({col_expr}) AS row_hash
                    FROM "{schema}"."{table}"
                    {"LIMIT " + str(sample_size) if sample_size else ""}
                ) subq
            """  # noqa: S608

            cur.execute(query)
            result = cur.fetchone()
            return result[0] if result and result[0] else ""


def get_sequence_values(config: DatabaseConfig, schema: str = "public") -> dict[str, int]:
    """Get current values of all sequences in schema."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sequencename, last_value
                FROM pg_sequences
                WHERE schemaname = %s
                """,
                (schema,),
            )
            return {row[0]: row[1] for row in cur.fetchall()}


def get_active_connections(config: DatabaseConfig) -> list[dict]:
    """Get active connections to the database."""
    with get_connection(config, readonly=True) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    pid,
                    usename,
                    application_name,
                    client_addr,
                    state,
                    query_start,
                    NOW() - query_start AS query_duration,
                    LEFT(query, 100) AS query_preview
                FROM pg_stat_activity
                WHERE datname = current_database()
                AND pid != pg_backend_pid()
                ORDER BY query_start DESC NULLS LAST
                """
            )
            return cur.fetchall()


def terminate_connections(
    config: DatabaseConfig,
    exclude_users: list[str] | None = None,
    exclude_apps: list[str] | None = None,
) -> int:
    """
    Terminate connections to the database.

    Args:
        config: Database configuration
        exclude_users: Users to exclude from termination
        exclude_apps: Application names to exclude

    Returns:
        Number of connections terminated
    """
    exclude_users = exclude_users or []
    exclude_apps = exclude_apps or ["dms", "replication"]

    with get_connection(config) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = current_database()
                AND pid != pg_backend_pid()
                AND usename != ALL(%s)
                AND application_name NOT ILIKE ALL(%s)
                """,
                (
                    exclude_users,
                    [f"%{app}%" for app in exclude_apps],
                ),
            )
            return cur.rowcount


def run_sample_queries(
    config: DatabaseConfig, queries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Run sample queries and return results with timing.

    Args:
        config: Database configuration
        queries: List of query dicts with 'name' and 'sql' keys
    """
    results = []
    with get_connection(config, readonly=True) as conn:
        for query in queries:
            with conn.cursor() as cur:
                try:
                    cur.execute("EXPLAIN ANALYZE " + query["sql"])
                    explain_result = cur.fetchall()
                    execution_time = None
                    for row in explain_result:
                        if "Execution Time:" in row[0]:
                            execution_time = float(
                                row[0].split("Execution Time:")[1].split("ms")[0].strip()
                            )
                            break

                    results.append({
                        "name": query["name"],
                        "success": True,
                        "execution_time_ms": execution_time,
                    })
                except Exception as e:
                    results.append({
                        "name": query["name"],
                        "success": False,
                        "error": str(e),
                    })
    return results
