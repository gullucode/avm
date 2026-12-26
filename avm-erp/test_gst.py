import os, tempfile, unittest
os.environ["AVM_DB"] = os.path.join(tempfile.mkdtemp(), "g.db")
import app, db, gst
class G(unittest.TestCase):
    def test_invoice(self):
        c = db.connect()
        c.execute("INSERT INTO users(name,pw,role) VALUES('a','x','admin')")
        co = "27AAPFU0939F1ZV"; self.assertEqual(gst.gstin(co), co)
        with self.assertRaises(gst.Bad): gst.gstin(co[:-1]+"A")
        c.execute("INSERT INTO company VALUES(1,?,'')", (co,))
        lid = gst.ledger(c, "Buyer", "Sundry Debtors")
        c.execute("INSERT INTO parties VALUES(?,'','27','','','','')", (lid,))
        b = {"uid":"1","kind":"Sales","party_id":lid,"number":"AVM/001","date":"2026-12-26","pos":"27",
             "items":[{"item":"Detector","hsn":"8531","qty":"2","rate":"500","discount":"10","gst":"18"}]}
        u = {"id":1,"name":"a"}
        gst.invoice(c, u, b); gst.invoice(c, u, b)
        r = gst.registers(c, "Sales", "2026-12-01", "2026-12-31")["register"]
        self.assertEqual((len(r), r[0]["taxable"], r[0]["cgst"], r[0]["sgst"], r[0]["total"]), (1, 90000, 8100, 8100, 106200))
        with self.assertRaises(gst.Bad): gst.invoice(c, u, {**b, "uid":"2"})
        gst.invoice(c, u, {**b, "uid":"3", "number":"AVM/002", "pos":"07"})
        self.assertEqual(gst.registers(c, "Sales", "2026-12-01", "2026-12-31")["register"][1]["igst"], 16200)
        self.assertEqual(c.execute("SELECT SUM(amount) FROM entries").fetchone()[0], 0)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0], 2)
if __name__ == "__main__": unittest.main()
