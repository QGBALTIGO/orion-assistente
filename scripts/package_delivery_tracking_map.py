"""Overlay on the exact currently deployed release, preserving unrelated modules."""
from pathlib import Path
import os,subprocess,tempfile,shutil
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:3350efedc5f22aa8320127a00a022627c085d29320c57193405162d3aeb94f65"
PREDECESSOR="2ead886526e546ba47755aa4ae1e5e239814194d"
FILES=["app/delivery_driver.py","app/static/orion-delivery-driver.html","app/static/orion-delivery-driver.js","app/delivery_api.py","app/delivery_driver_api.py","app/delivery_storefront.py","app/static/orion-delivery-logistics.js","app/static/orion-delivery-dashboard.css","app/static/orion-delivery-orders.js","app/static/orion-delivery-store.js","app/static/orion-delivery-store.html"]
NEW=["app/delivery_live_events.py","app/delivery_tracking.py","app/static/orion-delivery-tracking.html","app/static/orion-delivery-tracking.js","app/static/orion-delivery-tracking.css"]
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
        originals={name:(source/name).read_bytes() for name in FILES}
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",*FILES])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        for name in FILES:
            actual=(source/name).read_bytes()
            expected=Path(name).read_bytes()
            if actual==expected:continue
            # CSS has a concurrent release containing unrelated styling.
            # Verify that this overlay ONLY adds the reviewed suffix, preserving
            # every byte from the current production image.
            if name=="app/static/orion-delivery-dashboard.css":
                prior=subprocess.check_output(["git","show",f"{PREDECESSOR}:{name}"])
                if expected.startswith(prior):
                    addition=expected[len(prior):]
                    if addition and actual.count(addition)==1 and actual.replace(addition,b"",1)==originals[name]:
                        print(f"Preserved concurrent styles in {name}")
                        continue
            raise RuntimeError(f"Unexpected source divergence: {name}")
        for name in NEW:
            dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(name,dest)
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        for name in FILES+NEW:run("docker","cp",f"{cid}:/srv/app/{name}",name)
    finally:run("docker","rm",cid)
if __name__=="__main__":main()
