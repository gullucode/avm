import csv, io, zipfile, xml.etree.ElementTree as ET
import engine
from engine import Bad
TABLES = ["subgroups","details","groups","ledgers","company","parties","items","vouchers","entries","invoices","lines","audit"]
TALLY_GROUP = {"Loans and Advances":"Loans & Advances (Asset)","Duties and Taxes (ITC)":"Duties & Taxes",
    "Duties and Taxes (Output)":"Duties & Taxes","Loans":"Loans (Liability)","Other Income":"Indirect Incomes"}
def rows(c, sql, *a): return [dict(r) for r in c.execute(sql, a)]
def money(p): return f"{p/100:.2f}"
def ledger_rows(c):
    return rows(c, """SELECT l.id,l.name,g.name grp,l.opening,p.gstin,p.state,p.address,p.bank,p.account,p.ifsc FROM ledgers l
      JOIN groups g ON g.id=group_id LEFT JOIN parties p ON p.ledger_id=l.id ORDER BY l.id""")
def voucher_rows(c):
    return rows(c, """SELECT v.id,v.date,v.type,v.number,v.narration,l.name ledger,e.amount FROM vouchers v JOIN entries e ON e.voucher_id=v.id
      JOIN ledgers l ON l.id=e.ledger_id WHERE v.cancelled=0 ORDER BY v.date,v.id,e.id""")

def tally(c):
    env = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(env, "HEADER"), "TALLYREQUEST").text = "Import Data"
    imp = ET.SubElement(ET.SubElement(env, "BODY"), "IMPORTDATA")
    ET.SubElement(ET.SubElement(imp, "REQUESTDESC"), "REPORTNAME").text = "All Masters"
    data = ET.SubElement(imp, "REQUESTDATA")
    def node(parent, tag, text=None, **attr):
        e = ET.SubElement(parent, tag, attr); e.text = text; return e
    def message(): return node(data, "TALLYMESSAGE")
    for g in rows(c, "SELECT g.name,s.parent FROM groups g JOIN subgroups s ON s.group_id=g.id"):
        m = node(message(), "GROUP", NAME=g["name"], ACTION="Create")
        node(node(m, "NAME.LIST"), "NAME", g["name"]); node(m, "PARENT", TALLY_GROUP.get(g["parent"], g["parent"]))
    for l in ledger_rows(c):
        m = node(message(), "LEDGER", NAME=l["name"], ACTION="Create")
        node(node(m, "NAME.LIST"), "NAME", l["name"])
        node(m, "PARENT", TALLY_GROUP.get(l["grp"], l["grp"]))
        node(m, "OPENINGBALANCE", money(-l["opening"]))  # Tally: debit is negative
        if l["gstin"]: node(m, "PARTYGSTIN", l["gstin"]); node(m, "GSTREGISTRATIONTYPE", "Regular")
    v = None; last = None
    for r in voucher_rows(c):
        if r["id"] != last:
            last = r["id"]
            v = node(message(), "VOUCHER", VCHTYPE=r["type"], ACTION="Create")
            node(v, "DATE", r["date"].replace("-", "")); node(v, "VOUCHERTYPENAME", r["type"])
            node(v, "VOUCHERNUMBER", r["number"]); node(v, "REFERENCE", r["number"]); node(v, "NARRATION", r["narration"])
        e = node(v, "ALLLEDGERENTRIES.LIST")
        node(e, "LEDGERNAME", r["ledger"]); node(e, "ISDEEMEDPOSITIVE", "Yes" if r["amount"] > 0 else "No")
        node(e, "AMOUNT", money(-r["amount"]))
    return ET.tostring(env, encoding="utf-8", xml_declaration=True)

def busy(c):
    out = io.BytesIO()
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+@-" and v else v
    with zipfile.ZipFile(out, "w") as z:
        def sheet(name, head, body):
            s = io.StringIO(); w = csv.writer(s); w.writerow(head)
            w.writerows([[safe(x) for x in r] for r in body]); z.writestr(name, s.getvalue().encode("utf-8-sig"))
        sheet("1_accounts.csv", ["Name","Group","Opening","Dr/Cr","GSTIN","State","Address","Bank","Account","IFSC"],
          [[l["name"], l["grp"], money(abs(l["opening"])), "D" if l["opening"] >= 0 else "C", *[l[k] for k in ("gstin","state","address","bank","account","ifsc")]] for l in ledger_rows(c)])
        sheet("2_items.csv", ["Name","HSN","Unit","GST %","Rate"], [list(r.values())[1:] for r in rows(c, "SELECT * FROM items")])
        sheet("3_vouchers.csv", ["Date","Type","Number","Ledger","Debit","Credit","Narration"],
          [[r["date"], r["type"], r["number"], r["ledger"], money(r["amount"]) if r["amount"] > 0 else "", money(-r["amount"]) if r["amount"] < 0 else "", r["narration"]] for r in voucher_rows(c)])
        inv = rows(c, """SELECT v.date,i.kind,i.number,l.name party,i.gstin,i.pos,n.item,n.hsn,n.unit,n.qty,n.rate,n.discount,n.gst,n.taxable,n.cgst,n.sgst,n.igst
          FROM lines n JOIN invoices i ON i.voucher_id=n.voucher_id JOIN vouchers v ON v.id=n.voucher_id JOIN ledgers l ON l.id=i.party_id WHERE v.cancelled=0""")
        head = list(inv[0]) if inv else ["No invoices"]
        sheet("4_invoice_items.csv", head, [[money(r[k]) if k in ("taxable","cgst","sgst","igst") else r[k] for k in head] for r in inv])
    return out.getvalue()

def full(c):
    d = {t: rows(c, f"SELECT * FROM {t}") for t in TABLES}
    return {"app": "avm-erp", "version": 1, "tables": d}

def restore(c, user, d):
    if d.get("app") != "avm-erp" or d.get("version") != 1: raise Bad("This is not an AVM ERP export file")
    with engine.tx(c):
        used = any(c.execute(f"SELECT 1 FROM {t}").fetchone() for t in ("vouchers","company","parties","items"))
        if used or c.execute("SELECT COUNT(*) FROM ledgers").fetchone()[0] > 1:
            raise Bad("Import works only in a new, empty installation, so nothing gets overwritten")
        c.execute("DELETE FROM ledgers"); c.execute("DELETE FROM groups")
        for t in TABLES:
            cols = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
            for r in d["tables"].get(t, []):
                if t == "audit": r.pop("id", None)
                if t == "vouchers": r["user_id"] = user["id"]
                if not set(r) <= cols: raise Bad("Unknown column in file")
                c.execute(f"INSERT INTO {t}({','.join(r)}) VALUES({','.join('?'*len(r))})", list(r.values()))
        engine.log(c, user["name"], "import", "full data")
