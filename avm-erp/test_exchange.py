import os, tempfile, unittest, json, io, zipfile, xml.etree.ElementTree as ET
os.environ["AVM_DB"] = os.path.join(tempfile.mkdtemp(), "a.db")
import db, app, engine, exchange
class X(unittest.TestCase):
    def test_roundtrip(self):
        c = db.connect(); u = {"id":1,"name":"a"}
        c.execute("INSERT INTO users(name,pw,role) VALUES('a','x','admin')")
        c.execute("INSERT INTO ledgers(name,group_id) SELECT 'A & B',id FROM groups WHERE name='Capital Account'")
        engine.post(c, u, "1", "Receipt", "2026-12-26", [(1, "100"), (2, "-100")])
        d = json.loads(json.dumps(exchange.full(c)))
        self.assertEqual(len(ET.fromstring(exchange.tally(c)).findall(".//VOUCHER")), 1)
        self.assertIn("3_vouchers.csv", zipfile.ZipFile(io.BytesIO(exchange.busy(c))).namelist())
        with self.assertRaises(engine.Bad): exchange.restore(c, u, d)
        db.DB += ".new"; db.init(); n = db.connect()
        import gst; n.executescript(gst.SCHEMA)
        n.execute("INSERT INTO users(name,pw,role) VALUES('a','x','admin')")
        exchange.restore(n, u, d)
        self.assertEqual(engine.balances(n, "2026-12-31"), engine.balances(c, "2026-12-31"))
if __name__ == "__main__": unittest.main()
