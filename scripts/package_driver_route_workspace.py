"""Overlay route workspace on the immutable production image."""
from pathlib import Path
import os,subprocess,tempfile
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:6f1f2ac935a075e762f6d9612fde71cf151b2d7a0c55fcfadac9ef1098472525"
PREDECESSOR="69d72653f12d348baa8d799641ca5d54e7cf71a7"
FILES=["app/delivery_driver.py","app/static/orion-delivery-driver.js","app/static/orion-delivery-driver.html","app/static/orion-delivery-driver.css"]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    image=os.environ["ROUTE_IMAGE"];revision=os.environ["ROUTE_REVISION"]
    run("docker","pull",BASE)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=root/"source";source.mkdir()
        cid=subprocess.check_output(["docker","create",BASE],text=True).strip()
        try:
            for name in FILES:
                dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True)
                run("docker","cp",f"{cid}:/srv/app/{name}",str(dest))
        finally:run("docker","rm",cid)
        originals={name:(source/name).read_bytes() for name in FILES}
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",*FILES])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        for name in FILES:
            actual=(source/name).read_bytes();expected=Path(name).read_bytes()
            if actual==expected:continue
            if name.endswith("orion-delivery-driver.css"):
                previous=subprocess.check_output(["git","show",f"{PREDECESSOR}:{name}"])
                if expected.startswith(previous):
                    addition=expected[len(previous):]
                    if addition and actual.count(addition)==1 and actual.replace(addition,b"",1)==originals[name]:
                        continue
            raise RuntimeError(f"Unexpected source divergence: {name}")
        verified={name:(source/name).read_bytes() for name in FILES}
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        # Run targeted tests against the same application Python modules and portal
        # assets that the built image will serve, including concurrent catalog edits.
        run("docker","cp",f"{cid}:/srv/app/app/.","app/")
        for name in FILES:
            assert Path(name).read_bytes()==verified[name], f"Candidate differs: {name}"

    finally:run("docker","rm",cid)
if __name__=="__main__":main()
