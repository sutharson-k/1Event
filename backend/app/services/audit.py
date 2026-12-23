import json
import time

from app.permissions.policy import Actor
from app.repositories.store import Store


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def record(store: Store, actor: Actor, action: str, entity_type: str, entity_id: str, department_id: int | None = None, detail: dict | None = None) -> None:
    """Write an audit entry. Never put contact details or form answers in `detail`."""
    store.insert("AuditLogs", {
        "actor_id": actor.user_id, "actor_role": actor.role, "action": action, "entity_type": entity_type,
        "entity_id": str(entity_id), "department_id": department_id,
        "detail": json.dumps(detail or {})[:10000], "created_at": now_ms(),
    })
