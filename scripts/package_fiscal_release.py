"""Layer only this release's changes onto the exact serving Orion image."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile

BASE = "ghcr.io/qgbaltigo/orion-assistente-api@sha256:d4f14e315c4a34a49816d36b448b12f5f328c62cf81c15aff2240f8adceb9800"
PREDECESSOR = "80a8bc6c73658c514dcc0f531110cee0d4404d23"
SHARED = [
    "alembic.ini",
    "app/main.py",
    "app/plan_permissions.py",
    "app/workspace_policy.py",
    "app/static/panel.html",
    "app/static/orion-suite.js",
    "app/static/orion-delivery-dashboard.css",
    "app/static/orion-delivery-orders.js",
    "app/static/orion-delivery-catalog.js",
]


def cmd(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def main():
    image = os.environ["FISCAL_IMAGE"]
    revision = os.environ["FISCAL_REVISION"]
    cmd("docker", "pull", BASE)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        tree = root / "source"
        tree.mkdir()
        container = cmd("docker", "create", BASE, capture_output=True, text=True).stdout.strip()
        try:
            for name in SHARED:
                (tree / name).parent.mkdir(parents=True, exist_ok=True)
                cmd("docker", "cp", container + ":/srv/app/" + name, str(tree / name))
        finally:
            cmd("docker", "rm", container)
        patch = cmd(
            "git", "diff", "--no-ext-diff", PREDECESSOR, revision, "--", *SHARED, capture_output=True
        ).stdout
        # git apply reads only the targeted hunks and refuses divergent context.
        if patch:
            cmd("git", "apply", "--check", "-", cwd=tree, input=patch)
            cmd("git", "apply", "-", cwd=tree, input=patch)
        for name in (
            "app/fiscal",
            "app/static/orion-fiscal.js",
            "scripts/fiscal_migrations.py",
            "scripts/fiscal_homologacao.py",
            "scripts/fiscal_rtc_simular.py",
        ):
            source = Path(name)
            target = tree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copy2(source, target)
        (root / "Dockerfile").write_text(f"""FROM {BASE}
USER root
RUN pip install --no-cache-dir --only-binary=:all: lxml==6.1.1 BrazilFiscalReport==1.4.0 fonttools==4.69.1 fpdf2==2.9.0 phonenumbers==9.0.44 python-barcode==0.16.1 && python -m pip check
COPY source/ /srv/app/
LABEL org.opencontainers.image.revision="{revision}"
USER appuser
""")
        cmd("docker", "build", "--platform", "linux/amd64", "-t", image, str(root))
    cmd(
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "python",
        image,
        "-c",
        "from app.main import app; from app.fiscal.xml import query_xml; "
        "assert '/api/v1/tenants/{tenant_id}/delivery/fiscal/setup' in app.openapi()['paths']; "
        "assert all(query_xml(m,'2') for m in ('55','65','57','58'))",
    )


if __name__ == "__main__":
    main()
