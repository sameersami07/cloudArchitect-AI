import json, os, sys, tempfile, unittest, io, zipfile
from pathlib import Path
from unittest.mock import patch
temp=tempfile.TemporaryDirectory()
os.environ["CLOUDARCH_DB"]=str(Path(temp.name)/"test.sqlite3")
os.environ["GEMINI_FREE_TIER_CONFIRMED"]="false"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from fastapi.testclient import TestClient
from main import app
from engine import analyze, evaluate_scenarios, generate, Requirements, validate_ai_design

client=TestClient(app)
base=dict(name="Shopping app",description="An e-commerce app with SQL and images",requests_per_day=5000,budget_inr=5000)
class Tests(unittest.TestCase):
    def test_github_pages_cors(self):
        origin="https://sameersami07.github.io"
        response=client.options("/api/health",headers={
            "Origin":origin,
            "Access-Control-Request-Method":"POST",
            "Access-Control-Request-Headers":"content-type",
        })
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers.get("access-control-allow-origin"),origin)
    def test_demo_deterministic(self):
        a=generate(Requirements(**base)); b=generate(Requirements(**base))
        self.assertEqual(a,b)
        self.assertEqual(a["analysis"]["mode"],"demo")
        self.assertEqual(a["analysis"]["pattern"],"web_application")
        self.assertEqual(a["terraform"]["resource"]["google_cloud_run_v2_service"]["app"]["labels"]["architecture-pattern"],"web-application")
        self.assertTrue(a["selected"]["feasible"])
        self.assertEqual(a["selected"]["database"],"sql")
        self.assertFalse(a["terraform"]["resource"]["google_sql_database_instance"]["db"]["settings"]["ip_configuration"]["ipv4_enabled"])
        self.assertNotIn("allUsers",json.dumps(a["terraform"]))
    def test_budget_failure(self):
        a=generate(Requirements(**{**base,"budget_inr":1}))
        self.assertIsNotNone(a["warning"])
        self.assertFalse(a["selected"]["feasible"])
    def test_gemini_fallback(self):
        a=generate(Requirements(**base,use_ai=True))
        self.assertEqual(a["analysis"]["mode"],"demo")
        self.assertIn("not enabled",a["analysis"]["summary"])
    def test_database_choices(self):
        for db in ["none","nosql","sql"]:
            a=generate(Requirements(**base,database=db,storage_gib=0))
            self.assertEqual(a["selected"]["database"],db)
            self.assertNotIn("google_storage_bucket",a["terraform"]["resource"])
        self.assertIn("google_firestore_database",generate(Requirements(**base,database="nosql"))["terraform"]["resource"])
    def test_capacity(self):
        a=generate(Requirements(**{**base,"requests_per_day":10000000},latency_ms=60000,concurrency=1,peak_factor=100))
        self.assertTrue(all(not c["capacity_ok"] for c in a["candidates"]))
    def test_constraint_headroom_and_balanced_goal(self):
        a=generate(Requirements(**base,min_capacity_headroom_pct=90))
        self.assertNotEqual(a["selected"]["name"],"Economy")
        self.assertTrue(a["selected"]["headroom_ok"])
        balanced=generate(Requirements(**{**base,"budget_inr":100000000,"optimization_goal":"balanced"}))
        self.assertGreaterEqual(balanced["selected"]["capacity_headroom_pct"],80)
        self.assertEqual(balanced["selected"]["name"],"Balanced")
    def test_ai_design_validation(self):
        self.assertIsNone(validate_ai_design({"database":"sql","pattern":"api_service","summary":"A private API."}))
        self.assertIsNotNone(validate_ai_design({"database":"public","pattern":"api_service","summary":"invalid"}))
    def test_ai_retries_invalid_design_with_correction(self):
        from types import SimpleNamespace
        valid=json.dumps({"database":"sql","pattern":"api_service","summary":"Private API with SQL."})
        with patch.dict(os.environ,{"GEMINI_FREE_TIER_CONFIRMED":"true","GEMINI_API_KEY":"test-key"}):
            with patch("google.genai.Client") as gemini:
                gemini.return_value.models.generate_content.side_effect=[
                    SimpleNamespace(text='{"database":"unsupported","pattern":"api_service","summary":"invalid"}'),
                    SimpleNamespace(text=valid),
                ]
                result=analyze(Requirements(**base,use_ai=True))
        self.assertEqual(result["mode"],"gemini")
        self.assertEqual(gemini.return_value.models.generate_content.call_count,2)
        self.assertIn("Correction required",gemini.return_value.models.generate_content.call_args_list[1].kwargs["contents"])
    def test_100_scenario_evaluation_is_deterministic(self):
        req=Requirements(**base)
        first=evaluate_scenarios(req); second=evaluate_scenarios(req)
        self.assertEqual(first,second)
        self.assertEqual(first["scenario_count"],100)
        self.assertEqual(first["feasible_count"]+first["infeasible_count"],100)
    def test_api(self):
        self.assertEqual(client.get("/api/health").status_code,200)
        result=client.post("/api/projects",json=base)
        self.assertEqual(result.status_code,201); p=result.json(); pid=p["id"]
        self.assertEqual(client.get("/api/projects/"+pid).json(),p)
        self.assertTrue(any(x["id"]==pid for x in client.get("/api/projects").json()))
        archive=client.get("/api/projects/"+pid+"/terraform")
        self.assertEqual(archive.status_code,200)
        z=zipfile.ZipFile(io.BytesIO(archive.content)); self.assertEqual(json.loads(z.read("main.tf.json")),p["terraform"])
        pdf=client.get("/api/projects/"+pid+"/report"); self.assertEqual(pdf.status_code,200); self.assertTrue(pdf.content.startswith(b"%PDF"))
        with patch("main.cli_command",return_value=None):
            validation=client.post("/api/projects/"+pid+"/validate").json()
        self.assertEqual(validation["terraform"]["status"],"unavailable")
        self.assertEqual(validation["checkov"]["status"],"unavailable")
        self.assertEqual(client.delete("/api/projects/"+pid).status_code,204)
        self.assertEqual(client.get("/api/projects/"+pid).status_code,404)
        self.assertEqual(client.post("/api/projects",json={**base,"budget_inr":-1}).status_code,422)
        simulated=client.post("/api/simulate",json=base).json()
        self.assertIn("selected",simulated)
        self.assertEqual(client.post("/api/evaluate",json=base).json()["scenario_count"],100)
        self.assertEqual(client.get("/api/projects").json(),[])
if __name__=="__main__": unittest.main()
