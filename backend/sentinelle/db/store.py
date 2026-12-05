"""Storage layer: ClickHouse Cloud (clickhouse-connect) or embedded chDB, same SQL dialect."""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from sentinelle.config import get_settings

log = logging.getLogger("sentinelle.db")

ALLOWED_TABLES = {"requests_5m", "metrics_5m", "events", "forecasts", "anomalies"}
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class StoreError(Exception):
    pass


class Store(Protocol):
    kind: str
    readonly: bool

    def query(self, sql: str, params: dict | None = None) -> list[dict]: ...
    def command(self, sql: str) -> None: ...
    def insert(self, table: str, rows: list[dict]) -> None: ...


def lit(v: Any) -> str:
    """Render a Python value as a safe SQL literal."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and v != v:
            return "nan"
        return repr(v)
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(v, date):
        return "'" + v.isoformat() + "'"
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(lit(x) for x in v) + "]"
    if hasattr(v, "item"):  # numpy scalar
        return lit(v.item())
    s = str(v).replace("\\", "\\\\").replace("'", "\\'")
    return "'" + s + "'"


def format_sql(sql: str, params: dict | None) -> str:
    """Replace %(name)s placeholders by escaped literals."""
    if not params:
        return sql
    return re.sub(r"%\((\w+)\)s", lambda m: lit(params[m.group(1)]), sql)


def _split_statements(text: str) -> list[str]:
    return [s.strip() for s in text.split(";") if s.strip()]


def _jsonable_row(r: dict) -> dict:
    out = {}
    for k, v in r.items():
        if hasattr(v, "item"):
            v = v.item()
        out[k] = v
    return out


def _parse_dt(v: Any) -> Any:
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", v):
        return datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
    return v


# ---------------------------------------------------------------- guard (chDB RO)
_FORBIDDEN = re.compile(
    r"\b(insert|alter|drop|create|truncate|attach|detach|rename|optimize|grant|revoke|system|kill|"
    r"set|use|into\s+outfile|file|url|s3|remote|remoteSecure|mysql|postgresql|numbers|input|executable|"
    r"dictGet|clusterAllReplicas|cluster)\b",
    re.I,
)
_TABLE_REF = re.compile(r"\b(?:from|join)\s+([`\"\w.]+)", re.I)
_CLAUSE_END = re.compile(r"\b(where|prewhere|group|order|limit|having|union|join|left|right|inner|full|cross|array|"
                         r"on|using|settings|format|final|sample)\b", re.I)


def _from_list_refs(bare: str) -> list[str]:
    """Tables after a comma in a FROM list (FROM a, b): _TABLE_REF only sees the first one."""
    refs: list[str] = []
    for m in re.finditer(r"\bfrom\b", bare, re.I):
        i, depth, cur, items = m.end(), 0, "", []
        while i < len(bare):
            ch = bare[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            if depth == 0:
                if ch == ",":
                    items.append(cur)
                    cur = ""
                    i += 1
                    continue
                if _CLAUSE_END.match(bare, i) and (i == 0 or not (bare[i - 1].isalnum() or bare[i - 1] == "_")):
                    break
            cur += ch
            i += 1
        items.append(cur)
        for it in items[1:]:  # the first item is already in _TABLE_REF
            it = it.strip()
            if it and not it.startswith("("):
                refs.append(it.split()[0])
    return refs


def guard_sql(sql: str, max_limit: int = 200) -> str:
    """Raise StoreError unless sql is a safe SELECT on allowed tables; returns sql with LIMIT."""
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise StoreError("Une seule requête SELECT est autorisée.")
    if re.search(r"--|/\*", s):
        raise StoreError("Commentaires SQL interdits.")
    head = s.lstrip("( \n\t").split(None, 1)[0].lower() if s else ""
    if head not in ("select", "with"):
        raise StoreError("Seules les requêtes SELECT/WITH sont autorisées.")
    # strip string literals before keyword checks
    bare = re.sub(r"'(?:[^'\\]|\\.)*'", "''", s)
    m = _FORBIDDEN.search(bare)
    if m:
        raise StoreError(f"Mot-clé interdit : {m.group(1)}")
    ctes = {c.lower() for c in re.findall(r"\b(\w+)\s+as\s*\(", bare, re.I)}
    refs = _TABLE_REF.findall(bare) + _from_list_refs(bare)
    if not refs:
        raise StoreError("Aucune table lue.")
    for ref in refs:
        t = ref.replace("`", "").replace('"', "")
        parts = t.split(".")
        if len(parts) == 2:
            if parts[0].lower() != "sentinelle":
                raise StoreError(f"Base interdite : {parts[0]}")
            name = parts[1]
        else:
            name = parts[0]
            if name.lower() in ctes:
                continue
        if name.lower() not in ALLOWED_TABLES:
            raise StoreError(f"Table interdite : {name}")
    if not re.search(r"\blimit\s+\d+\s*(offset\s+\d+)?\s*$", bare, re.I):
        s += f" LIMIT {max_limit}"
    return s


# ---------------------------------------------------------------- chDB
_chdb_lock = threading.RLock()
_chdb_session = None
_chdb_path = None


def _get_chdb_session():
    global _chdb_session, _chdb_path
    path = Path(get_settings().chdb_path)
    if _chdb_session is None or _chdb_path != path:
        import chdb.session as cs
        path.mkdir(parents=True, exist_ok=True)
        _chdb_session = cs.Session(str(path))
        _chdb_path = path
    return _chdb_session


class ChdbStore:
    kind = "chdb"

    def __init__(self, readonly: bool = False):
        self.readonly = readonly

    def _run(self, sql: str, fmt: str = "JSONEachRow") -> bytes:
        with _chdb_lock:
            sess = _get_chdb_session()
            try:
                res = sess.query(sql, fmt)
            except Exception as e:  # ChdbError
                raise StoreError(str(e)) from e
            return res.bytes() or b""

    def query(self, sql: str, params: dict | None = None) -> list[dict]:
        sql = format_sql(sql, params)
        if self.readonly:
            sql = guard_sql(sql)
            sql += " SETTINGS max_execution_time=5, max_result_rows=1000, result_overflow_mode='break'"
        raw = self._run(sql)
        rows = []
        for line in raw.decode("utf-8").splitlines():
            if line.strip():
                rows.append({k: _parse_dt(v) for k, v in json.loads(line).items()})
        return rows

    def command(self, sql: str) -> None:
        if self.readonly:
            raise StoreError("Store en lecture seule.")
        self._run(sql, "TabSeparated")

    def insert(self, table: str, rows: list[dict]) -> None:
        if self.readonly:
            raise StoreError("Store en lecture seule.")
        if not rows:
            return
        if "." not in table:
            table = "sentinelle." + table
        cols = list(rows[0].keys())
        for i in range(0, len(rows), 20000):
            chunk = rows[i:i + 20000]
            values = ",".join("(" + ",".join(lit(r[c]) for c in cols) + ")" for r in chunk)
            self._run(f"INSERT INTO {table} ({','.join(cols)}) VALUES {values}", "TabSeparated")


class GuardedStore:
    """Read-only view over a read-write store: SELECT/WITH on allowed tables only, no writes.
    Used when the agent connection cannot be opened, so agents never get the admin store."""
    kind = "guarded"
    readonly = True

    def __init__(self, inner: Any):
        self.inner = inner

    def query(self, sql: str, params: dict | None = None) -> list[dict]:
        return self.inner.query(guard_sql(format_sql(sql, params)))

    def command(self, sql: str) -> None:
        raise StoreError("Store en lecture seule.")

    def insert(self, table: str, rows: list[dict]) -> None:
        raise StoreError("Store en lecture seule.")


# ---------------------------------------------------------------- ClickHouse Cloud
class ClickHouseStore:
    kind = "clickhouse"

    def __init__(self, readonly: bool = False):
        import clickhouse_connect
        s = get_settings()
        self.readonly = readonly
        user, pwd = s.clickhouse_user, s.clickhouse_password
        settings: dict = {}
        if readonly:
            if s.clickhouse_agent_user:
                user, pwd = s.clickhouse_agent_user, s.clickhouse_agent_password
            settings = {"readonly": 1, "max_execution_time": 5, "max_result_rows": 1000,
                        "result_overflow_mode": "break"}
        self._lock = threading.Lock()
        self._client = clickhouse_connect.get_client(
            host=s.clickhouse_host, port=s.clickhouse_port, username=user, password=pwd,
            secure=True, database="default", settings=settings)
        self.use_database(s.clickhouse_database)

    def use_database(self, name: str) -> None:
        """Make unqualified table names (as agents write them) resolve to our database. On a fresh
        instance the database does not exist yet: we stay on "default" until init_schema creates it."""
        try:
            with self._lock:
                if str(self._client.command(f"EXISTS DATABASE {name}")).strip() == "1":
                    self._client.database = name
        except Exception as e:  # noqa: BLE001
            log.warning("ClickHouse: cannot select database %s (%s)", name, e)

    def query(self, sql: str, params: dict | None = None) -> list[dict]:
        sql = format_sql(sql, params)
        if self.readonly:
            # Second barrier after the server-side readonly setting and the agent user: agents write free SQL.
            sql = guard_sql(sql)
        with self._lock:
            res = self._client.query(sql)
        return [_jsonable_row(dict(zip(res.column_names, r))) for r in res.result_rows]

    def command(self, sql: str) -> None:
        with self._lock:
            self._client.command(sql)

    def insert(self, table: str, rows: list[dict]) -> None:
        if not rows:
            return
        if "." not in table:
            table = "sentinelle." + table
        cols = list(rows[0].keys())
        def _val(v: Any) -> Any:
            if isinstance(v, datetime) and v.tzinfo is None:
                return v.replace(tzinfo=timezone.utc)
            return v
        with self._lock:
            self._client.insert(table, [[_val(r[c]) for c in cols] for r in rows], column_names=cols)


# ---------------------------------------------------------------- factory
_stores: dict[tuple[str, bool], Store] = {}
_factory_lock = threading.Lock()


def get_store(readonly: bool = False) -> Store:
    s = get_settings()
    key = (s.db_mode + str(s.chdb_path), readonly)
    with _factory_lock:
        if key not in _stores:
            _stores[key] = ClickHouseStore(readonly) if s.db_mode == "clickhouse" else ChdbStore(readonly)
        return _stores[key]


def init_schema(store: Store) -> None:
    if store.readonly:
        raise StoreError("init_schema needs a read-write store")
    for stmt in _split_statements(SCHEMA_PATH.read_text(encoding="utf-8")):
        store.command(stmt)
    if isinstance(store, ClickHouseStore):
        store.use_database(get_settings().clickhouse_database)
