"""Overlay only the reviewed Delivery changes on the exact running image."""
import os
from pathlib import Path
import subprocess

paths = (
    "app/subscription_devices.py",
    "app/static/orion-subscription-devices.js",
    "app/static/orion-suite.js",
    "app/static/orion-subscription-devices.css",
)
mergeable = {"app/subscription_devices.py", "app/static/orion-suite.js"}
root = Path("release-overlay")
root.mkdir(exist_ok=True)
def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)
base, before, image = (os.environ[k] for k in ("BASE", "BEFORE", "IMAGE"))
run("docker", "pull", base)
cid = subprocess.check_output(["docker", "create", base], text=True).strip()
try:
    for f in paths:
        baseline, expected = root / "baseline", root / "expected"
        run("docker", "cp", f"{cid}:/srv/app/{f}", str(baseline))
        expected.write_bytes(subprocess.check_output(["git", "show", f"{before}:{f}"]))
        desired = Path(f).read_bytes()
        out = root / "source" / f
        out.parent.mkdir(parents=True, exist_ok=True)
        if baseline.read_bytes() == expected.read_bytes():
            out.write_bytes(desired)
        elif f in mergeable:
            result = subprocess.run(["git", "merge-file", "-p", str(baseline), str(expected), f], capture_output=True)
            if result.returncode != 0:
                raise RuntimeError(f"Production conflict: {f}")
            out.write_bytes(result.stdout)
        else:
            raise RuntimeError(f"Production baseline differs: {f}")
        print(f"Qualified overlay: {f}", flush=True)
finally:
    run("docker", "rm", cid)
(root / "Dockerfile").write_text(f'FROM {base}\nCOPY source/ /srv/app/\nLABEL org.opencontainers.image.revision="{os.environ["GITHUB_SHA"]}"\n')
run("docker", "build", "--platform", "linux/amd64", "-t", image, str(root))
run("docker", "run", "--rm", "--network", "none", "--entrypoint", "python", image, "-B", "-c",
    "from app.subscription_devices import DELIVERY_EVIDENCE_TIMEOUT; assert DELIVERY_EVIDENCE_TIMEOUT == 10.0")
cid = subprocess.check_output(["docker", "create", image], text=True).strip()
try:
    run("docker", "cp", f"{cid}:/srv/app/app/static/.", "app/static/")
    for f in paths:
        if "/static/" in f:
            assert Path(f).read_bytes() == (root / "source" / f).read_bytes(), f
finally:
    run("docker", "rm", cid)
