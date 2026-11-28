"""Create a reviewed CRM-only overlay without replacing divergent live shared assets."""
from pathlib import Path
import subprocess
import os
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
BEFORE="3afa8b1c069bcbafe498a3e446bd2d673a7f303e"
FILES=("app/delivery_api.py","app/delivery_crm.py","app/main.py","app/static/orion-suite.js",
       "app/static/panel.html","app/static/orion-delivery-editor.css","app/static/orion-delivery-crm.js")
NEW="app/static/orion-delivery-crm.js"
SHARED={"app/main.py","app/static/orion-suite.js","app/static/panel.html"}

def out(*args):
    return subprocess.check_output(args,cwd=ROOT)

def run(*args):
    subprocess.run(args,cwd=ROOT,check=True)

base=os.environ["BASE"]
image=os.environ["IMAGE"]
run("docker","pull",base)
cid=out("docker","create",base).decode().strip()
stage=ROOT/"release-overlay"
stage.mkdir(exist_ok=True)
try:
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        for i,path in enumerate(FILES):
            desired=(ROOT/path).read_bytes()
            target=stage/"source"/path
            target.parent.mkdir(parents=True,exist_ok=True)
            live=tmp/f"live-{i}"
            probe=subprocess.run(["docker","cp",f"{cid}:/srv/app/{path}",str(live)],capture_output=True)
            if path==NEW:
                assert probe.returncode!=0 and not live.exists(),f"Unexpected existing file: {path}"
            else:
                assert probe.returncode==0 and live.is_file() and not live.is_symlink(),path
                prior=out("git","show",f"{BEFORE}:{path}")
                if live.read_bytes()!=prior:
                    assert path in SHARED,f"Unreviewed runtime divergence: {path}"
                    original=tmp/f"old-{i}"; original.write_bytes(prior)
                    update=tmp/f"new-{i}"; update.write_bytes(desired)
                    merge=subprocess.run(["git","merge-file","-p",str(live),str(original),str(update)],capture_output=True)
                    assert merge.returncode==0,f"Overlapping production modifications: {path}"
                    desired=merge.stdout
                    print("Merged disjoint existing production changes:",path,flush=True)
            target.write_bytes(desired)
    (stage/"Dockerfile").write_text(f"FROM {base}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision=\"{os.environ['GITHUB_SHA']}\"\n",encoding="utf-8")
    run("docker","build","--platform","linux/amd64","-t",image,str(stage))
    run("docker","run","--rm","--network","none","--entrypoint","python",image,"-B","-c","from app.main import app; from app.delivery_api import router; assert any(getattr(r,'path','').endswith('/crm/customers') and 'POST' in (getattr(r,'methods',None) or ()) for r in router.routes); from pathlib import Path; assert Path('/srv/app/app/static/orion-delivery-crm.js').is_file()")
finally:
    run("docker","rm",cid)
