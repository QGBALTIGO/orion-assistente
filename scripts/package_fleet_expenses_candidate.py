"""Qualify the fleet overlay on the exact API image used in production."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from package_delivery_dialogue_candidate import config, git, merged_source, read_image, sha
from package_delivery_fiscal_candidate import APP_DIR, BASE_LABEL, REVISION_LABEL, verified_image


REPOSITORY = "ghcr.io/qgbaltigo/orion-assistente-api"
BASE = REPOSITORY + "@sha256:e8718cfa8000ffa21cfd6b872858f48cbad0ef68bc175284d5acd5c618bddd74"
BASE_REF = "c5f244f64d7a1bf9285276cfda872711fc6d2539"
RUNTIME = {
    "app/fleet_expenses.py",
    "app/management_schemas.py",
    "app/static/orion-delivery-dashboard.css",
    "app/static/orion-fleet-expenses.js",
    "app/static/orion-suite.js",
}
QUALIFICATION = {
    "tests/integration/test_fleet_expenses_browser_postgres.py",
    "scripts/package_fleet_expenses_candidate.py",
    ".github/workflows/fleet-expenses.yml",
}


def build(tag, manifest):
    revision = git("rev-parse", "HEAD").decode().strip()
    if tag != f"{REPOSITORY}:controle-frota-{revision}":
        raise ValueError("Use the candidate tag for this revision")
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE_REF, revision], check=True)
    statuses = {
        path: status for status, path in (line.split("\t") for line in git(
            "diff", "--no-renames", "--name-status", BASE_REF, revision,
        ).decode().splitlines())
    }
    if not RUNTIME <= statuses.keys() <= RUNTIME | QUALIFICATION or set(statuses.values()) - {"A", "M"}:
        raise ValueError("The source delta extends beyond the reviewed fleet release")

    expected = verified_image(BASE, BASE_REF)
    expected["Labels"] = {**expected["Labels"], REVISION_LABEL: revision, BASE_LABEL: BASE}
    paths = sorted(RUNTIME)
    live = read_image("api", BASE, paths)
    reviewed = {}
    with tempfile.TemporaryDirectory(prefix="orion-fleet-expenses-") as folder:
        context = Path(folder)
        for path in paths:
            before = git("cat-file", "blob", f"{BASE_REF}:{path}") if statuses[path] == "M" else None
            candidate = git("cat-file", "blob", f"{revision}:{path}")
            reviewed[path] = merged_source(path, live[path], before, candidate, context)
            dest = context / "overlay" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(reviewed[path])
            dest.chmod(0o644)
        dockerfile = [
            f"FROM {BASE}",
            f"COPY overlay/ {APP_DIR}/",
            f'LABEL {REVISION_LABEL}="{revision}" {BASE_LABEL}="{BASE}"',
        ]
        (context / "Dockerfile").write_text("\n".join(dockerfile) + "\n", encoding="utf-8")
        subprocess.run(["docker", "build", "--platform", "linux/amd64", "--tag", tag, str(context)], check=True)
    if config(tag) != expected or read_image("api", tag, paths) != reviewed:
        raise ValueError("The candidate differs from the verified API config or reviewed files")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "service": "api", "base_image": BASE, "base_ref": BASE_REF, "revision": revision,
        "files": {path: {"before": sha(live[path]), "after": sha(reviewed[path])} for path in paths},
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    build(args.tag, args.manifest)
