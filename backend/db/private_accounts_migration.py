"""Additive private-account and durable-operation revisions.

Each statement is safe to repeat. Existing rows preserve approval preferences.
The deployment migration runner records completion in its transaction.
"""
import logging

from sqlalchemy import inspect, text

log = logging.getLogger(__name__)


def upgrade(conn):
    json_type = 'JSONB' if conn.dialect.name == 'postgresql' else 'JSON'
    fields = {
        'page_metrics': {'followers_count': 'INTEGER'},
        'users': {'timezone': "VARCHAR(64) NOT NULL DEFAULT 'America/New_York'", 'daily_text_limit': 'INTEGER NOT NULL DEFAULT 100', 'daily_image_limit': 'INTEGER NOT NULL DEFAULT 25', 'totp_secret': 'TEXT', 'totp_pending_secret': 'TEXT', 'totp_last_counter': 'BIGINT', 'recovery_code_hashes': f"{json_type} NOT NULL DEFAULT '[]'"},
        'auth_sessions': {'label': "VARCHAR(255) NOT NULL DEFAULT ''"},
        'posts': {'request_key': 'VARCHAR(192)', 'request_fingerprint': 'VARCHAR(64)', 'revision': 'INTEGER NOT NULL DEFAULT 1'},
        'comments': {'reply_started_at': 'TIMESTAMP WITH TIME ZONE' if conn.dialect.name == 'postgresql' else 'TIMESTAMP', 'reply_error': 'TEXT'},
        'pages': {'credential_issue_at': 'TIMESTAMP WITH TIME ZONE' if conn.dialect.name == 'postgresql' else 'TIMESTAMP'},
    }
    for table, columns in fields.items():
        if conn.dialect.name == 'postgresql':
            for name, ddl in columns.items():
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {ddl}'))
            continue
        existing = {col['name'] for col in inspect(conn).get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {ddl}'))
    # Wave 22: best-effort like the other unique indexes — legacy
    # duplicate request_keys must not brick every boot. Savepoint so
    # a failure does not poison the Postgres migration transaction;
    # clean duplicates and restart to get the index.
    try:
        with conn.begin_nested():
            conn.execute(text(
                'CREATE UNIQUE INDEX IF NOT EXISTS uq_posts_request_key '
                'ON posts(request_key)'))
    except Exception:
        log.warning(
            'migration: could not create uq_posts_request_key (legacy '
            'duplicate data?); continuing without it — clean '
            'duplicates and restart', exc_info=True)


def record_versions(conn):
    conn.execute(text('CREATE TABLE IF NOT EXISTS schema_revisions (revision VARCHAR(64) PRIMARY KEY, applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)'))
    for revision in ('001_core_additive', '002_private_accounts_jobs_replies', '003_operations_monitoring'):
        conn.execute(text('INSERT INTO schema_revisions(revision) VALUES (:revision) ON CONFLICT(revision) DO NOTHING'), {'revision': revision})
