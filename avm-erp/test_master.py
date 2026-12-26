import os, tempfile, unittest
os.environ["AVM_DB"] = os.path.join(tempfile.mkdtemp(), "m.db")
from fastapi.testclient import TestClient
import app
api = TestClient(app.app)
class M(unittest.TestCase):
    def test_alter_and_companies(self):
        cr = {"name":"admin","password":"secret123"}
        def login(co):
            x = {"x-company":co}; api.post("/api/setup", json=cr, headers=x)
            return {**x, "x-token": api.post("/api/login", json=cr, headers=x).json()["token"]}
        h, h2 = login(""), login("second")
        ok = lambda u, b: self.assertEqual(api.post("/api/master/"+u, headers=h, json=b).status_code, 200)
        ok("group", {"name":"Delhi Banks","parent":"Bank Accounts"})
        g = next(x for x in api.get("/api/extra", headers=h).json()["groups"] if x["name"]=="Delhi Banks")
        ok("ledger", {"name":"HDFC","group_id":g["id"]}); ok("ledger", {"id":2,"name":"HDFC Current","group_id":g["id"],"opening":"10"})
        ok("item", {"name":"Hooter","unit":"NOS"}); ok("item", {"id":1,"name":"Hooter 24V","unit":"NOS"})
        ok("company", {"name":"AVM FIRE SOLUTION"})
        r = api.post("/api/vouchers", headers=h, json={"uid":"1","type":"Contra","date":"2026-12-26","lines":[[2,"5"],[1,"-5"]]})
        self.assertEqual(r.status_code, 200)
        t = api.get("/api/reports?upto=2026-12-31", headers=h).json()["trial"]
        self.assertIn(("Delhi Banks › HDFC Current","Bank Accounts"), [(x["name"],x["grp"]) for x in t])
        self.assertEqual(len(api.get("/api/data", headers=h2).json()["ledgers"]), 1)
        self.assertEqual(api.get("/api/data", headers={**h,"x-company":"second"}).status_code, 401)
if __name__ == "__main__": unittest.main()
