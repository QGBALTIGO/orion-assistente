"""Build reviewed overlays on immutable production images, never replace unrelated source."""
import os, subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
A=("app/subscription_devices.py","app/static/orion-subscription-devices.js","app/static/orion-suite.js")
B=("ingress-journal.mjs","device-runtime.mjs","ingress-health.mjs","channel-manager.mjs")
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def output(*args):return subprocess.check_output(args)
def package(base,image,files,ref,root,label):
    run("docker","pull",base)
    cid=output("docker","create",base).decode().strip()
    with TemporaryDirectory() as d:
        temp=Path(d);stage=Path("release-"+label);stage.mkdir(exist_ok=True)
        try:
            for repo_path,live_path in files:
                live=temp/"live";old=temp/"old";new=Path(repo_path)
                if live.exists():live.unlink()
                run("docker","cp",cid+":"+root+"/"+live_path,str(live))
                old.write_bytes(output("git","show",ref+":"+repo_path))
                out=stage/"source"/live_path;out.parent.mkdir(parents=True,exist_ok=True)
                if live.read_bytes()==old.read_bytes():out.write_bytes(new.read_bytes())
                else:
                    # Preserve earlier non-overlapping production hotfixes.
                    merge=subprocess.run(["git","merge-file","-p",str(live),str(old),str(new)],capture_output=True)
                    if merge.returncode:raise RuntimeError("Production conflict: "+repo_path)
                    out.write_bytes(merge.stdout)
                print("Qualified "+repo_path,flush=True)
        finally:run("docker","rm",cid)
        (stage/"Dockerfile").write_text(f'FROM {base}\nCOPY source/ {root}/\nLABEL org.opencontainers.image.revision="{os.environ["GITHUB_SHA"]}"\n')
        run("docker","build","--platform","linux/amd64","-t",image,str(stage))
        cid=output("docker","create",image).decode().strip()
        try:
            if label=="api":run("docker","cp",cid+":"+root+"/app/static/.","app/static/")
        finally:run("docker","rm",cid)
package(os.environ["API_BASE"],os.environ["API_IMAGE"],[(p,p) for p in A],os.environ["API_BEFORE"],"/srv/app","api")
package(os.environ["BRIDGE_BASE"],os.environ["BRIDGE_IMAGE"],[("qr-bridge/src/"+p,"src/"+p) for p in B],os.environ["BRIDGE_BEFORE"],"/srv/qr","bridge")
