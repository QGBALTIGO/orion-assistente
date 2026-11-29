from pathlib import Path
import subprocess, os
base=os.environ["BASE"]
stage=Path("diagnostic-overlay")
root=stage/"source"/"app"
root.mkdir(parents=True,exist_ok=True)
subprocess.run(["docker","pull",base],check=True)
cid=subprocess.check_output(["docker","create",base],text=True).strip()
try:
    subprocess.run(["docker","cp",cid+":/srv/app/app/main.py",str(stage/"main.py")],check=True)
    main=(stage/"main.py").read_text()
    anchor='@app.on_event("startup")\nasync def startup_baltigo_read_only_diagnostic():'
    assert main.count(anchor)==1
    patch='@app.on_event("startup")\nasync def startup_delivery_live_diagnostic():\n    from app.delivery_live_diagnostic import snapshot\n    await snapshot()\n\n\n'
    (root/"main.py").write_text(main.replace(anchor,patch+anchor))
    (root/"delivery_live_diagnostic.py").write_bytes(Path("app/delivery_live_diagnostic.py").read_bytes())
    for p in root.glob("*.py"): compile(p.read_bytes(),str(p),"exec")
finally:
    subprocess.run(["docker","rm",cid],check=True)
(stage/"Dockerfile").write_text(f"FROM {base}\nCOPY source/ /srv/app/\n")
subprocess.run(["docker","build","--platform","linux/amd64","-t",os.environ["IMAGE"],str(stage)],check=True)
subprocess.run(["docker","run","--rm","--network","none","--entrypoint","python",os.environ["IMAGE"],"-c","from app.delivery_live_diagnostic import enum,STATES; assert enum('connected',STATES)=='connected'; assert enum('arbitrary confidential value',STATES)=='other'; from app.main import app; assert any(fn.__name__=='startup_delivery_live_diagnostic' for fn in app.router.on_startup)"],check=True)
