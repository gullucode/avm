import hashlib, hmac, os, secrets, sqlite3, time, tempfile
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
import db, engine, gst
db.init()
_init_conn = db.connect(); _init_conn.executescript(gst.SCHEMA); _init_conn.close()
app = FastAPI(title="AVM FIRE SOLUTION ERP")

def hashpw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt+"$"+hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(salt), 600_000).hex()
def conn(): return db.connect()
def auth(req, *roles):
    c = conn()
    u = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=user_id WHERE token=? AND expires>?",
        (req.headers.get("x-token",""), time.time())).fetchone()
    if not u: raise HTTPException(401, "Please log in")
    if roles and u["role"] not in roles: raise HTTPException(403, "Not permitted for your role")
    return c, dict(u)

@app.exception_handler(engine.Bad)
def bad(_, e): return JSONResponse({"detail":str(e)}, 400)
@app.exception_handler(sqlite3.IntegrityError)
def dup(_, e): return JSONResponse({"detail":"Duplicate or invalid record"}, 409)
if os.environ.get("DATABASE_URL"):
    import psycopg
    @app.exception_handler(psycopg.IntegrityError)
    def pg_dup(_, e): return JSONResponse({"detail":"Duplicate or invalid record"}, 409)

@app.get("/")
def home(): return FileResponse(os.path.join(os.path.dirname(__file__), "static/index.html"))

def add_user(c, b, role):
    if not b.get("name") or len(b.get("password","")) < 8: raise engine.Bad("Name and 8+ character password needed")
    c.execute("INSERT INTO users(name,pw,role) VALUES(?,?,?)", (b["name"], hashpw(b["password"]), role))

@app.post("/api/setup")
def setup(b: dict):
    c = conn()
    with engine.tx(c):
        if c.execute("SELECT 1 FROM users").fetchone(): raise engine.Bad("Already set up")
        add_user(c, b, "admin")
    return {"ok":True}
@app.post("/api/users")
def users(b: dict, req: Request):
    c, u = auth(req, "admin")
    with engine.tx(c):
        add_user(c, b, b.get("role")); engine.log(c, u["name"], "user", b["name"])
    return {"ok":True}
@app.post("/api/login")
def login(b: dict):
    c = conn(); u = c.execute("SELECT * FROM users WHERE name=?", (b.get("name"),)).fetchone()
    if not u or not hmac.compare_digest(u["pw"], hashpw(b.get("password",""), u["pw"].split("$")[0])):
        time.sleep(1); raise HTTPException(401, "Wrong name or password")
    t = secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (t, u["id"], time.time()+8*3600))
    engine.log(c, u["name"], "login", "")
    return {"token":t, "role":u["role"]}
@app.get("/api/data")
def data(req: Request):
    c, u = auth(req)
    q = lambda s: [dict(r) for r in c.execute(s)]
    return {"groups":q("SELECT * FROM groups ORDER BY name"), "ledgers":q("SELECT * FROM ledgers ORDER BY name"),
      "vouchers":q("""SELECT v.id,number,date,type,narration,cancelled,SUM(MAX(amount,0)) total FROM vouchers v
        JOIN entries e ON e.voucher_id=v.id GROUP BY v.id ORDER BY date DESC,v.id DESC LIMIT 200""")}
@app.post("/api/ledgers")
def ledger(b: dict, req: Request):
    c, u = auth(req, "admin", "accountant")
    name = str(b.get("name","")).strip()
    if not name: raise engine.Bad("Name required")
    with engine.tx(c):
        c.execute("INSERT INTO ledgers(name,group_id,opening) VALUES(?,?,?)", (name, b.get("group_id"), engine.paise(b.get("opening") or 0)))
        engine.log(c, u["name"], "ledger", f"{name} opening {b.get('opening') or 0}")
    return {"ok":True}
@app.post("/api/vouchers")
def voucher(b: dict, req: Request):
    c, u = auth(req)
    if not b.get("uid"): raise engine.Bad("uid required")
    return engine.post(c, u, b["uid"], b.get("type"), b.get("date",""), b.get("lines",[]), b.get("narration",""), None, b.get("replaces"))
@app.post("/api/vouchers/{vid}/cancel")
def cancel(vid: int, b: dict, req: Request):
    c, u = auth(req, "admin", "accountant"); engine.cancel(c, u, vid, b.get("reason","")); return {"ok":True}
@app.get("/api/reports")
def reports(upto: str, req: Request):
    c, _ = auth(req, "admin", "accountant"); return engine.reports(c, upto)
@app.get("/api/backup")
def backup(req: Request):
    c, u = auth(req, "admin")
    engine.log(c, u["name"], "backup", "")
    if os.environ.get("DATABASE_URL"):
        return Response(json.dumps(exchange.full(c), ensure_ascii=False), media_type="application/json", headers={"Content-Disposition": f"attachment; filename=avm-backup-{time.strftime('%Y%m%d-%H%M')}.json"})
    path = tempfile.mktemp(suffix=".db")
    out = sqlite3.connect(path); c.backup(out); out.execute("DELETE FROM sessions"); out.commit(); out.close()
    return FileResponse(path, filename=f"avm-backup-{time.strftime('%Y%m%d-%H%M')}.db", background=BackgroundTask(os.remove, path))

@app.get("/gst.js")
def js(): return FileResponse(os.path.join(os.path.dirname(__file__), "static/gst.js"))
@app.get("/api/masters")
def masters(req: Request):
    c, _ = auth(req); q = lambda s: [dict(r) for r in c.execute(s)]
    return {"company": q("SELECT * FROM company"), "parties": q("SELECT p.*,name FROM parties p JOIN ledgers l ON l.id=ledger_id ORDER BY name"),
            "items": q("SELECT * FROM items ORDER BY name")}
@app.post("/api/company")
def company(b: dict, req: Request):
    c, u = auth(req, "admin"); g = gst.gstin(b.get("gstin"))
    c.execute("INSERT INTO company(id,gstin,address) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET gstin=EXCLUDED.gstin,address=EXCLUDED.address", (g, b.get("address", ""))); engine.log(c, u["name"], "company", g)
    return {"ok": True}
@app.post("/api/parties")
def party(b: dict, req: Request):
    c, u = auth(req, "admin", "accountant")
    name, g = str(b.get("name", "")).strip(), gst.gstin(b.get("gstin"))
    state = g[:2] or str(b.get("state", ""))
    if not name or len(state) != 2 or not state.isdigit(): raise engine.Bad("Name and GSTIN or 2-digit state code needed")
    group = "Sundry Debtors" if b.get("type") == "Customer" else "Sundry Creditors"
    with engine.tx(c):
        lid = gst.ledger(c, name, group)
        found = c.execute("SELECT g.name FROM ledgers l JOIN groups g ON g.id=group_id WHERE l.id=?", (lid,)).fetchone()[0]
        if found not in ("Sundry Debtors", "Sundry Creditors"): raise engine.Bad("That name is already a non-party ledger")
        vals = [g, state] + [str(b.get(k, "")) for k in ("address", "bank", "account", "ifsc")]
        c.execute("INSERT INTO parties VALUES(?,?,?,?,?,?,?) ON CONFLICT(ledger_id) DO UPDATE SET gstin=EXCLUDED.gstin,state=EXCLUDED.state,address=EXCLUDED.address,bank=EXCLUDED.bank,account=EXCLUDED.account,ifsc=EXCLUDED.ifsc", (lid, *vals)); engine.log(c, u["name"], "party", f"{name} {vals}")
    return {"ok": True}
@app.post("/api/items")
def item(b: dict, req: Request):
    c, u = auth(req, "admin", "accountant")
    if not b.get("name"): raise engine.Bad("Item name needed")
    c.execute("INSERT INTO items(name,hsn,unit,gst,rate) VALUES(?,?,?,?,?) ON CONFLICT (lower(name)) DO UPDATE SET hsn=EXCLUDED.hsn,unit=EXCLUDED.unit,gst=EXCLUDED.gst,rate=EXCLUDED.rate", [str(b.get(k, "")) for k in ("name", "hsn", "unit", "gst", "rate")])
    engine.log(c, u["name"], "item", b["name"]); return {"ok": True}
@app.post("/api/invoices")
def inv(b: dict, req: Request):
    c, u = auth(req); return gst.invoice(c, u, b)
@app.get("/api/registers")
def regs(kind: str, since: str, upto: str, req: Request):
    c, _ = auth(req, "admin", "accountant"); return gst.registers(c, kind, since, upto)

import json, exchange
from fastapi import Response
@app.get("/api/export/{fmt}")
def export(fmt: str, req: Request):
    c, u = auth(req, "admin")
    if fmt == "tally": body = exchange.tally(c)
    elif fmt == "busy": body = exchange.busy(c)
    elif fmt == "avm": body = json.dumps(exchange.full(c)).encode()
    else: raise HTTPException(404)
    engine.log(c, u["name"], "export", fmt)
    return Response(body, media_type="application/octet-stream")
@app.post("/api/import")
def imp(b: dict, req: Request):
    c, u = auth(req, "admin"); exchange.restore(c, u, b); return {"ok": True}

@app.get("/v4.js")
def v4(): return FileResponse(os.path.join(os.path.dirname(__file__), "static/v4.js"))
STAFF = ("admin", "accountant")
def q(c, sql, *a): return [dict(r) for r in c.execute(sql, a)]
@app.get("/api/voucher/{vid}")
def one(vid: int, req: Request):
    c, _ = auth(req, *STAFF)
    return {"v": q(c, "SELECT * FROM vouchers WHERE id=?", vid)[0], "entries": q(c, "SELECT * FROM entries WHERE voucher_id=?", vid),
        "invoice": q(c, "SELECT * FROM invoices WHERE voucher_id=?", vid), "lines": q(c, "SELECT * FROM lines WHERE voucher_id=?", vid)}
@app.get("/api/book")
def book(since: str, upto: str, req: Request):
    c, _ = auth(req, *STAFF)
    return q(c, """SELECT v.id,v.date,v.type,v.number,v.narration,e.ledger_id,l.name,e.amount FROM vouchers v JOIN entries e ON e.voucher_id=v.id
      JOIN ledgers l ON l.id=e.ledger_id WHERE v.cancelled=0 AND v.date BETWEEN ? AND ? ORDER BY v.date,v.id,e.amount DESC""", since, upto)
@app.get("/api/gstr3b")
def gstr3b(month: str, req: Request):
    c, _ = auth(req, *STAFF)
    r = q(c, """SELECT kind,SUM(taxable) taxable,SUM(cgst) cgst,SUM(sgst) sgst,SUM(igst) igst FROM invoices i JOIN vouchers v ON v.id=voucher_id
      WHERE v.cancelled=0 AND substr(v.date,1,7)=? GROUP BY kind""", month)
    return gst.setoff({x["kind"]: x for x in r})
@app.post("/api/restore")
def restore(d: dict, req: Request):
    c, u = auth(req, "admin")
    if os.environ.get("DATABASE_URL"):
        try: exchange.restore(c, u, d)
        except (KeyError, TypeError, AttributeError): raise engine.Bad("Backup file is damaged")
        return {"ok": True}
    tmp = tempfile.mktemp(suffix=".db"); n = sqlite3.connect(tmp, isolation_level=None); n.row_factory = sqlite3.Row
    try:
        n.executescript(db.SCHEMA + gst.SCHEMA)
        for t in ("users", "sessions"):
            for r in c.execute(f"SELECT * FROM {t}"): n.execute(f"INSERT INTO {t} VALUES({','.join('?'*len(r))})", tuple(r))
        try: exchange.restore(n, u, d)
        except (KeyError, TypeError, AttributeError): raise engine.Bad("Backup file is damaged")
        if n.execute("SELECT COALESCE(SUM(amount),0) FROM entries").fetchone()[0] or n.execute("PRAGMA foreign_key_check").fetchone():
            raise engine.Bad("Backup file is inconsistent; nothing changed")
        folder = os.path.join(os.path.dirname(os.path.abspath(db.DB)), "backups"); os.makedirs(folder, exist_ok=True)
        safe = sqlite3.connect(os.path.join(folder, f"before-restore-{time.time_ns()}.db")); c.backup(safe); safe.close()
        n.backup(c)
    finally:
        n.close(); os.remove(tmp)
    return {"ok": True}

import re, glob, importlib.util
@app.middleware("http")
async def pick_company(req: Request, call_next):
    n = req.headers.get("x-company", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{0,30}", n): return JSONResponse({"detail": "Company code: letters, digits, - or _ only"}, 400)
    company_token = db.COMPANY.set(n)
    if n and not db.company_exists(n):
        if req.url.path != "/api/setup":
            db.COMPANY.reset(company_token)
            return JSONResponse({"detail": "No company with this code"}, 400)
        db.init(); x = db.connect(); x.executescript(gst.SCHEMA); x.close()
    db.begin_request()
    try:
        return await call_next(req)
    finally:
        db.end_request()
        db.COMPANY.reset(company_token)
@app.get("/v5.js")
def v5(): return FileResponse(os.path.join(os.path.dirname(__file__), "static/v5.js"))
for f in ([] if os.environ.get("DATABASE_URL") else glob.glob(os.path.join(os.path.dirname(db.DB), "company-*.db"))):
    db.COMPANY.set(os.path.basename(f)[8:-3]); db.init(); db.connect().executescript(gst.SCHEMA)
db.COMPANY.set("")

@app.get("/api/extra")
def extra(req: Request):
    c, _ = auth(req)
    return {"details": {f"{r['kind']}:{r['ref']}": json.loads(r["data"]) for r in q(c, "SELECT * FROM details")},
      "groups": q(c, "SELECT g.id,g.name,g.nature,s.parent FROM groups g LEFT JOIN subgroups s ON s.group_id=g.id ORDER BY g.name"),
      "lines": q(c, "SELECT voucher_id,item,qty,unit,rate,taxable FROM lines")}

@app.post("/api/master/{kind}")
def master(kind: str, b: dict, req: Request):
    c, u = auth(req, "admin") if kind == "company" else auth(req, *STAFF)
    t = lambda k: str(b.get(k) or "").strip()
    i = int(b.get("id") or 0)
    name = t("name")
    if not name: raise engine.Bad("Name needed")
    def put(table, cols, vals):
        if i:
            if not c.execute(f"UPDATE {table} SET {','.join(x+'=?' for x in cols)} WHERE id=?", (*vals, i)).rowcount: raise engine.Bad("Record not found")
            return i
        return c.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?'*len(cols))})", vals).lastrowid
    with engine.tx(c):
        if kind == "company":
            ref = 1; c.execute("INSERT INTO company(id,gstin,address) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET gstin=EXCLUDED.gstin,address=EXCLUDED.address", (gst.gstin(t("gstin")), t("address")))
        elif kind == "group":
            p = c.execute("SELECT * FROM groups WHERE name=? AND id NOT IN(SELECT group_id FROM subgroups)", (t("parent"),)).fetchone()
            if not p: raise engine.Bad("Choose a main group")
            if i and not c.execute("SELECT 1 FROM subgroups WHERE group_id=?", (i,)).fetchone(): raise engine.Bad("Main groups cannot be altered")
            ref = put("groups", ["name", "nature"], (name, p["nature"]))
            c.execute("INSERT INTO subgroups VALUES(?,?) ON CONFLICT(group_id) DO UPDATE SET parent=EXCLUDED.parent", (ref, p["name"]))
        elif kind == "item":
            ref = put("items", ["name", "hsn", "unit", "gst"], (name, t("hsn"), t("unit"), t("gst")))
        elif kind == "ledger":
            g = c.execute("SELECT COALESCE(s.parent,g.name) p FROM groups g LEFT JOIN subgroups s ON s.group_id=g.id WHERE g.id=?", (b.get("group_id"),)).fetchone()
            if not g: raise engine.Bad("Choose a group")
            ref = put("ledgers", ["name", "group_id", "opening"], (name, b["group_id"], engine.paise(b.get("opening") or 0)))
            if g["p"] in ("Sundry Debtors", "Sundry Creditors"):
                no = gst.gstin(t("gstin")); state = no[:2] or t("state")
                if not re.fullmatch(r"\d{2}", state): raise engine.Bad("Party needs a GSTIN or 2-digit state code")
                c.execute("INSERT INTO parties(ledger_id,gstin,state,address,bank,account,ifsc) VALUES(?,?,?,?,?,?,?) ON CONFLICT(ledger_id) DO UPDATE SET gstin=EXCLUDED.gstin,state=EXCLUDED.state,address=EXCLUDED.address,bank=EXCLUDED.bank,account=EXCLUDED.account,ifsc=EXCLUDED.ifsc",
                    (ref, no, state, t("address"), t("bank"), t("account"), t("ifsc")))
        else: raise HTTPException(404)
        data = json.dumps(b)
        c.execute("INSERT INTO details VALUES(?,?,?) ON CONFLICT(kind,ref) DO UPDATE SET data=EXCLUDED.data", (kind, ref, data))
        engine.log(c, u["name"], "alter" if i else "save", f"{kind} {ref} {data}")
    return {"ok": True}

for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins/*.py")):
    spec = importlib.util.spec_from_file_location("plugin_" + os.path.basename(f)[:-3], f)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); app.include_router(mod.router)
