from contextlib import contextmanager
import os
from datetime import date
from decimal import Decimal, InvalidOperation
TYPES = {"Payment":"PAY","Receipt":"REC","Contra":"CON","Journal":"JRN","Sales":"SAL","Purchase":"PUR","Debit Note":"DBN","Credit Note":"CRN"}
CASHBANK = ("Cash-in-Hand","Bank Accounts")
class Bad(Exception): pass

def paise(v):
    try: d = Decimal(str(v))
    except InvalidOperation: raise Bad("Invalid amount")
    if not d.is_finite() or d != d.quantize(Decimal("0.01")) or abs(d) > 10**11: raise Bad("Invalid amount (max 2 decimals)")
    return int(d*100)

@contextmanager
def tx(c):
    c.execute("BEGIN IMMEDIATE")
    try: yield; c.execute("COMMIT")
    except BaseException: c.execute("ROLLBACK"); raise

def log(c, user, action, detail):
    c.execute("INSERT INTO audit(user,action,detail) VALUES(?,?,?)", (user, action, detail))

def post(c, user, uid, type, day, lines, narration="", extra=None, replaces=None):
    """lines = [(ledger_id, amount)], Dr positive, Cr negative (rupees). Same uid never posts twice."""
    if type not in TYPES: raise Bad("Unknown voucher type")
    try: d = date.fromisoformat(day)
    except ValueError: raise Bad("Invalid date")
    lines = [(int(l), paise(a)) for l, a in lines]
    if len(lines) < 2 or any(a == 0 for _, a in lines): raise Bad("Need at least two non-zero lines")
    if sum(a for _, a in lines): raise Bad("Debit must equal Credit")
    with tx(c):
        old = c.execute("SELECT id,number FROM vouchers WHERE uid=?", (uid,)).fetchone()
        if old: return dict(old)
        cash = []
        for l, a in lines:
            r = c.execute("SELECT COALESCE(s.parent,g.name) FROM ledgers l JOIN groups g ON g.id=l.group_id LEFT JOIN subgroups s ON s.group_id=g.id WHERE l.id=?", (l,)).fetchone()
            if not r: raise Bad("Ledger not found")
            cash.append((r[0] in CASHBANK, a))
        if type == "Contra" and not all(x for x, _ in cash): raise Bad("Contra allows only cash and bank ledgers")
        if type == "Payment" and not any(x and a < 0 for x, a in cash): raise Bad("Payment must credit cash or bank")
        if type == "Receipt" and not any(x and a > 0 for x, a in cash): raise Bad("Receipt must debit cash or bank")
        prev = None
        if replaces:
            if user.get("role") == "operator": raise Bad("Operators cannot edit")
            prev = c.execute("SELECT number FROM vouchers WHERE id=? AND type=? AND cancelled=0", (replaces, type)).fetchone()
            if not prev: raise Bad("Entry to edit not found")
            c.execute("UPDATE vouchers SET cancelled=1 WHERE id=?", (replaces,))
            log(c, user["name"], "edit", f"voucher {replaces} replaced")
        fy = d.year if d.month >= 4 else d.year-1
        if os.environ.get("DATABASE_URL"):
            # Serialize voucher-number allocation per type and financial year.
            c.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (f"{type}:{fy}",))
        seq = c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM vouchers WHERE type=? AND fy=?", (type, fy)).fetchone()[0]
        no = f"{TYPES[type]}/{fy%100:02}-{(fy+1)%100:02}/{seq:04}"
        vid = c.execute("INSERT INTO vouchers(uid,type,fy,seq,number,date,narration,user_id) VALUES(?,?,?,?,?,?,?,?)",
            (uid, type, fy, seq, no, d.isoformat(), narration, user["id"])).lastrowid
        c.executemany("INSERT INTO entries(voucher_id,ledger_id,amount) VALUES(?,?,?)", [(vid, l, a) for l, a in lines])
        if prev: no = prev[0]; c.execute("UPDATE vouchers SET number=? WHERE id=?", (no, vid))
        if extra: extra(vid)
        log(c, user["name"], "create", f"{no} {lines} (paise)")
        return {"id": vid, "number": no}

def cancel(c, user, vid, reason):
    if not reason.strip(): raise Bad("Reason required")
    with tx(c):
        if not c.execute("UPDATE vouchers SET cancelled=1 WHERE id=? AND cancelled=0", (vid,)).rowcount:
            raise Bad("Voucher not found or already cancelled")
        log(c, user["name"], "cancel", f"voucher {vid}: {reason}")

def balances(c, upto, since="0000-01-01", opening=True):
    return [dict(r) for r in c.execute(f"""SELECT l.id,CASE WHEN s.parent IS NULL THEN l.name ELSE g.name||' › '||l.name END name,COALESCE(s.parent,g.name) grp,g.nature,
      {'l.opening' if opening else '0'} + COALESCE((SELECT SUM(e.amount) FROM entries e JOIN vouchers v ON v.id=e.voucher_id
      WHERE e.ledger_id=l.id AND v.cancelled=0 AND v.date BETWEEN ? AND ?),0) bal
      FROM ledgers l JOIN groups g ON g.id=l.group_id LEFT JOIN subgroups s ON s.group_id=g.id ORDER BY grp,name""", (since, upto))]

def reports(c, upto):
    """Balance sheet profit is cumulative; P&L covers the financial year of 'upto'. No closing stock yet."""
    d = date.fromisoformat(upto); start = f"{d.year if d.month>=4 else d.year-1}-04-01"
    b = balances(c, upto)
    pl = balances(c, upto, start, False)
    inc = -sum(x["bal"] for x in pl if x["nature"]=="income")
    exp = sum(x["bal"] for x in pl if x["nature"]=="expense")
    assets = sum(x["bal"] for x in b if x["nature"]=="asset")
    liab = -sum(x["bal"] for x in b if x["nature"]=="liability")
    retained = -sum(x["bal"] for x in b if x["nature"] in ("income","expense"))
    diff = sum(x["bal"] for x in b)
    return {"all":b, "pl":pl, "trial":[x for x in b if x["bal"]], "debit":sum(max(x["bal"],0) for x in b),
      "credit":-sum(min(x["bal"],0) for x in b), "opening_difference":diff,
      "income":inc, "expense":exp, "profit":inc-exp, "assets":assets, "liabilities":liab, "retained":retained}
