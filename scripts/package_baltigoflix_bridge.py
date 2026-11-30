"""Package only the reviewed subscription ingress fix over the live bridge image."""
import argparse
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

from package_delivery_dialogue_candidate import git, read_image, sha

REPOSITORY = "ghcr.io/qgbaltigo/orion-assistente-qr-bridge"
LIVE = REPOSITORY + "@sha256:2838d46061c1988a84e3d5f6041e7f2a0f614a945df21ca70b98eaaf1c5ccc70"
LIVE_REVISION = "383001ea7b42f05e23cea393e238539f2f44cd10"
PR_BASE = "7e6c030e4a541024d08b887e23f3322d6cf37ecb"
PR_HEAD = "9e2d3350e333c687bd96a548efa1d895aeff3103"
RUNTIME = "src/device-runtime.mjs"
LIVE_RUNTIME_SHA = "4d78164dfc7a8e9a4aa7faf59d99984f161a94205abb01a796d24a8bbec29925"
PATCHED_RUNTIME_SHA = "816ba49dfb1208be1332493957b7ddc595c64872f329641a9c55d508e6b19bab"
RUNTIME_TEST = "qr-bridge/test/device-runtime.test.mjs"
PACKAGE_FILES = ("package.json", "package-lock.json")
LIVE_PACKAGE_SHA = "e126c3080ebabb45bb2c5e777d930e5dbff8a1b1d4e8f56fa61c86e6a6b19e36"
RELEASE_FILES = {
    ".github/workflows/baltigoflix-bridge-release.yml",
    "scripts/package_baltigoflix_bridge.py",
}


def inspect(image):
    result = json.loads(subprocess.check_output(["docker", "image", "inspect", image]))[0]
    if (result["Os"], result["Architecture"]) != ("linux", "amd64"):
        raise ValueError("Expected a Linux amd64 bridge")
    return result


def apply_reviewed_patch(live, scratch):
    if sha(live) != LIVE_RUNTIME_SHA:
        raise ValueError("The deployed runtime bytes differ from the reviewed bridge")
    source = f"qr-bridge/{RUNTIME}"
    patch = git("diff", "--no-ext-diff", "--binary", PR_BASE, PR_HEAD, "--", source)
    path = scratch / source
    path.parent.mkdir(parents=True)
    path.write_bytes(live)
    # Keep the live Linux file's LF bytes even when the local Git defaults to CRLF.
    apply = ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "apply", "--whitespace=error"]
    subprocess.run([*apply, "--check", "-"], cwd=scratch, input=patch, check=True)
    subprocess.run([*apply, "-"], cwd=scratch, input=patch, check=True)
    candidate = path.read_bytes()
    if sha(candidate) != PATCHED_RUNTIME_SHA or candidate.count(b"archiveObsoleteScope") != 2:
        raise ValueError("The exact patch must retain the live archiveObsoleteScope integration")
    return candidate


def verify_source(revision):
    original_paths = {f"qr-bridge/{RUNTIME}", RUNTIME_TEST}
    if git("rev-parse", f"{PR_HEAD}^").decode().strip() != PR_BASE:
        raise ValueError("Unexpected parent in the reviewed PR")
    changed = git("diff", "--name-only", PR_BASE, PR_HEAD).decode().splitlines()
    if set(changed) != original_paths:
        raise ValueError("The reviewed PR needs to change exactly the runtime file and its test")
    subprocess.run(["git", "merge-base", "--is-ancestor", PR_HEAD, revision], check=True)
    added = git("diff", "--name-only", PR_HEAD, revision).decode().splitlines()
    if set(added) != RELEASE_FILES:
        raise ValueError("This release may add only the bridge packaging and CI files")


def verify_file_layer(tag, context, candidate):
    exported = context / "bridge.tar"
    subprocess.run(["docker", "image", "save", "--output", str(exported), tag], check=True)
    destination = "srv/qr/" + RUNTIME
    allowed_dirs = {"", ".", "srv", "srv/qr", "srv/qr/src"}
    with tarfile.open(exported) as image:
        manifest, = json.load(image.extractfile("manifest.json"))
        with tarfile.open(fileobj=image.extractfile(manifest["Layers"][-1]), mode="r:*") as layer:
            entries = layer.getmembers()
            files = [entry for entry in entries if entry.isfile()]
            if len(files) != 1 or files[0].name.removeprefix("./") != destination:
                raise ValueError("The OCI overlay contains files outside the approved runtime path")
            if any(not entry.isfile() and not (entry.isdir() and
                    entry.name.removeprefix("./").rstrip("/") in allowed_dirs) for entry in entries):
                raise ValueError("Unexpected OCI overlay metadata")
            if layer.extractfile(files[0]).read() != candidate:
                raise ValueError("The OCI overlay bytes differ from the reviewed patch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    revision = git("rev-parse", "HEAD").decode().strip()
    verify_source(revision)
    if args.tag != f"{REPOSITORY}:baltigoflix-ingress-{revision}":
        raise ValueError("Use the candidate-only tag for the checked-out revision")
    subprocess.run(["docker", "pull", "--platform", "linux/amd64", LIVE], check=True)
    base = inspect(LIVE)
    config = base["Config"]
    if config["WorkingDir"] != "/srv/qr" or config["Labels"].get("org.opencontainers.image.revision") != LIVE_REVISION:
        raise ValueError("Unexpected deployed bridge runtime")
    files = read_image("bridge", LIVE, [RUNTIME, *PACKAGE_FILES])
    if files["package-lock.json"] != git("cat-file", "blob", f"{PR_HEAD}:qr-bridge/package-lock.json"):
        raise ValueError("The live bridge dependency lock differs from the reviewed tests")
    if sha(files["package.json"]) != LIVE_PACKAGE_SHA:
        raise ValueError("The package manifest must retain the deployed runtime scripts")

    with tempfile.TemporaryDirectory(prefix="orion-baltigo-bridge-") as temp:
        root = Path(temp)
        candidate = apply_reviewed_patch(files[RUNTIME], root / "patch")
        context = root / "build"
        context.mkdir()
        (context / "device-runtime.mjs").write_bytes(candidate)
        (context / "Dockerfile").write_text(
            f"FROM {LIVE}\nCOPY device-runtime.mjs /srv/qr/{RUNTIME}\n"
            f'LABEL org.opencontainers.image.revision="{revision}" '
            f'org.opencontainers.image.base.name="{LIVE}"\n',
            encoding="utf8",
        )
        subprocess.run(["docker", "build", "--platform", "linux/amd64", "--tag", args.tag, str(context)], check=True)
        packaged = inspect(args.tag)
        expected = {**config, "Labels": {**config["Labels"], "org.opencontainers.image.revision": revision,
                                        "org.opencontainers.image.base.name": LIVE}}
        if packaged["Config"] != expected:
            raise ValueError("The overlay changed the deployed bridge runtime configuration")
        layers = packaged["RootFS"]["Layers"]
        if layers[:-1] != base["RootFS"]["Layers"]:
            raise ValueError("The overlay is not a single layer on the deployed bridge")
        verify_file_layer(args.tag, root, candidate)
        if read_image("bridge", args.tag, [RUNTIME, *PACKAGE_FILES]) != {**files, RUNTIME: candidate}:
            raise ValueError("Packaged runtime or dependencies differ from the verified inputs")

    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps({
        "base_image": LIVE,
        "base_revision": LIVE_REVISION,
        "pr_sha": PR_HEAD,
        "release_revision": revision,
        "runtime_file": RUNTIME,
        "runtime_before_sha256": LIVE_RUNTIME_SHA,
        "runtime_after_sha256": PATCHED_RUNTIME_SHA,
        "config_digest": packaged["Id"],
    }, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
