"""Registration forms: an editable draft, immutable published versions, and answer checking."""
import json
import math
from datetime import date
from typing import Any

from fastapi.exceptions import RequestValidationError

from app.errors import ApiError
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.forms import FormDraft
from app.services import audit

MAX_JSON = 10_000


def field_errors(errors: dict[str, str]) -> RequestValidationError:
    """Per-field messages in the API's usual error shape. Keys are dotted body paths."""
    return RequestValidationError([{"loc": ("body", name), "msg": text, "type": "value_error"} for name, text in errors.items()])


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def fields_of(version: Row | None) -> list[dict]:
    return json.loads(version["fields_json"]) if version else []


def current_version(store: Store, event: Row) -> Row | None:
    return store.get("FormVersions", event["form_version_id"]) if event["form_version_id"] else None


def public_view(store: Store, event: Row) -> dict:
    version = current_version(store, event)
    return {"versionId": version["id"] if version else None, "fields": fields_of(version)}


def draft_view(store: Store, event: Row) -> dict:
    row = store.one("FormDefinitions", [("event_id", "=", event["id"])])
    version = current_version(store, event)
    fields = json.loads(row["draft_fields"]) if row and row["draft_fields"] else fields_of(version)
    return {
        "fields": fields, "versionId": version["id"] if version else None,
        "versionNumber": version["version_number"] if version else None,
        "hasUnpublishedChanges": fields != fields_of(version), "updatedAt": row["updated_at"] if row else None,
    }


def _upsert_definition(store: Store, event_id: str, values: Row) -> None:
    where = [("event_id", "=", event_id)]
    row = store.one("FormDefinitions", where)
    if row is None:
        try:
            store.insert("FormDefinitions", {"event_id": event_id, **values})
            return
        except DuplicateValue:
            row = store.one("FormDefinitions", where)
    store.update("FormDefinitions", row["id"], values)


def save_draft(store: Store, event: Row, draft: FormDraft) -> dict:
    text = _dump([f.model_dump(by_alias=True, exclude_none=True) for f in draft.fields])
    if len(text) > MAX_JSON:
        raise ApiError(422, "form_too_long", "This form is too long. Shorten the labels, help text or options.")
    _upsert_definition(store, event["id"], {"draft_fields": text, "updated_at": audit.now_ms()})
    return draft_view(store, event)


def publish(store: Store, event: Row, user_id: str) -> dict:
    row = store.one("FormDefinitions", [("event_id", "=", event["id"])])
    if row is None or not row["draft_fields"]:
        raise ApiError(409, "no_form_draft", "Save the form before publishing it.")
    fields = json.loads(row["draft_fields"])
    if fields != fields_of(current_version(store, event)):
        version_id = _new_version(store, event, fields, user_id) if fields else None
        event = store.update("Events", event["id"], {"form_version_id": version_id})
    return draft_view(store, event)


def _new_version(store: Store, event: Row, fields: list[dict], user_id: str) -> str:
    versions = store.find("FormVersions", [("event_id", "=", event["id"])], order="version_number")
    # A key keeps its meaning for the life of the event, so exports can line answers up across versions.
    types = {f["key"]: f["type"] for v in versions for f in fields_of(v)}
    changed = {f"fields.{i}.key": "This key was already published with another type. Use a new key."
               for i, f in enumerate(fields) if types.get(f["key"], f["type"]) != f["type"]}
    if changed:
        raise field_errors(changed)
    number = versions[-1]["version_number"] if versions else 0
    for _ in range(20):
        number += 1
        try:
            version = store.insert("FormVersions", {
                "version_key": f"{event['id']}:{number}", "event_id": event["id"], "version_number": number,
                "fields_json": _dump(fields), "published_by": user_id, "created_at": audit.now_ms(),
            })
        except DuplicateValue:
            continue
        _upsert_definition(store, event["id"], {"latest_version": number})
        return version["id"]
    raise ApiError(503, "busy", "The form could not be published. Please try again.")


def check_answers(store: Store, event: Row, version_id: str | None, answers: dict[str, Any]) -> str | None:
    """Return the answers as JSON ready to store, or None when the event has no form."""
    version = current_version(store, event)
    if (version["id"] if version else None) != version_id:
        raise ApiError(409, "form_changed", "This form was updated. Reload it and check your answers.")
    fields = fields_of(version)
    known = {f["key"] for f in fields}
    errors = {f"answers.{k[:60]}": "This question is not on the form." for k in answers if k not in known}
    clean = {}
    for field in fields:
        value = answers.get(field["key"])
        if isinstance(value, str):
            value = value.strip()
        # An unticked optional box is an answer; an unticked required one is not.
        if value is None or value == "" or value == [] or (value is False and field["required"]):
            if field["required"]:
                errors[f"answers.{field['key']}"] = "This is required."
            continue
        problem = _problem(field, value)
        if problem:
            errors[f"answers.{field['key']}"] = problem
        else:
            clean[field["key"]] = value
    if errors:
        raise field_errors(errors)
    if version is None:
        return None
    text = _dump(clean)
    if len(text) > MAX_JSON:
        raise ApiError(422, "answers_too_long", "Your answers are too long. Please shorten them.")
    return text


def _problem(field: dict, value: Any) -> str | None:
    kind, options = field["type"], field.get("options")
    if kind in ("short_text", "long_text"):
        limit = field.get("maxLength") or (200 if kind == "short_text" else 2000)
        if not isinstance(value, str):
            return "Enter text."
        return f"Use {limit} characters or fewer." if len(value) > limit else None
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= 10**15 or not math.isfinite(value):
            return "Enter a number."
        if field.get("min") is not None and value < field["min"]:
            return f"Enter {field['min']:g} or more."
        if field.get("max") is not None and value > field["max"]:
            return f"Enter {field['max']:g} or less."
        return None
    if kind == "date":
        try:
            return None if isinstance(value, str) and date.fromisoformat(value).isoformat() == value else "Enter a valid date."
        except ValueError:
            return "Enter a valid date."
    if kind == "consent" or not options:
        return None if isinstance(value, bool) else "Tick or clear this box."
    if kind == "checkbox":
        ok = isinstance(value, list) and all(isinstance(v, str) and v in options for v in value) and len(set(value)) == len(value)
        return None if ok else "Choose from the listed options."
    return None if isinstance(value, str) and value in options else "Choose one of the listed options."
