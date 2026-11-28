# Immutable inventory-only overlay on the current production API.
FROM ghcr.io/qgbaltigo/orion-assistente-api@sha256:5dc0124234f01c64cd707a4cd2e6878cd827c778b4eea1cb4741451394a2a121 AS candidate
WORKDIR /srv/app
COPY deploy/inventory-baseline.sha256 /tmp/inventory-baseline.sha256
RUN sha256sum -c /tmp/inventory-baseline.sha256
COPY app/delivery_api.py app/delivery_catalog.py /srv/app/app/
COPY app/static/orion-delivery-catalog.js app/static/orion-delivery-editor.css app/static/orion-delivery-editor.js /srv/app/app/static/
COPY deploy/inventory-candidate.sha256 /tmp/inventory-candidate.sha256
RUN sha256sum -c /tmp/inventory-candidate.sha256 && python -B -c 'from app.delivery_api import router; assert any(r.path.endswith("/availability") and "PATCH" in r.methods for r in router.routes)'

# Only this disposable build stage contains a test database and test packages.
FROM candidate AS qualification
USER root
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-16 redis-server && rm -rf /var/lib/apt/lists/*
COPY tests/ /srv/app/tests/
COPY infra/postgres/init/001-roles.sql /tmp/inventory-test-roles.sql
COPY scripts/qualify_inventory_overlay.sh /tmp/qualify_inventory_overlay.sh
RUN --network=none env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp LANG=C.UTF-8 /bin/sh /tmp/qualify_inventory_overlay.sh

# This COPY is a dependency on successful qualification; no database or test
# environment is copied into the final image. Inherit the production start user.
FROM candidate AS release
COPY --from=qualification /tmp/orion-inventory-qualified /tmp/orion-inventory-qualified
LABEL org.opencontainers.image.revision="0542d46f53cf8fbfae0b1e2153bd4cde9ff596f0"
USER appuser
