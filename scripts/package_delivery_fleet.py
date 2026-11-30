"""Apply only the reviewed vehicle patch to the exact active Fiscal release."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:29f4c5b132f9e2a87836eec3ba9bb5d21d35a3a2be0e3cc3509be4dec823f6da"
PREDECESSOR="c88f7eff35fb377d653823621025333f308e8ecd"
SHARED=[
    "alembic.ini","app/main.py","app/delivery_api.py","app/delivery_logistics.py",
    "app/delivery_driver.py","app/delivery_driver_api.py","app/delivery_route_batches.py","app/delivery_orders.py",
    "app/static/orion-delivery-logistics.js","app/static/orion-delivery-dashboard.css",
    "app/static/orion-delivery-driver.js","app/static/orion-delivery-driver.html","app/static/orion-delivery-driver.css",
    "scripts/fiscal_migrations.py",
]
NEW=["app/delivery_fleet.py","app/fleet_migrations","app/static/delivery-vehicles","scripts/fleet_migrations.py"]

def run(*args,**kw):return subprocess.run(args,check=True,**kw)

def main():
    image=os.environ["FLEET_IMAGE"];revision=os.environ["FLEET_REVISION"]
    run("docker","pull",BASE)
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);source=root/"source";source.mkdir()
        cid=subprocess.check_output(["docker","create",BASE],text=True).strip()
        try:
            for p in SHARED:
                target=source/p;target.parent.mkdir(parents=True,exist_ok=True)
                run("docker","cp",cid+":/srv/app/"+p,str(target))
        finally:run("docker","rm",cid)
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",*SHARED])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        for p in NEW:
            src=Path(p);dest=source/p;dest.parent.mkdir(parents=True,exist_ok=True)
            if src.is_dir():shutil.copytree(src,dest,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            else:shutil.copy2(src,dest)
        assets=source/"app/static/delivery-vehicles"
        for line in (assets/"SHA256SUMS").read_text().splitlines():
            sha,name=line.split()
            assert hashlib.sha256((assets/name).read_bytes()).hexdigest()==sha,name
            assert (assets/name).read_bytes()[:4]==b"RIFF",name
        assert len(list(assets.glob("*.webp")))==9
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        for p in SHARED+NEW:
            src=Path(p)
            if src.is_dir():run("docker","cp",cid+":/srv/app/"+p+"/.",p)
            else:run("docker","cp",cid+":/srv/app/"+p,p)
    finally:run("docker","rm",cid)

if __name__=="__main__":main()
