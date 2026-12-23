"""Data access. Services depend on `Store`; tests use `MemoryStore`.

Rows are plain dicts keyed by column name plus `id` (the ROWID, as a string).
"""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from fastapi import Depends
from zcatalyst_sdk.exceptions import CatalystAPIError

from app.catalyst.gateway import CatalystGateway, get_gateway
from app.errors import ApiError

Row = dict[str, Any]
Where = list[tuple[str, str, Any]]  # (column, operator, value); operators below
OPERATORS = {"=", "!=", "<", "<=", ">", ">=", "in"}
PAGE = 300  # ZCQL returns at most 300 rows per query


@dataclass(frozen=True)
class Column:
    type: str
    mandatory: bool
    unique: bool
    max_length: int | None


def _load_schema() -> dict[str, dict[str, Column]]:
    tables = {}
    for line in (Path(__file__).with_name("schema.txt")).read_text("utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        table, _, rest = line.partition(":")
        columns = {}
        for item in rest.split():
            name, kind = item.split("=")
            code = kind.rstrip("!*?")
            columns[name] = Column(code[0], "!" in kind, "*" in kind, int(code[1:]) if code[0] == "v" else None)
        tables[table] = columns
    return tables


SCHEMA = _load_schema()


class DuplicateValue(Exception):
    """A unique column already holds this value. `column` is None if unknown."""

    def __init__(self, column: str | None = None):
        super().__init__(column)
        self.column = column


class Store(Protocol):
    def find(self, table: str, where: Where = (), order: str | None = None, limit: int | None = None, offset: int = 0) -> list[Row]: ...
    def one(self, table: str, where: Where) -> Row | None: ...
    def get(self, table: str, row_id: str | int) -> Row | None: ...
    def count(self, table: str, where: Where = ()) -> int: ...
    def insert(self, table: str, values: Row) -> Row: ...
    def update(self, table: str, row_id: str | int, values: Row) -> Row: ...
    def delete(self, table: str, row_id: str | int) -> None: ...


def column_type(table: str, name: str) -> str:
    if name == "id":
        return "b"
    try:
        return SCHEMA[table][name].type
    except KeyError:
        raise ValueError(f"Unknown column {table}.{name}") from None


def coerce(kind: str, value: Any) -> Any:
    if value is None:
        return None
    if kind in "ib":
        return int(value)
    if kind == "d":
        return float(value)
    if kind == "f":
        return value if isinstance(value, bool) else str(value).lower() == "true"
    return str(value)


def literal(kind: str, value: Any) -> str:
    """Render a ZCQL literal. Text that could end a string is refused, not escaped."""
    value = coerce(kind, value)
    if value is None:
        raise ValueError("Null is not supported in filters")
    if kind == "f":
        return "true" if value else "false"
    if kind in "ibd":
        return str(value)
    if not re.fullmatch(r"[\w @.:+|/-]*", value, re.ASCII):
        raise ValueError("Unsupported characters in filter value")
    return f"'{value}'"


def build_where(table: str, where: Where) -> str:
    parts = []
    for name, op, value in where:
        kind = column_type(table, name)
        if op not in OPERATORS:
            raise ValueError(f"Unsupported operator {op}")
        column = f"{table}.{'ROWID' if name == 'id' else name}"
        if op == "in":
            parts.append(f"{column} in ({', '.join(literal(kind, v) for v in value)})")
        else:
            parts.append(f"{column} {op} {literal(kind, value)}")
    return f" WHERE {' AND '.join(parts)}" if parts else ""


def build_order(table: str, order: str | None) -> str:
    """`order` is a column name; a leading '-' means descending."""
    name = (order or "id").lstrip("-")
    column_type(table, name)
    return f" ORDER BY {table}.{'ROWID' if name == 'id' else name} {'DESC' if (order or '').startswith('-') else 'ASC'}"


def _check(table: str, values: Row, inserting: bool) -> Row:
    columns = SCHEMA[table]
    clean = {}
    for name, value in values.items():
        if name not in columns:
            raise ValueError(f"Unknown column {table}.{name}")
        clean[name] = coerce(columns[name].type, value)
        limit = columns[name].max_length or (10000 if columns[name].type == "t" else None)
        if limit and clean[name] is not None and len(clean[name]) > limit:
            raise ApiError(422, "too_long", f"{name} must be {limit} characters or fewer.")
    for name, column in columns.items():
        if column.mandatory and (inserting or name in clean) and clean.get(name) in (None, ""):
            raise ValueError(f"{table}.{name} is required")
    return clean


class CatalystStore:
    def __init__(self, gateway: CatalystGateway):
        self._gateway = gateway

    def _query(self, zcql: str) -> list[dict]:
        with self._gateway.app("admin") as app:
            return app.zcql().execute_query(zcql) or []

    @staticmethod
    def _row(table: str, raw: dict) -> Row:
        row = {name: coerce(col.type, raw.get(name)) for name, col in SCHEMA[table].items()}
        return {"id": str(raw["ROWID"]), **row}

    def find(self, table, where=(), order=None, limit=None, offset=0):
        if any(op == "in" and not value for _, op, value in where):
            return []
        names = ", ".join(f"{table}.{n}" for n in ("ROWID", *SCHEMA[table]))
        base = f"SELECT {names} FROM {table}{build_where(table, where)}{build_order(table, order)}"
        rows: list[Row] = []
        while limit is None or len(rows) < limit:
            size = PAGE if limit is None else min(PAGE, limit - len(rows))
            batch = self._query(f"{base} LIMIT {int(offset) + len(rows)},{size}")
            rows += [self._row(table, item[table]) for item in batch]
            if len(batch) < size:
                break
        return rows

    def one(self, table, where):
        rows = self.find(table, where, limit=1)
        return rows[0] if rows else None

    def get(self, table, row_id):
        return self.one(table, [("id", "=", row_id)])

    def count(self, table, where=()):
        if any(op == "in" and not value for _, op, value in where):
            return 0
        rows = self._query(f"SELECT COUNT({table}.ROWID) FROM {table}{build_where(table, where)}")
        return int(next(iter(rows[0][table].values()))) if rows else 0

    def _write(self, table, action):
        try:
            with self._gateway.app("admin") as app:
                return action(app.datastore().table(table))
        except CatalystAPIError as err:
            if "DUPLICATE" in str(err.code).upper():
                message = str(err.message)
                hit = [n for n, c in SCHEMA[table].items() if c.unique and n in message]
                raise DuplicateValue(hit[0] if len(hit) == 1 else None) from err
            raise

    def insert(self, table, values):
        clean = {k: v for k, v in _check(table, values, True).items() if v is not None}
        return self._row(table, self._write(table, lambda t: t.insert_row(clean)))

    def update(self, table, row_id, values):
        clean = _check(table, values, False)
        self._write(table, lambda t: t.update_row({"ROWID": str(row_id), **clean}))
        return self.get(table, row_id)

    def delete(self, table, row_id):
        self._write(table, lambda t: t.delete_row(str(row_id)))


def get_store(gateway: CatalystGateway = Depends(get_gateway)) -> Store:
    return CatalystStore(gateway)
