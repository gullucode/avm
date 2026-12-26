import sqlite3, os, contextvars
COMPANY = contextvars.ContextVar("company", default="")
_REQUEST_CONNECTIONS = contextvars.ContextVar("avm_request_connections", default=None)
def begin_request(): _REQUEST_CONNECTIONS.set([])
def end_request():
    conns = _REQUEST_CONNECTIONS.get() or []
    for c in reversed(conns):
        try: c.close()
        except Exception: pass
    _REQUEST_CONNECTIONS.set(None)
def _track(c):
    bucket = _REQUEST_CONNECTIONS.get()
    if bucket is not None: bucket.append(c)
    return c
def path(): n = COMPANY.get(); return os.path.join(os.path.dirname(os.path.abspath(DB)), f"company-{n}.db") if n else DB
DB = os.environ.get("AVM_DB", os.path.join(os.path.dirname(__file__), "avm.db"))
SCHEMA = """
CREATE TABLE IF NOT EXISTS subgroups(group_id INTEGER PRIMARY KEY, parent TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS details(kind TEXT, ref INTEGER, data TEXT, PRIMARY KEY(kind,ref));
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, pw TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN('admin','accountant','operator')));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL,
 nature TEXT NOT NULL CHECK(nature IN('asset','liability','income','expense')));
CREATE TABLE IF NOT EXISTS ledgers(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE,
 group_id INTEGER NOT NULL REFERENCES groups, opening INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS vouchers(id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, type TEXT NOT NULL,
 fy INTEGER NOT NULL, seq INTEGER NOT NULL, number TEXT NOT NULL, date TEXT NOT NULL, narration TEXT,
 cancelled INTEGER NOT NULL DEFAULT 0, user_id INTEGER NOT NULL REFERENCES users, UNIQUE(type,fy,seq));
CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY, voucher_id INTEGER NOT NULL REFERENCES vouchers,
 ledger_id INTEGER NOT NULL REFERENCES ledgers, amount INTEGER NOT NULL CHECK(amount<>0)); -- paise; Dr +, Cr -
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT DEFAULT CURRENT_TIMESTAMP,
 user TEXT, action TEXT, detail TEXT);
CREATE TRIGGER IF NOT EXISTS v_nodel BEFORE DELETE ON vouchers BEGIN SELECT RAISE(ABORT,'cancel, never delete'); END;
CREATE TRIGGER IF NOT EXISTS e_nodel BEFORE DELETE ON entries BEGIN SELECT RAISE(ABORT,'entries are permanent'); END;
CREATE TRIGGER IF NOT EXISTS e_noupd BEFORE UPDATE ON entries BEGIN SELECT RAISE(ABORT,'entries are permanent'); END;
CREATE TRIGGER IF NOT EXISTS a_nodel BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is permanent'); END;
CREATE TRIGGER IF NOT EXISTS a_noupd BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is permanent'); END;
"""
GROUPS = {"asset":["Cash-in-Hand","Bank Accounts","Sundry Debtors","Fixed Assets","Loans and Advances","Duties and Taxes (ITC)"],
 "liability":["Capital Account","Loans","Sundry Creditors","Duties and Taxes (Output)"],
 "income":["Sales Accounts","Other Income"],
 "expense":["Purchase Accounts","Direct Expenses","Indirect Expenses"]}
def _pg_schema(sql):
    import re
    sql = sql.replace("COLLATE NOCASE", "")
    sql = re.sub(r"\bINTEGER\b", "BIGINT", sql, flags=re.I)
    sql = re.sub(r"\bid\s+BIGINT\s+PRIMARY\s+KEY\b", "id BIGSERIAL PRIMARY KEY", sql, flags=re.I)
    # SQLite-only triggers are recreated as PostgreSQL triggers below.
    sql = re.sub(r"CREATE TRIGGER IF NOT EXISTS .*?END;", "", sql, flags=re.I | re.S)
    return sql

class _Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int): return list(self.values())[key]
        return super().__getitem__(key)

class _Cursor:
    def __init__(self, cur, lastrowid=None, buffered=None):
        self._cur, self.lastrowid, self._buffered = cur, lastrowid, buffered
        self.rowcount = cur.rowcount
    def fetchone(self):
        if self._buffered is not None:
            x, self._buffered = self._buffered, None
            return x
        r = self._cur.fetchone()
        return _Row(r) if r is not None else None
    def fetchall(self):
        out=[]
        if self._buffered is not None:
            out.append(self._buffered); self._buffered=None
        out.extend(_Row(r) for r in self._cur.fetchall())
        return out
    def __iter__(self): return iter(self.fetchall())

class _PGConnection:
    def __init__(self, raw): self.raw=raw
    def _sql(self, sql):
        import re
        q=sql.strip()
        if q.upper().startswith("BEGIN IMMEDIATE"): return "BEGIN"
        if q.upper().startswith("PRAGMA"):
            if "TABLE_INFO" in q.upper():
                table=q.split("(")[-1].split(")")[0].strip(" '\\\"")
                return f"SELECT ordinal_position-1 AS cid,column_name AS name,data_type AS type,CASE WHEN is_nullable='NO' THEN 1 ELSE 0 END AS notnull,NULL AS dflt_value,CASE WHEN column_name='id' THEN 1 ELSE 0 END AS pk FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='{table}' ORDER BY ordinal_position"
            if "FOREIGN_KEY_CHECK" in q.upper(): return "SELECT NULL WHERE FALSE"
            return "SELECT 1"
        ignore = bool(re.search(r"INSERT\s+OR\s+IGNORE", sql, re.I))
        q=re.sub(r"INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", q, flags=re.I)
        if ignore:
            if "ON CONFLICT" not in q.upper(): q += " ON CONFLICT DO NOTHING"
        q=q.replace("SUM(MAX(amount,0))", "SUM(GREATEST(amount,0))")
        q=q.replace("name=?", "lower(name)=lower(?)")
        q=q.replace("?", "%s")
        return q
    def execute(self, sql, params=()):
        import re
        rawsql=sql.strip(); pgsql=self._sql(rawsql)
        mt=re.match(r"INSERT\s+(?:OR\s+IGNORE\s+|OR\s+REPLACE\s+)?INTO\s+(\w+)", rawsql, re.I)
        table=mt.group(1).lower() if mt else ""
        wants_id=table in {"users","groups","ledgers","vouchers","entries","audit","items","lines"} and "RETURNING" not in rawsql.upper()
        if wants_id and not re.search(r"ON\s+CONFLICT.*DO\s+NOTHING", pgsql, re.I): pgsql += " RETURNING id"
        cur=self.raw.cursor()
        cur.execute(pgsql, params or ())
        if wants_id and "RETURNING" in pgsql.upper():
            r=cur.fetchone()
            if r is not None:
                val=list(r.values())[0] if isinstance(r,dict) else r[0]
                return _Cursor(cur, lastrowid=val)
        return _Cursor(cur)
    def executemany(self, sql, seq):
        cur=self.raw.cursor(); cur.executemany(self._sql(sql), seq); return _Cursor(cur)
    def executescript(self, script):
        # All application DDL statements are simple CREATE TABLE statements.
        if os.environ.get("DATABASE_URL"):
            script = _pg_schema(script)
        for stmt in script.split(';'):
            if stmt.strip(): self.execute(stmt)
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self): self.raw.close()


def company_exists(code):
    if not os.environ.get("DATABASE_URL"):
        return os.path.exists(os.path.join(os.path.dirname(os.path.abspath(DB)), f"company-{code}.db"))
    import psycopg
    url=os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1)
    schema="company_" + code.lower().replace("-", "_")
    with psycopg.connect(url) as raw:
        return raw.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name=%s", (schema,)).fetchone() is not None

def connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        import psycopg
        from psycopg.rows import dict_row
        raw=psycopg.connect(url.replace("postgres://", "postgresql://", 1), autocommit=True, row_factory=dict_row)
        schema = "public" if not COMPANY.get() else "company_" + COMPANY.get().lower().replace("-", "_")
        if not __import__('re').fullmatch(r"[a-z][a-z0-9_]{0,60}", schema):
            raw.close(); raise ValueError("Invalid company schema")
        with raw.cursor() as cur:
            cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            cur.execute(f'SET search_path TO "{schema}"')
        return _track(_PGConnection(raw))
    c = sqlite3.connect(path(), timeout=10, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return _track(c)

def init():
    c = connect()
    if os.environ.get("DATABASE_URL"):
        c.executescript(_pg_schema(SCHEMA))
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ledgers_name_lower_uq ON ledgers (lower(name))")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS items_name_lower_uq ON items (lower(name))")
        c.raw.execute("CREATE OR REPLACE FUNCTION avm_block_voucher_delete() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'cancel, never delete'; END; $$")
        c.raw.execute("CREATE OR REPLACE FUNCTION avm_block_entry_change() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'entries are permanent'; END; $$")
        c.raw.execute("CREATE OR REPLACE FUNCTION avm_block_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'audit is permanent'; END; $$")
        for table, trigger, func, events in (("vouchers","v_nodel","avm_block_voucher_delete","DELETE"),("entries","e_nodel","avm_block_entry_change","DELETE"),("entries","e_noupd","avm_block_entry_change","UPDATE"),("audit","a_nodel","avm_block_audit_change","DELETE"),("audit","a_noupd","avm_block_audit_change","UPDATE")):
            c.raw.execute(f'DROP TRIGGER IF EXISTS {trigger} ON {table}')
            c.raw.execute(f'CREATE TRIGGER {trigger} BEFORE {events} ON {table} FOR EACH ROW EXECUTE FUNCTION {func}()')
    else:
        c.executescript(SCHEMA)
    for nature, names in GROUPS.items():
        for n in names: c.execute("INSERT OR IGNORE INTO groups(name,nature) VALUES(?,?)", (n, nature))
    c.execute("INSERT OR IGNORE INTO ledgers(name,group_id) SELECT 'Cash',id FROM groups WHERE name='Cash-in-Hand'")
    c.close()
