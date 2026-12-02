
import json
from datetime import datetime, timezone


def log_event(conn, invoice_id, event_type, actor, details=None):
    timestamp = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO audit_log (
            invoice_id,
            event_type,
            actor,
            details_json,
            created_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            invoice_id,
            event_type,
            actor,
            json.dumps(details or {}, default=str),
            timestamp
        )
    )
