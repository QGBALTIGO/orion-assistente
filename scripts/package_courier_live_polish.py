"""Publish only the reviewed directory polish on the exact current release."""
from pathlib import Path
import os,subprocess,tempfile
BASE="ghcr.io/qgbaltigo/orion-assistente-api@sha256:20253fb7361d688162d5667fd255d8a4fe22ff82bd591de7a75e0fa420b2ffd4"
PREDECESSOR="7639e82e14386c09906f3c2f8326e54df1830bb0"
JS="app/static/orion-delivery-logistics.js"
CSS="app/static/orion-delivery-dashboard.css"
FILES=[JS,CSS]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    image=os.environ["POLISH_IMAGE"];revision=os.environ["POLISH_REVISION"]
    run("docker","pull",BASE)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);source=root/"source";source.mkdir()
        cid=subprocess.check_output(["docker","create",BASE],text=True).strip()
        try:
            for name in FILES:
                dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True)
                run("docker","cp",f"{cid}:/srv/app/{name}",str(dest))
        finally:run("docker","rm",cid)
        patch=subprocess.check_output(["git","diff","--no-ext-diff",PREDECESSOR,revision,"--",JS])
        run("git","apply","--check","-",cwd=source,input=patch)
        run("git","apply","-",cwd=source,input=patch)
        assert (source/JS).read_bytes()==Path(JS).read_bytes(),"Unexpected JS divergence"
        before=subprocess.check_output(["git","show",f"{PREDECESSOR}:{CSS}"])
        after=Path(CSS).read_bytes()
        assert after.startswith(before),"CSS polish must be additive"
        extra=after[len(before):]
        assert extra and b"Courier directory: compact Orion" in extra
        live=(source/CSS).read_bytes()
        assert b".od-live-map" in live and extra not in live
        (source/CSS).write_bytes(live+extra)
        assert (source/CSS).read_bytes()==live+extra
        (root/"Dockerfile").write_text(f'FROM {BASE}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{revision}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(root))
    cid=subprocess.check_output(["docker","create",image],text=True).strip()
    try:
        for name in FILES:run("docker","cp",f"{cid}:/srv/app/{name}",name)
    finally:run("docker","rm",cid)
if __name__=="__main__":main()
