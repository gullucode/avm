# AVM FIRE SOLUTION ERP

FastAPI accounting/GST ERP with SQLite for local use and PostgreSQL support for cloud deployment.

## 1. Run locally (SQLite)

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000`. If no `DATABASE_URL` is configured, the app continues to use the local `avm.db` file.

## 2. Move existing SQLite data to PostgreSQL

1. Create a PostgreSQL database (Neon or Supabase PostgreSQL works).
2. Keep your existing `avm.db` and any `company-<code>.db` files in this project folder. Make a separate backup before migration.
3. In PowerShell, set the PostgreSQL connection string:

```powershell
$env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
```

4. Run the one-time migration:

```powershell
pip install -r requirements.txt
python migrate_sqlite_to_postgres.py
```

`avm.db` is copied into the PostgreSQL `public` schema. Each `company-<code>.db` is copied into its own `company_<code>` schema. Existing target schemas containing users are not overwritten. Login sessions are intentionally not copied, so users must log in again. Keep the original SQLite files until you have checked ledgers, vouchers, invoices, GST registers, and reports in PostgreSQL.

## 3. Configure Vercel

1. Push the project to a Git repository. Do not commit `.env`, database files, backups, or `.venv`.
2. Import the repository into Vercel.
3. Add the environment variable `DATABASE_URL` in Vercel Project Settings. Use your PostgreSQL provider's pooled/serverless connection string if available.
4. Deploy. The FastAPI entry point is `api/index.py`; `vercel.json` routes requests to it.
5. Open the deployed URL and test login, creating a test voucher, invoice, GST register, backup, and restore before using real books.

## Notes

- PostgreSQL is selected automatically whenever `DATABASE_URL` is set; otherwise local SQLite remains active.
- Multi-company data is isolated by PostgreSQL schema, selected using the existing `x-company` request header.
- PostgreSQL backup downloads use AVM JSON export format. SQLite local backups remain `.db` files.
- A successful code build does not replace live database verification. Test with a staging PostgreSQL database before production use.
- This is an evolving ERP foundation. Review accounting/GST outputs with a qualified accountant before relying on them for statutory filing.
