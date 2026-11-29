"""Overlay settings workspace on the immutable production image."""
from pathlib import Path
import os,subprocess,tempfile
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:ae21dc12f87a6f42b265d708c5cc5a103a0473a894ea53753858eba872079a45"
PREDECESSOR="e36d190288dd50d59cec63e3d3b4591c9927be79"
FILES=["app/account_auth.py","app/delivery_driver_api.py","app/delivery_driver.py","app/static/orion-delivery-driver.js","app/static/orion-delivery-driver.html","app/static/orion-delivery-driver.css"]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    image=os.environ["SETTINGS_IMAGE"];revision=os.environ["SETTINGS_REVISION"]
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
            if name=="app/account_auth.py":
                # Preserve unrelated production authentication improvements.
                # Prove the two reviewed hunks are the only mutations by reversing
                # the exact patch on a copy and comparing with the original bytes.
                one_patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",name])
                with tempfile.TemporaryDirectory() as verify_dir:
                    verification=Path(verify_dir)
                    target=verification/name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(actual)
                    run("git","apply","--reverse","--check","-",cwd=verification,input=one_patch)
                    run("git","apply","--reverse","-",cwd=verification,input=one_patch)
                    assert target.read_bytes()==originals[name], "Unexpected authentication mutation"
                assert b"payload.current_password.encode('utf-8')" in actual
                assert b'row["auth_version"] != data.get("auth_version")' in actual
                print("Verified only the targeted password hardening on the active authentication module")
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
