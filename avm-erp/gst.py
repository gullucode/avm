import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import engine
from engine import Bad
SCHEMA = """
CREATE TABLE IF NOT EXISTS company(id INTEGER PRIMARY KEY CHECK(id=1), gstin TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS parties(ledger_id INTEGER PRIMARY KEY REFERENCES ledgers, gstin TEXT, state TEXT, address TEXT,
 bank TEXT, account TEXT, ifsc TEXT);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE, hsn TEXT, unit TEXT, gst TEXT, rate TEXT);
CREATE TABLE IF NOT EXISTS invoices(voucher_id INTEGER PRIMARY KEY REFERENCES vouchers, kind TEXT, party_id INTEGER, number TEXT,
 gstin TEXT, pos TEXT, taxable INTEGER, cgst INTEGER, sgst INTEGER, igst INTEGER, total INTEGER);
CREATE TABLE IF NOT EXISTS lines(id INTEGER PRIMARY KEY, voucher_id INTEGER REFERENCES vouchers, item TEXT, hsn TEXT, unit TEXT,
 qty TEXT, rate TEXT, discount TEXT, gst TEXT, taxable INTEGER, cgst INTEGER, sgst INTEGER, igst INTEGER);
"""
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
def gstin(g):
    g = (g or "").strip().upper()
    if not g: return ""
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", g): raise Bad("GSTIN format is wrong")
    s = sum(sum(divmod(CHARS.index(ch)*(1+i%2), 36)) for i, ch in enumerate(g[:14]))
    if CHARS[(36-s%36)%36] != g[14]: raise Bad("GSTIN check digit does not match: please re-check")
    return g
def num(v, name):
    try: d = Decimal(str(v or 0))
    except Exception: raise Bad("Invalid " + name)
    if not d.is_finite() or d < 0 or d > 10**9: raise Bad("Invalid " + name)
    return d
def rnd(x): return int(x.quantize(Decimal(1), ROUND_HALF_UP))
def ledger(c, name, group):
    c.execute("INSERT OR IGNORE INTO ledgers(name,group_id) SELECT ?,id FROM groups WHERE name=?", (name, group))
    return c.execute("SELECT id FROM ledgers WHERE name=?", (name,)).fetchone()[0]

def invoice(c, user, b):
    kind = b.get("kind")
    if kind not in ("Sales", "Purchase"): raise Bad("Choose Sales or Purchase")
    old = c.execute("SELECT id,number FROM vouchers WHERE uid=?", (b.get("uid"),)).fetchone()
    if old: return dict(old)
    co = c.execute("SELECT * FROM company").fetchone()
    if not co or not co["gstin"]: raise Bad("First save your GSTIN in Company")
    p = c.execute("SELECT * FROM parties WHERE ledger_id=?", (b.get("party_id"),)).fetchone()
    if not p: raise Bad("Choose a party saved in Parties")
    no = str(b.get("number", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9/-]{1,16}", no): raise Bad("Invoice number: up to 16 letters, digits, / or -")
    pos = str(b.get("pos", ""))
    if not re.fullmatch(r"\d{2}", pos): raise Bad("Place of supply: enter 2-digit state code")
    inter = pos != co["gstin"][:2] if kind == "Sales" else p["state"] != co["gstin"][:2]
    rows = []
    for x in b.get("items", []):
        qty, rate = num(x.get("qty"), "quantity"), num(x.get("rate"), "rate")
        disc, g = num(x.get("discount"), "discount"), num(x.get("gst"), "GST %")
        if not x.get("item") or not qty or not rate or disc >= 100 or g > 100: raise Bad("Check item, quantity, rate, discount and GST %")
        if not re.fullmatch(r"\d{4,8}", str(x.get("hsn", ""))): raise Bad("HSN/SAC must be 4 to 8 digits")
        if kind == "Purchase" and not p["gstin"] and g: raise Bad("Unregistered supplier: use GST 0 (reverse charge not supported yet)")
        t = rnd(qty*rate*(100-disc))  # paise
        half = 0 if inter else rnd(t*g/200)
        rows.append((x["item"], x["hsn"], x.get("unit", "NOS"), str(qty), str(rate), str(disc), str(g), t, half, half, rnd(t*g/100) if inter else 0))
    if not rows: raise Bad("Add at least one item")
    taxable, cg, sg, ig = (sum(r[i] for r in rows) for i in (7, 8, 9, 10))
    total = taxable+cg+sg+ig
    sale = kind == "Sales"
    def extra(vid):
        d = date.fromisoformat(b["date"]); y = d.year if d.month >= 4 else d.year-1
        q = """SELECT 1 FROM invoices i JOIN vouchers v ON v.id=voucher_id WHERE v.cancelled=0 AND v.fy=?
               AND kind=? AND lower(i.number)=lower(?)""" + ("" if sale else " AND party_id=%d" % p["ledger_id"])
        if c.execute(q, (y, kind, no)).fetchone(): raise Bad("This invoice number is already used")
        c.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?,?,?,?,?,?)", (vid, kind, p["ledger_id"], no, p["gstin"], pos, taxable, cg, sg, ig, total))
        c.executemany("INSERT INTO lines(voucher_id,item,hsn,unit,qty,rate,discount,gst,taxable,cgst,sgst,igst) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [(vid, *r) for r in rows])
        c.execute("UPDATE vouchers SET number=? WHERE id=?", (no, vid))
    with engine.tx(c):
        group = "Duties and Taxes (Output)" if sale else "Duties and Taxes (ITC)"
        side = "Output " if sale else "Input "
        main = ledger(c, "GST Sales" if sale else "GST Purchases", "Sales Accounts" if sale else "Purchase Accounts")
        taxes = [(ledger(c, side+n, group), a) for n, a in (("CGST", cg), ("SGST", sg), ("IGST", ig)) if a]
    s = 1 if sale else -1
    money = [(p["ledger_id"], s*total), (main, -s*taxable)] + [(l, -s*a) for l, a in taxes]
    r = engine.post(c, user, b.get("uid"), kind, b.get("date", ""), [(l, Decimal(a)/100) for l, a in money], b.get("narration", ""), extra, b.get("replaces"))
    return {**r, "number": no}

def registers(c, kind, since, upto):
    w = "v.cancelled=0 AND i.kind=? AND v.date BETWEEN ? AND ?"
    q = lambda s: [dict(r) for r in c.execute(s, (kind, since, upto))]
    return {"register": q(f"""SELECT v.date,i.number,l.name party,i.gstin,i.pos,taxable,cgst,sgst,igst,total FROM invoices i
        JOIN vouchers v ON v.id=voucher_id JOIN ledgers l ON l.id=party_id WHERE {w} ORDER BY v.date,v.id"""),
      "hsn": q(f"""SELECT n.hsn,n.unit,n.gst,SUM(CAST(n.qty AS REAL)) qty,SUM(n.taxable) taxable,SUM(n.cgst) cgst,SUM(n.sgst) sgst,SUM(n.igst) igst
        FROM lines n JOIN invoices i ON i.voucher_id=n.voucher_id JOIN vouchers v ON v.id=n.voucher_id WHERE {w} GROUP BY n.hsn,n.unit,n.gst""")}

def setoff(r):
    """Input credit set-off: IGST credit first, then CGST/SGST credit; CGST and SGST never cross."""
    zero = dict(taxable=0, cgst=0, sgst=0, igst=0)
    out, itc = r.get("Sales", zero), r.get("Purchase", zero)
    due = {k: out[k] for k in ("igst", "cgst", "sgst")}; credit = {k: itc[k] for k in due}
    for src, dst in (("igst","igst"),("igst","cgst"),("igst","sgst"),("cgst","cgst"),("cgst","igst"),("sgst","sgst"),("sgst","igst")):
        x = min(credit[src], due[dst]); credit[src] -= x; due[dst] -= x
    return {"output": out, "input": itc, "payable": due, "carry": credit}
