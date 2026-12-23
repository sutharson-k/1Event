"""In-memory Store for tests. Enforces the schema, unique columns and filter rules."""
import operator
import threading

from app.repositories.store import SCHEMA, DuplicateValue, Row, _check, build_order, build_where, coerce, column_type

_OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


class MemoryStore:
    def __init__(self):
        self._rows: dict[str, dict[str, Row]] = {t: {} for t in SCHEMA}
        self._next = 1000
        self._lock = threading.RLock()

    def _match(self, table, row, where):
        for name, op, value in where:
            kind, actual = column_type(table, name), row[name]
            if name == "id":
                actual = int(actual)
            if actual is None:
                return False
            if op == "in":
                if actual not in [coerce(kind, v) for v in value]:
                    return False
            elif not _OPS[op](actual, coerce(kind, value)):
                return False
        return True

    def find(self, table, where=(), order=None, limit=None, offset=0):
        build_where(table, where), build_order(table, order)  # same validation as the real store
        with self._lock:
            rows = [dict(r) for r in self._rows[table].values() if self._match(table, r, where)]
        name = (order or "id").lstrip("-")
        rows.sort(key=lambda r: (r[name] is not None, int(r[name]) if name == "id" else r[name]), reverse=(order or "").startswith("-"))
        return rows[offset:] if limit is None else rows[offset:offset + limit]

    def one(self, table, where):
        return next(iter(self.find(table, where, limit=1)), None)

    def get(self, table, row_id):
        return self.one(table, [("id", "=", row_id)])

    def count(self, table, where=()):
        return len(self.find(table, where))

    def _unique(self, table, values, skip=None):
        for name, col in SCHEMA[table].items():
            if col.unique and values.get(name) is not None:
                if any(r[name] == values[name] for i, r in self._rows[table].items() if i != skip):
                    raise DuplicateValue(name)

    def insert(self, table, values):
        clean = _check(table, values, True)
        with self._lock:
            self._unique(table, clean)
            self._next += 1
            row = {"id": str(self._next), **{n: clean.get(n) for n in SCHEMA[table]}}
            self._rows[table][row["id"]] = row
            return dict(row)

    def update(self, table, row_id, values):
        clean = _check(table, values, False)
        with self._lock:
            self._unique(table, clean, str(row_id))
            self._rows[table][str(row_id)].update(clean)
            return dict(self._rows[table][str(row_id)])

    def delete(self, table, row_id):
        with self._lock:
            self._rows[table].pop(str(row_id), None)
