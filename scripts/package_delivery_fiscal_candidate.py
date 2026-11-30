"""Combine the staged Fiscal image and the two approved Delivery changes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from package_delivery_dialogue_candidate import config, git, read_image, sha


API = "ghcr.io/qgbaltigo/orion-assistente-api@sha256:"
FISCAL = API + "2c760f3f1a6c14b77c62aff921cf0a9267e35dc3863103d7fbd928e14a692f88"
LIVE = API + "d4f14e315c4a34a49816d36b448b12f5f328c62cf81c15aff2240f8adceb9800"
DELIVERY = API + "39a3d48588c12a9a9d0c355f8b27da436a50e5a1a49683e7ee1a8e010e9476af"
FISCAL_REV = "35b709e9fcc311fc97701a63eb6da3d9853c8596"
LIVE_REV = "69e6c3952570a7a2773cc652c00a5475aa7d941e"
DELIVERY_REV = "c61320a81aafe91df2244595d06fa2ff8d627869"
REVIEWED_MERGE_TREE = "a0a06d807124aec514a6fc7ab9195f9bc33683c3"
APP_DIR = "/srv/app"
REVISION_LABEL = "org.opencontainers.image.revision"
BASE_LABEL = "org.opencontainers.image.base.name"
FILES = {
    "app/delivery_whatsapp.py": "42f77fad4090115c1c359b004d5623d6bb8e15912702b18688b3e3b6ef6092f9",
    "app/subscription_devices.py": "2e6cb1430a2a5f6ce50d2e84c6a9f09779e2b6af409323c1cdf1b5483054765f",
}
RUNTIME_PATHS = (
    "app", "qr-bridge", "alembic", "alembic.ini", "Dockerfile", "pyproject.toml",
    "requirements.lock", "landing", "scripts/fiscal_migrations.py",
)


def reviewed_sources(revision: str) -> dict[str, bytes]:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use a full immutable Git revision")
    for parent in (FISCAL_REV, DELIVERY_REV):
        subprocess.run(["git", "merge-base", "--is-ancestor", parent, revision], check=True)
    merged = git("merge-tree", "--write-tree", FISCAL_REV, DELIVERY_REV).decode().strip()
    if merged != REVIEWED_MERGE_TREE:
        raise ValueError("The pinned parents do not produce the reviewed merge tree")
    if git("diff", "--name-only", REVIEWED_MERGE_TREE, revision, "--", *RUNTIME_PATHS):
        raise ValueError("Combined revision contains unreviewed runtime changes")

    selected = {}
    for path, fingerprint in FILES.items():
        source = git("cat-file", "blob", f"{revision}:{path}")
        if sha(source) != fingerprint or source != git("cat-file", "blob", f"{DELIVERY_REV}:{path}"):
            raise ValueError(f"Unreviewed source bytes: {path}")
        selected[path] = source
    return selected


def verified_image(image: str, revision: str) -> dict:
    subprocess.run(["docker", "pull", "--platform", "linux/amd64", image], check=True)
    settings = config(image)
    if settings["WorkingDir"] != APP_DIR or settings["Labels"].get(REVISION_LABEL) != revision:
        raise ValueError(f"Unexpected API working directory or image revision: {image}")
    return settings


def build(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", args.tag):
        raise ValueError("Use a local Docker tag")
    source = reviewed_sources(args.revision)
    # The existing image reader starts a read-only container without networking.
    settings = verified_image(FISCAL, FISCAL_REV)
    verified_image(LIVE, LIVE_REV)
    verified_image(DELIVERY, DELIVERY_REV)
    paths = list(source)
    live = read_image("api", LIVE, paths)
    fiscal = read_image("api", FISCAL, paths)
    delivery = read_image("api", DELIVERY, paths)
    for path in paths:
        if live[path] != git("cat-file", "blob", f"{LIVE_REV}:{path}") or fiscal[path] != live[path]:
            raise ValueError(f"Staged Fiscal diverges from the reviewed live source: {path}")
        if delivery[path] != source[path] or delivery[path] == live[path]:
            raise ValueError(f"Qualified Delivery differs from the reviewed increment: {path}")

    expected_config = dict(settings)
    expected_config["Labels"] = {**settings["Labels"], REVISION_LABEL: args.revision, BASE_LABEL: FISCAL}
    with tempfile.TemporaryDirectory(prefix="orion-delivery-fiscal-") as temporary:
        context = Path(temporary)
        for path, data in source.items():
            target = context / "overlay" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        copies = "".join(f"COPY --chmod=0644 overlay/{path} {APP_DIR}/{path}\n" for path in paths)
        dockerfile = f'FROM {FISCAL}\n{copies}LABEL {REVISION_LABEL}="{args.revision}" {BASE_LABEL}="{FISCAL}"\n'
        (context / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        subprocess.run(
            ["docker", "build", "--platform", "linux/amd64", "--tag", args.tag, str(context)], check=True,
        )
    if config(args.tag) != expected_config:
        raise ValueError("Combined API did not preserve the staged Fiscal image configuration")
    packaged = read_image("api", args.tag, paths)
    if packaged != source:
        raise ValueError("Combined API source bytes differ from the approved Delivery increment")

    manifest = {
        "service": "api",
        "revision": args.revision,
        "reviewed_merge_tree": REVIEWED_MERGE_TREE,
        "base_image": FISCAL,
        "base_ref": FISCAL_REV,
        "live_image": LIVE,
        "live_ref": LIVE_REV,
        "delivery_image": DELIVERY,
        "delivery_ref": DELIVERY_REV,
        "files": {
            path: {
                "live": sha(live[path]),
                "staged": sha(fiscal[path]),
                "qualified_delivery": sha(delivery[path]),
                "packaged": sha(packaged[path]),
            }
            for path in paths
        },
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tag")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    if args.plan:
        source = reviewed_sources(args.revision)
        print(json.dumps({"base_image": FISCAL, "files": {p: sha(data) for p, data in source.items()}}, indent=2))
        return
    if args.tag is None or args.manifest is None:
        parser.error("--tag and --manifest are required for a build")
    build(args)


if __name__ == "__main__":
    main()
