import os, tempfile, unittest, sqlite3
os.environ["AVM_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from fastapi.testclient import TestClient
import app, db, engine
api = TestClient(app.app)
class T(unittest.TestCase):
    def test_flow(self):
        cred = {"name":"admin","password":"secret123"}
        self.assertEqual(api.post("/api/setup", json=cred).status_code, 200)
        h = {"x-token": api.post("/api/login", json=cred).json()["token"]}
        c = db.connect(); g = {r["name"]:r["id"] for r in c.execute("SELECT * FROM groups")}
        for n, gr in [("Bank","Bank Accounts"),("Capital","Capital Account"),("Sales","Sales Accounts"),("Rent","Indirect Expenses")]:
            self.assertEqual(api.post("/api/ledgers", headers=h, json={"name":n,"group_id":g[gr]}).status_code, 200)
        l = {r["name"]:r["id"] for r in c.execute("SELECT * FROM ledgers")}
        def v(uid, type, dr, cr, amt, amt2=None, day="2026-12-01"):
            return api.post("/api/vouchers", headers=h, json={"uid":uid,"type":type,"date":day,"lines":[[l[dr],amt],[l[cr],"-"+(amt2 or amt)]]})
        self.assertEqual(v("1","Receipt","Bank","Capital","100000").json()["number"], "REC/26-27/0001")
        v("2","Sales","Cash","Sales","25000.50"); r = v("3","Payment","Rent","Bank","8000")
        v("3","Payment","Rent","Bank","8000")  # retry must not duplicate
        self.assertEqual(c.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0], 3)
        self.assertEqual(v("4","Journal","Rent","Bank","10","9.99").status_code, 400)
        self.assertEqual(v("5","Journal","Rent","Bank","10.001").status_code, 400)
        self.assertEqual(v("6","Contra","Rent","Bank","10").status_code, 400)
        x = engine.reports(c, "2026-12-26")
        self.assertEqual((x["debit"], x["credit"]), (12500050, 12500050))
        self.assertEqual(x["profit"], 1700050)
        self.assertEqual(x["assets"], x["liabilities"] + x["retained"])
        api.post(f"/api/vouchers/{r.json()['id']}/cancel", headers=h, json={"reason":"wrong"})
        self.assertEqual(engine.reports(c, "2026-12-26")["profit"], 2500050)
        self.assertEqual(v("7","Journal","Rent","Bank","1",day="2027-04-01").json()["number"], "JRN/27-28/0001")
        with self.assertRaises(sqlite3.DatabaseError): c.execute("DELETE FROM vouchers")
        self.assertEqual(api.get("/api/data").status_code, 401)
        self.assertEqual(api.get("/api/backup", headers=h).content[:6], b"SQLite")
if __name__ == "__main__": unittest.main()
