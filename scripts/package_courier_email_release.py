"""Overlay only the audited API/worker files on their exact deployed images."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
BEFORE="fc1b114ad7e4985002068429a7dde54a5a747842"
NEW="alembic/versions/0119_delivery_invite_email.py"
MAIL=("app/email_transport.py","app/email_outbox.py")
API=(*MAIL,"app/delivery_driver.py","app/static/orion-delivery-logistics.js",
     "scripts/backup_and_migrate_delivery.py",NEW)

def call(*args):
    subprocess.run(args,cwd=ROOT,check=True)

def out(*args):
    return subprocess.check_output(args,cwd=ROOT,text=True).strip()

def before(f):
    return subprocess.check_output(["git","show",f"{BEFORE}:{f}"],cwd=ROOT)

def build(base,tag,files):
    call("docker","pull","--platform","linux/amd64",base)
    cid=out("docker","create","--platform","linux/amd64",base)
    try:
        assert out("docker","inspect","--format","{{.Config.WorkingDir}}",cid)=="/srv/app"
        with TemporaryDirectory(prefix="orion-courier-mail-") as tmp:
            folder=Path(tmp)
            for i,f in enumerate(files):
                live=folder/str(i)
                probe=subprocess.run(["docker","cp",f"{cid}:/srv/app/{f}",str(live)],cwd=ROOT,capture_output=True)
                if f==NEW:
                    assert probe.returncode!=0 and not live.exists(),"Migration already exists in production"
                else:
                    assert probe.returncode==0 and live.is_file() and live.read_bytes()==before(f),f"Unexpected production divergence: {f}"
                target=folder/"source"/f
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes((ROOT/f).read_bytes())
            head=out("git","rev-parse","HEAD")
            (folder/"Dockerfile").write_text(f'FROM {base}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{head}"\n',encoding="utf-8")
            call("docker","build","--platform","linux/amd64","-t",tag,str(folder))
    finally:
        call("docker","rm",cid)

if __name__=="__main__":
    build(os.environ["API_BASE"],os.environ["API_IMAGE"],API)
    build(os.environ["WORKER_BASE"],os.environ["WORKER_IMAGE"],MAIL)
    call("docker","run","--rm","--network","none","--entrypoint","python",os.environ["API_IMAGE"],"-B","-c","from app.delivery_driver import enroll; from app.email_transport import KINDS; assert 'courier_invite' in KINDS")
