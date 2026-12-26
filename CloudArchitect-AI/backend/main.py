import io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, uuid, zipfile
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from xml.sax.saxutils import escape
from engine import Requirements, evaluate_scenarios, generate, PRICE

app=FastAPI(title="CloudArchitect AI",version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://cloud-architect-ai-5ra4.vercel.app",
        "https://sameersami07.github.io",
    ],
    allow_methods=["GET","POST","DELETE"],
    allow_headers=["Content-Type"],
)
DB = Path(
    os.getenv(
        "CLOUDARCH_DB",
        "/tmp/projects.sqlite3"
        if os.getenv("VERCEL")
        else str(Path(__file__).parent / "projects.sqlite3"),
    )
)
def connect():
    conn=sqlite3.connect(DB); conn.execute("CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)"); return conn
def cli_command(name):
    if name=="checkov":
        script=Path(sys.executable).parent/"checkov"
        if script.is_file(): return [sys.executable,str(script)]
    executable=shutil.which(name)
    if executable: return [executable]
    if name=="terraform" and os.name=="nt":
        package_root=Path(os.getenv("LOCALAPPDATA",Path.home()/"AppData"/"Local"))/"Microsoft"/"WinGet"/"Packages"
        matches=list(package_root.glob("Hashicorp.Terraform_*/terraform.exe"))
        if matches: return [str(max(matches,key=lambda path:path.stat().st_mtime))]
    return None
def bounded_output(value,limit=4000):
    cleaned=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",value or "")
    if len(cleaned)<=limit: return cleaned
    summary=[line.strip() for line in cleaned.splitlines() if line.strip().startswith(("terraform_json scan results:","Passed checks:","Failed checks:","Skipped checks:","Parsing errors:"))]
    if not summary: return cleaned[-limit:]
    header="\n".join(summary)+"\n... output truncated; showing recent details ...\n"
    return header+cleaned[-max(0,limit-len(header)):]
@app.get("/api/health")
def health(): return {"status":"ok","gemini_enabled":os.getenv("GEMINI_FREE_TIER_CONFIRMED")=="true" and bool(os.getenv("GEMINI_API_KEY")),"pricing":PRICE}
@app.post("/api/projects",status_code=201)
def create(req:Requirements):
    data=generate(req); data.update(id=str(uuid.uuid4()),created=datetime.now(timezone.utc).isoformat())
    with connect() as c: c.execute("INSERT INTO projects VALUES(?,?,?)",(data["id"],data["created"],json.dumps(data)))
    return data
@app.post("/api/simulate")
def simulate(req:Requirements):
    return generate(req.model_copy(update={"use_ai":False}))
@app.post("/api/evaluate")
def evaluate(req:Requirements):
    return evaluate_scenarios(req)
@app.get("/api/projects")
def projects():
    with connect() as c: return [json.loads(row[0]) for row in c.execute("SELECT data FROM projects ORDER BY created DESC")]
@app.get("/api/projects/{pid}")
def get(pid:str):
    with connect() as c: row=c.execute("SELECT data FROM projects WHERE id=?",(pid,)).fetchone()
    if not row: raise HTTPException(404,"Project not found")
    return json.loads(row[0])
@app.delete("/api/projects/{pid}",status_code=204)
def delete(pid:str):
    with connect() as c:
        if not c.execute("DELETE FROM projects WHERE id=?",(pid,)).rowcount: raise HTTPException(404,"Project not found")
    return Response(status_code=204)
@app.get("/api/projects/{pid}/terraform")
def download_tf(pid:str):
    p=get(pid); out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("main.tf.json",json.dumps(p["terraform"],indent=2))
        z.writestr("terraform.tfvars.example",'project_id = "YOUR_EXISTING_PROJECT_ID"\ncontainer_image = "YOUR_CONTAINER_IMAGE_URI"\n')
        z.writestr("README.txt","Planning template only. Do not run terraform apply. No resources have been created. Install Terraform, then run terraform init -backend=false and terraform validate (provider download requires internet). Configure service APIs, application image, IAM permissions, secret values, and connectivity for your actual application separately. Validation is not deployment readiness.")
    return Response(out.getvalue(),media_type="application/zip",headers={"Content-Disposition":"attachment; filename=cloudarchitect-terraform.zip"})
@app.post("/api/projects/{pid}/validate")
def validate_project(pid:str):
    project=get(pid); config_path=None
    result={"terraform":{"status":"unavailable","output":"","hint":"Install Terraform CLI to run provider schema validation."},"checkov":{"status":"unavailable","output":"","hint":"Install Checkov to run static security checks."}}
    terraform_cli=cli_command("terraform"); checkov_cli=cli_command("checkov")
    with tempfile.TemporaryDirectory(prefix="cloudarchitect-validate-") as workdir:
        config_path=Path(workdir)/"main.tf.json"
        config_path.write_text(json.dumps(project["terraform"],indent=2),encoding="utf-8")
        checkov_dir=Path(workdir)/"checkov"
        checkov_dir.mkdir()
        checkov_path=checkov_dir/"main.tf.json"
        checkov_path.write_text(json.dumps({"resource":project["terraform"]["resource"]},indent=2),encoding="utf-8")
        safe_env={"PATH":os.environ.get("PATH",""),"HOME":workdir,"APPDATA":workdir,"USERPROFILE":workdir,"TEMP":workdir,"TMP":workdir}
        if os.name=="nt" and os.getenv("SystemRoot"): safe_env["SystemRoot"]=os.environ["SystemRoot"]
        for key in ("HTTP_PROXY","HTTPS_PROXY","NO_PROXY","SSL_CERT_FILE","REQUESTS_CA_BUNDLE"):
            if os.getenv(key): safe_env[key]=os.environ[key]
        if terraform_cli:
            try:
                init=subprocess.run(terraform_cli+["init","-backend=false","-input=false","-no-color"],cwd=workdir,env=safe_env,capture_output=True,text=True,timeout=120)
                if init.returncode:
                    result["terraform"]={"status":"fail","output":bounded_output(init.stderr or init.stdout),"hint":"Terraform provider initialization failed; no resources were deployed."}
                else:
                    checked=subprocess.run(terraform_cli+["validate","-no-color"],cwd=workdir,env=safe_env,capture_output=True,text=True,timeout=60)
                    result["terraform"]={"status":"pass" if checked.returncode==0 else "fail","output":bounded_output(checked.stdout+"\n"+checked.stderr),"hint":"Provider schema validation only; no resources were deployed."}
            except subprocess.TimeoutExpired:
                result["terraform"]={"status":"timeout","output":"","hint":"Terraform validation exceeded its time limit; no resources were deployed."}
            except OSError as exc:
                result["terraform"]={"status":"error","output":str(exc)[:1000],"hint":"Terraform could not be started."}
        if checkov_cli:
            try:
                checked=subprocess.run(checkov_cli+["-f",str(checkov_path),"--framework","terraform_json","--compact"],cwd=workdir,env=safe_env,capture_output=True,text=True,timeout=120)
                output=checked.stdout+"\n"+checked.stderr
                parse_errors=re.search(r"Parsing errors:\s*[1-9]",output) or "Failed to parse template" in output
                status="error" if checked.returncode not in (0,1) or "There are no runners to run" in output or parse_errors else "pass" if checked.returncode==0 else "findings"
                result["checkov"]={"status":status,"output":bounded_output(output),"hint":"Static policy scan of generated resources only; provider and configuration schema are checked by Terraform."}
            except subprocess.TimeoutExpired:
                result["checkov"]={"status":"timeout","output":"","hint":"Checkov exceeded its time limit."}
            except OSError as exc:
                result["checkov"]={"status":"error","output":str(exc)[:1000],"hint":"Checkov could not be started."}
    return result
@app.get("/api/projects/{pid}/report")
def report(pid:str):
    p=get(pid); out=io.BytesIO(); s=getSampleStyleSheet(); req=p["requirements"]; c=p["selected"]
    def para(t,style="BodyText"): return Paragraph(escape(str(t)),s[style])
    story=[para("CloudArchitect AI","Title"),para(req["name"],"Heading1"),para(req["description"]),para(f"Generated: {p['created']} | Mode: {p['analysis']['mode']}"),Spacer(1,12),para("Recommended architecture","Heading2"),para(f"{c['name']} | Database: {c['database']} | INR {c['total_inr']:,.2f}/month vs budget INR {req['budget_inr']:,.2f}"),para(p["warning"] or "All modeled constraints satisfied."),para(p["analysis"]["summary"]),para("Cost breakdown","Heading2")]
    table=Table([["Service","USD / month","INR / month"]]+[[i["service"],f"{i['usd']:.2f}",f"{i['inr']:.2f}"] for i in c["items"]]); table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#163650")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.whitesmoke,colors.white]),("BOTTOMPADDING",(0,0),(-1,-1),8)])); story.extend([table,para("Alternative designs","Heading2")])
    for a in p["candidates"]: story.append(para(f"{a['name']}: INR {a['total_inr']:,.2f} | {'feasible' if a['feasible'] else 'constraint not met'}"))
    story.append(para("Local configuration and policy checks","Heading2"))
    for row in p["checks"]: story.append(para(f"{row['status'].upper()}: {row['label']} — {row['detail']}"))
    story.extend([para("Assumptions and limitations","Heading2"),para(p["validation_note"]),para(p["pricing"]["limitations"]),para(p["pricing"]["exchange_rate_note"]),para("Pricing sources","Heading2")])
    for url in p["pricing"]["sources"].values(): story.append(para(url))
    SimpleDocTemplate(out).build(story)
    return Response(out.getvalue(),media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=cloudarchitect-report.pdf"})
