import os, tempfile, unittest
os.environ["AVM_DB"] = os.path.join(tempfile.mkdtemp(), "e.db")
from fastapi.testclient import TestClient
import app, db, gst
api = TestClient(app.app)
class E(unittest.TestCase):
    def test_edit_restore(self):
        cr = {"name":"admin","password":"secret123"}; api.post("/api/setup", json=cr)
        h = {"x-token": api.post("/api/login", json=cr).json()["token"]}
        c = db.connect(); cap = gst.ledger(c, "Capital", "Capital Account")
        b = {"uid":"1","type":"Receipt","date":"2026-12-01","lines":[[1,"100"],[cap,"-100"]]}
        a = api.post("/api/vouchers", headers=h, json=b).json()
        e = api.post("/api/vouchers", headers=h, json={**b,"uid":"2","replaces":a["id"],"lines":[[1,"150"],[cap,"-150"]]}).json()
        self.assertEqual(e["number"], a["number"])
        data = api.get("/api/export/avm", headers=h).json()
        self.assertEqual(api.post("/api/restore", headers=h, json=data).status_code, 200)
        self.assertEqual(sum(x["amount"] for x in api.get("/api/book?since=2026-04-01&upto=2027-03-31", headers=h).json() if x["amount"]>0), 15000)
        self.assertEqual(api.post("/api/restore", headers=h, json={"x":1}).status_code, 400)
        r = gst.setoff({"Sales":dict(taxable=0,cgst=900,sgst=900,igst=0),"Purchase":dict(taxable=0,cgst=0,sgst=0,igst=1000)})
        self.assertEqual(r["payable"], {"igst":0,"cgst":0,"sgst":800})
if __name__ == "__main__": unittest.main()
