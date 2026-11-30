"""Package the WhatsApp dialogue update over the exact serving Orion API."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from package_delivery_dialogue_candidate import config, git, read_image, sha
from package_delivery_fiscal_candidate import APP_DIR, BASE_LABEL, REVISION_LABEL, verified_image

BASE = "ghcr.io/qgbaltigo/orion-assistente-api@sha256:907b24a73774f7843f77fe8f9262cd5b8134a10b45e861ce9cb4b2a4a9d0130c"
BASE_REVISION = "383001ea7b42f05e23cea393e238539f2f44cd10"
SOURCE = "app/delivery_whatsapp.py"


def reviewed_source(revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Use an immutable revision")
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE_REVISION, revision], check=True)
    dependencies = ("app", "alembic", "alembic.ini", "qr-bridge", "landing", "ops", "deploy", "infra",
                    "Dockerfile", "pyproject.toml", "requirements.lock")
    changed = git("diff", "--name-only", BASE_REVISION, revision, "--", *dependencies).decode().splitlines()
    if changed != [SOURCE]:
        raise ValueError(f"Unexpected runtime delta: {changed}")
    return git("cat-file", "blob", f"{BASE_REVISION}:{SOURCE}"), git("cat-file", "blob", f"{revision}:{SOURCE}")


def build(revision, tag, manifest, before, source):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", tag):
        raise ValueError("Use a local Docker tag")
    settings = verified_image(BASE, BASE_REVISION)
    if read_image("api", BASE, [SOURCE]) != {SOURCE: before}:
        raise ValueError("Serving API source differs from the reviewed base")
    with tempfile.TemporaryDirectory(prefix="orion-wa-quality-") as directory:
        path = Path(directory)
        (path / "dialogue.py").write_bytes(source)
        dockerfile = (
            f"FROM {BASE}\nCOPY --chmod=0644 dialogue.py {APP_DIR}/{SOURCE}\n"
            f'LABEL {REVISION_LABEL}="{revision}" {BASE_LABEL}="{BASE}"\n'
        )
        (path / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        subprocess.run(["docker", "build", "--platform", "linux/amd64", "--tag", tag, str(path)], check=True)
    settings["Labels"] = {**settings["Labels"], REVISION_LABEL: revision, BASE_LABEL: BASE}
    if config(tag) != settings or read_image("api", tag, [SOURCE]) != {SOURCE: source}:
        raise ValueError("Packaged API differs from the approved source or runtime configuration")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(
        {"service": "api", "base_image": BASE, "base_ref": BASE_REVISION, "revision": revision,
         "files": {SOURCE: {"live_before": sha(before), "live_after": sha(source)}}}, indent=2
    ) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tag")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    before, source = reviewed_source(args.revision)
    if args.plan:
        print(json.dumps({"base_image": BASE, "path": SOURCE, "before": sha(before), "after": sha(source)}))
        return
    if args.tag is None or args.manifest is None:
        parser.error("--tag and --manifest are required for a build")
    build(args.revision, args.tag, args.manifest, before, source)


if __name__ == "__main__":
    main()
