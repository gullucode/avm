"""Copy existing AVM SQLite company databases into PostgreSQL.

Usage (PowerShell):
  $env:DATABASE_URL="postgresql://..."
  python migrate_sqlite_to_postgres.py

Default avm.db is copied to PostgreSQL public schema. Each company-<code>.db
is copied to schema company_<code>. Existing target schemas with data are not
modified; this script stops instead of overwriting them.
"""
import os
import re
import sqlite3
from pathlib import Path

import db
import gst

ROOT = Path(__file__).resolve().parent
TABLE_ORDER = ["users", "groups", "subgroups", "ledgers", "vouchers", "entries",
               "audit", "company", "parties", "items", "invoices", "lines", "details"]
AUTO_IDS = ["users", "groups", "ledgers", "vouchers", "entries", "audit", "items", "lines", "company"]


def copy_database(source: Path, company_code: str = ""):
    if not source.exists():
        return
    if company_code and not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", company_code):
        raise ValueError(f"Invalid company code in filename: {company_code}")
    db.COMPANY.set(company_code)
    target = db.connect()
    try:
        target.executescript(db._pg_schema(db.SCHEMA + gst.SCHEMA))
        # Refuse to merge into an already populated tenant.
        if target.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            raise RuntimeError(f"Target database already contains users for {company_code or 'default company'}; migration stopped.")
        src = sqlite3.connect(str(source))
        src.row_factory = sqlite3.Row
        existing = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        try:
            for table in TABLE_ORDER:
                if table not in existing:
                    continue
                cols = [r[1] for r in src.execute(f"PRAGMA table_info({table})")]
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
                if not rows:
                    continue
                placeholders = ",".join("?" for _ in cols)
                col_sql = ",".join('"' + x.replace('"', '""') + '"' for x in cols)
                sql = f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})'
                # Sessions are short-lived login tokens and should not be migrated.
                if table == "users":
                    target.executemany(sql, [tuple(r) for r in rows])
                elif table == "sessions":
                    continue
                else:
                    target.executemany(sql, [tuple(r) for r in rows])
            # Reset generated-ID sequences after explicit IDs have been copied.
            for table in AUTO_IDS:
                if table in existing:
                    target.raw.execute(
                        "SELECT setval(pg_get_serial_sequence(%s, 'id'), COALESCE(MAX(id),1), MAX(id) IS NOT NULL) FROM " + table,
                        (table,))
            target.commit()
        finally:
            src.close()
        # Add any standard groups/Cash ledger missing from the source.
        target.close()
        db.init()
        print(f"Migrated: {source.name} -> PostgreSQL schema {('company_' + company_code.lower().replace('-', '_')) if company_code else 'public'}")
    finally:
        try: target.close()
        except Exception: pass


def main():
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL to your PostgreSQL connection string first.")
    files = []
    default = ROOT / "avm.db"
    if default.exists(): files.append((default, ""))
    for f in ROOT.glob("company-*.db"):
        code = f.name[len("company-"):-len(".db")]
        files.append((f, code))
    if not files:
        raise SystemExit("No avm.db or company-*.db files found in this project folder.")
    for file, code in files:
        copy_database(file, code)
    print("Migration completed. Verify company data and reports before switching production traffic.")

if __name__ == "__main__":
    main()
