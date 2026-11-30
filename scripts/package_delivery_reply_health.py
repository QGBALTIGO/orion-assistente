"""Build a small overlay against a named immutable production image."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

SERVICES = {
    "cooking_gas": ("/srv/app/", "", [
        "app/delivery_product_text.py", "app/delivery_storefront.py", "app/delivery_whatsapp.py",
        "app/delivery_whatsapp_catalog.py", "app/static/orion-delivery-store-admin.js",
        "app/static/orion-delivery-store.js", "scripts/qualify_delivery_test_store.py",
    ]),
    "api": ("/srv/app/", "", [
        "app/subscription_devices.py",
        "app/static/orion-subscription-devices.js",
        "app/static/orion-subscription-devices.css",
        "app/static/orion-suite.js",
    ]),
    "catalog": ("/srv/app/", "", [
        "app/delivery_catalog.py", "app/delivery_storefront.py", "app/delivery_whatsapp.py",
        "app/delivery_whatsapp_catalog.py", "app/delivery_product_text.py", "app/subscription_devices.py",
        "app/static/orion-delivery-catalog.js", "app/static/orion-delivery-editor.js",
        "app/static/orion-suite.js",
    ]),
    "stock": ("/srv/app/", "", [
        "app/inventory_availability.py", "app/commercial_service.py", "app/delivery_catalog.py",
        "app/delivery_purchasing.py", "app/delivery_reports_ops.py", "app/delivery_storefront.py",
        "app/delivery_whatsapp.py", "app/delivery_whatsapp_catalog.py", "app/qr_commerce_store.py",
        "app/static/orion-delivery-catalog.js", "scripts/qualify_delivery_test_store.py",
    ]),
    "bridge": ("/srv/qr/", "qr-bridge/", [
        "src/channel-session.mjs", "src/inbound-recipient.mjs",
        "src/outbound-health.mjs", "src/pilot-recipient.mjs",
        "scripts/patch-baileys-self-lid.mjs",
    ]),
}


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def build():
    kind, base, before, image, revision = (os.environ[key] for key in
        ("SERVICE", "BASE", "BEFORE", "IMAGE", "GITHUB_SHA"))
    directory, prefix, paths = SERVICES[kind]
    if not re.fullmatch(r"ghcr\.io/qgbaltigo/orion-assistente-[\w-]+@sha256:[0-9a-f]{64}", base):
        raise ValueError("Expected the production image digest")
    run("docker", "pull", base)
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "source"
        cid = subprocess.check_output(["docker", "create", base], text=True).strip()
        try:
            for name in paths:
                tracked = prefix + name
                destination = source / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                previous = subprocess.run(["git", "show", f"{before}:{tracked}"], capture_output=True)
                if previous.returncode:
                    # New source paths must truly be absent in the running image.
                    run("docker", "run", "--rm", "--network", "none", "--entrypoint", "sh", base,
                        "-ec", 'test ! -e "$1"', "check-new-path", directory+name)
                    destination.write_bytes(Path(tracked).read_bytes())
                    continue
                run("docker", "cp", f"{cid}:{directory}{name}", str(destination))
                current = destination.read_bytes()
                edited = Path(tracked).read_bytes()
                if current == previous.stdout:
                    destination.write_bytes(edited)
                else:
                    # Keep unrelated changes from a parallel release. Stop on any conflict.
                    ancestor = root / "original"
                    ancestor.write_bytes(previous.stdout)
                    merged = run("git", "merge-file", "-p", str(destination), str(ancestor), tracked, capture_output=True)
                    destination.write_bytes(merged.stdout)
        finally:
            run("docker", "rm", cid)
        dockerfile = [f"FROM {base}", f"COPY source/ {directory}"]
        if kind == "bridge":
            dockerfile.extend(["RUN node /srv/qr/scripts/patch-baileys-self-lid.mjs",
                               f"ENV ORION_WA_REPLY_REVISION={revision}"])
        dockerfile.extend([f'LABEL org.opencontainers.image.revision="{revision}"',
                           f'LABEL org.opencontainers.image.base.name="{base}"'])
        (root / "Dockerfile").write_text("\n".join(dockerfile)+"\n")
        run("docker", "build", "--platform", "linux/amd64", "-t", image, str(root))
        if kind in {"api", "catalog", "stock", "cooking_gas"}:
            cid = subprocess.check_output(["docker", "create", image], text=True).strip()
            try:
                run("docker", "cp", f"{cid}:/srv/app/app/static/.", "app/static/")
                for name in paths:
                    if name.startswith("app/static/") and Path(name).read_bytes() != (source/name).read_bytes():
                        raise ValueError(f"Unexpected packaged asset {name}")
            finally:
                run("docker", "rm", cid)


if __name__ == "__main__":
    build()
