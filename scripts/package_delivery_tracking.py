"""Build a tracking-only overlay on the exact active immutable release."""
from pathlib import Path
import os,subprocess,tempfile
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:c689c025caa06bdbc0ec9da173e2ca71b71d5ef487c6e0560c9ba9793978f4f5"
PREDECESSOR="5479542255c824585a6780b4e1698993a013658d"
FILES=["app/delivery_driver.py","app/delivery_storefront.py","app/static/orion-delivery-driver.js","app/static/orion-delivery-driver.html","app/static/orion-delivery-logistics.js","app/static/orion-delivery-store.js","app/static/orion-delivery-store.html"]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    image=os.environ["TRACK_IMAGE"];revision=os.environ["TRACK_REVISION"]
    run("docker","pull",BASE)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=root/"source";source.mkdir()
        cid=subprocess.check_output(["docker","create",BASE],text=True).strip()
        try:
            for name in FILES:
                dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True)
                run("docker","cp",f"{cid}:/srv/app/{name}",str(dest))
        finally:run("docker","rm",cid)
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",*FILES])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        for name in FILES:
            if (source/name).read_bytes()!=Path(name).read_bytes():raise RuntimeError(f"Unexpected source divergence: {name}")
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        for name in FILES:run("docker","cp",f"{cid}:/srv/app/{name}",name)
    finally:run("docker","rm",cid)
if __name__=="__main__":main()
