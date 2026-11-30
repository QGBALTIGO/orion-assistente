"""Package the reviewed ingress evidence files over the serving API image."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from package_delivery_dialogue_candidate import config, git, merged_source, read_image, sha
from package_delivery_fiscal_candidate import APP_DIR, BASE_LABEL, REVISION_LABEL, verified_image


REPOSITORY = "ghcr.io/qgbaltigo/orion-assistente-api"
BASE = REPOSITORY + "@sha256:537dad1e733a35095140a99276467feafd08d9c88d26de59d40d3da4b8274f0f"
BASE_REF = "7e6c030e4a541024d08b887e23f3322d6cf37ecb"
RUNTIME_FILES = {
    "app/qr_ingress_review.py",
    "app/static/orion-ingress-review.js",
}
TEST_AND_RELEASE_FILES = {
    "tests/unit/test_qr_ingress_review.py",
    "tests/integration/test_qr_ingress_review_postgres.py",
    "tests/integration/test_subscription_devices_postgres.py",
    "qr-bridge/test/ingress-review-panel.test.mjs",
    "scripts/package_baltigoflix_evidence_api.py",
    ".github/workflows/baltigoflix-evidence-api.yml",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    revision = git("rev-parse", "HEAD").decode().strip()
    if args.tag != f"{REPOSITORY}:baltigoflix-evidence-{revision}":
        parser.error("use the candidate tag for the current revision")
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE_REF, revision], check=True)
    changed = set(git("diff", "--name-only", BASE_REF, revision).decode().splitlines())
    if not RUNTIME_FILES <= changed <= RUNTIME_FILES | TEST_AND_RELEASE_FILES:
        raise ValueError("The source delta is outside the reviewed evidence release")

    expected_config = verified_image(BASE, BASE_REF)
    paths = sorted(RUNTIME_FILES)
    live = read_image("api", BASE, paths)
    parent = {path: git("cat-file", "blob", f"{BASE_REF}:{path}") for path in paths}
    reviewed = {path: git("cat-file", "blob", f"{revision}:{path}") for path in paths}
    expected_config["Labels"] = {
        **expected_config["Labels"], REVISION_LABEL: revision, BASE_LABEL: BASE,
    }
    desired = {}
    with tempfile.TemporaryDirectory(prefix="orion-evidence-api-") as tmp:
        scratch = Path(tmp)
        context = scratch / "image"
        context.mkdir()
        dockerfile = [f"FROM {BASE}"]
        for index, path in enumerate(paths):
            desired[path] = merged_source(path, live[path], parent[path], reviewed[path], scratch)
            source = f"overlay-{index}"
            (context / source).write_bytes(desired[path])
            dockerfile.append(f"COPY --chmod=0644 {source} {APP_DIR}/{path}")
        dockerfile.append(f'LABEL {REVISION_LABEL}="{revision}" {BASE_LABEL}="{BASE}"')
        (context / "Dockerfile").write_text("\n".join(dockerfile) + "\n", encoding="utf-8")
        subprocess.run(
            ["docker", "build", "--platform", "linux/amd64", "--tag", args.tag, str(context)],
            check=True,
        )
    if config(args.tag) != expected_config or read_image("api", args.tag, paths) != desired:
        raise ValueError("Final API configuration or evidence files differ from the verified inputs")
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps({
        "service": "api", "base_image": BASE, "base_ref": BASE_REF, "revision": revision,
        "files": {path: {"live_before": sha(live[path]), "live_after": sha(desired[path])} for path in paths},
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
