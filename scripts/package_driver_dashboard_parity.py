"""Patch only the driver portal on the currently serving immutable image."""
from pathlib import Path
import os, subprocess, tempfile
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:396aed031d137fe7b93db843a40f25747b7ef105dee0695112c7abae25db226e"
PREDECESSOR="1bac164a154e2929b858914aeecda60b6f97d022"
FILES=["app/static/orion-delivery-driver.js","app/static/orion-delivery-driver.css","app/static/orion-delivery-driver.html"]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    image=os.environ["DRIVER_IMAGE"]
    revision=os.environ["DRIVER_REVISION"]
    run("docker","pull",BASE)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        source=root/"source"
        cid=subprocess.check_output(["docker","create",BASE],text=True).strip()
        try:
            for name in FILES:
                dest=source/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                run("docker","cp",f"{cid}:/srv/app/{name}",str(dest))
        finally:
            run("docker","rm",cid)
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",*FILES])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        for name in FILES:
            if (source/name).read_bytes()!=Path(name).read_bytes():
                raise RuntimeError(f"Candidate differs from reviewed source: {name}")
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        run("docker","cp",f"{cid}:/srv/app/app/static/.","app/static/")
    finally:
        run("docker","rm",cid)
if __name__=="__main__":main()
