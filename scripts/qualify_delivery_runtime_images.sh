#!/usr/bin/env bash
# Qualify the two already-built images against this GitHub Actions job's synthetic services.
set -euo pipefail

fail() { echo "Runtime qualification: $*" >&2; exit 1; }
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_OS:-} == Linux ]] || fail 'GitHub Actions Linux services required'
[[ ${GITHUB_SHA:-} =~ ^[0-9a-f]{40}$ ]] || fail 'Missing checkout SHA'
: "${GITHUB_WORKSPACE:?}" "${API_IMAGE:?}" "${BRIDGE_IMAGE:?}"
cd "$GITHUB_WORKSPACE"
[[ $(git rev-parse HEAD) == "$GITHUB_SHA" ]] || fail 'Checkout and workflow SHA differ'

# Never admit another database, a proxy DSN, another Redis index or operational credentials to this suite.
python - <<'PY'
import os

expected = {
    "APP_DATABASE_URL": "postgresql+asyncpg://app_runtime:ci-runtime-only@127.0.0.1:5432/barber_saas_e2e",
    "MIGRATION_DATABASE_URL": "postgresql+psycopg://app_migrator:ci-migrator-only@127.0.0.1:5432/barber_saas_e2e",
    "SUPPORT_DATABASE_URL": "postgresql+asyncpg://app_support:ci-support-only@127.0.0.1:5432/barber_saas_e2e",
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "SUPPORT_API_TOKEN": "synthetic-delivery-assistant-test-token-never-use-in-production",
    "REQUIRE_POSTGRES_TESTS": "1", "PANEL_EMAIL_ENABLED": "0", "PANEL_EMAIL_LIVE_SEND": "0",
}
for key, synthetic in expected.items():
    if os.environ.get(key) != synthetic:
        raise SystemExit("Unexpected CI setting for " + key)
PY

# Validate the actual published endpoints and shared service network before touching either service.
service_id() {
    local port=$1 image=$2 ids
    mapfile -t ids < <(docker ps -q --filter "publish=$port")
    [[ ${#ids[@]} == 1 ]] || fail "Expected a single service at port $port"
    [[ $(docker inspect -f '{{.Config.Image}}' "${ids[0]}") == "$image" ]] || fail "Unexpected service image for $port"
    [[ $(docker inspect -f '{{.State.Health.Status}}' "${ids[0]}") == healthy ]] || fail "Service $port is unhealthy"
    docker port "${ids[0]}" "$port/tcp" | grep -Eq "[:]${port}$" || fail "Unexpected port binding for $port"
    printf '%s\n' "${ids[0]}"
}
pg_service=$(service_id 5432 postgres:16)
redis_service=$(service_id 6379 redis:7-alpine)
network_ids() { docker inspect -f '{{range .NetworkSettings.Networks}}{{println .NetworkID}}{{end}}' "$1"; }
[[ -n $(comm -12 <(network_ids "$pg_service" | sort) <(network_ids "$redis_service" | sort)) ]] || fail 'Job services must share a Docker network'
[[ $(docker exec "$redis_service" redis-cli -n 15 ping) == PONG ]] || fail 'Cannot reach the test Redis'

test_deps="${RUNNER_TEMP:?}/orion-runtime-test-deps"
[[ -d $test_deps/reportlab && -d $test_deps/charset_normalizer ]] || fail 'Missing isolated PDF test dependencies'
# Reject code that could shadow Orion or Pytest through the test-only Python path.
python - "$test_deps" <<'PY'
import sys
from pathlib import Path
root = Path(sys.argv[1])
from importlib.metadata import distributions
expected = {"reportlab": "4.4.9", "charset-normalizer": "3.5.2"}
found = {d.metadata["Name"].lower().replace("_", "-"):d.version for d in distributions(path=[str(root)])}
if found != expected or root.is_symlink() or any((root/name).exists() for name in ("app","scripts","pytest","sitecustomize.py")) or list(root.glob("*.pth")):
    raise SystemExit("Unexpected distribution in the test-only dependency path")
PY
evidence="$GITHUB_WORKSPACE/artifacts/runtime"
mkdir -p "$evidence"
api=$(docker image inspect --format '{{.Id}}' "$API_IMAGE")
bridge=$(docker image inspect --format '{{.Id}}' "$BRIDGE_IMAGE")
[[ $api =~ ^sha256:[a-f0-9]{64}$ && $bridge =~ ^sha256:[a-f0-9]{64}$ && $api != "$bridge" ]] || fail 'Invalid candidate image IDs'
for image in "$api" "$bridge"; do
    [[ $(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image") == "$GITHUB_SHA" ]] || fail 'Image revision differs from checkout'
done
# Registry digests can be absent until push. These local image IDs identify exactly what Docker starts.
docker image inspect "$api" "$bridge" | python -c '
import json,sys
out=[]
for service, image in zip(("api","bridge"), json.load(sys.stdin), strict=True):
    out.append({"service":service, "local_image_config_digest":image["Id"],
                "revision":image["Config"]["Labels"]["org.opencontainers.image.revision"],
                "registry_manifests_present_before_push":image.get("RepoDigests") or []})
print(json.dumps(out, indent=2))
' > "$evidence/tested-images.json"

psql_ci=(docker exec -i -e PGPASSWORD=ci-postgres-only "$pg_service" psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U postgres -d barber_saas_e2e)
roles=$("${psql_ci[@]}" -Atc "SELECT count(*) FROM pg_roles WHERE rolname IN ('app_runtime','app_migrator','app_support')")
case "$roles" in
    0) "${psql_ci[@]}" -v db_name=barber_saas_e2e -v runtime_password=ci-runtime-only -v migrator_password=ci-migrator-only -v support_password=ci-support-only < infra/postgres/init/001-roles.sql >/dev/null ;;
    3) ;; # The caller can initialize this same ephemeral service before starting the script.
    *) fail 'Incomplete synthetic role bootstrap' ;;
esac

env_api=(-e APP_DATABASE_URL -e MIGRATION_DATABASE_URL -e SUPPORT_DATABASE_URL -e REDIS_URL -e SUPPORT_API_TOKEN
         -e REQUIRE_POSTGRES_TESTS -e PANEL_EMAIL_ENABLED -e PANEL_EMAIL_LIVE_SEND)
for migration in 'alembic 0119_delivery_invite_email' 'fiscal head' 'fleet head'; do
    read -r track revision <<<"$migration"
    docker run --rm --network host -e MIGRATION_DATABASE_URL --entrypoint python "$api" -m alembic -n "$track" upgrade "$revision"
    docker run --rm --network host -e MIGRATION_DATABASE_URL --entrypoint python "$api" -m alembic -n "$track" current > "$evidence/migration-$track.txt"
done

# Baileys and the runtime come from the immutable bridge image. Test fixtures supply an offline peer.
bridge_status=0
docker run --rm --network none --workdir /srv/qr \
    --mount "type=bind,source=$GITHUB_WORKSPACE/qr-bridge/test,target=/srv/qr/test,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/tests/fixtures,target=/srv/tests/fixtures,readonly" \
    --entrypoint node "$bridge" --test --test-reporter=tap test/delivery-input.test.mjs test/delivery-confirmation.test.mjs test/device-runtime.test.mjs test/chatbot-runtime.test.mjs \
    | tee "$evidence/bridge.tap" || bridge_status=$?
if [[ $bridge_status == 0 ]]; then
    grep -Eq '^# pass [1-9][0-9]*$' "$evidence/bridge.tap" && grep -Eq '^# fail 0$' "$evidence/bridge.tap" || bridge_status=1
fi

# The application source, installed Python packages and Node modules come exclusively from their final images.
runtime_container=''
cleanup() {
    if [[ -n $runtime_container ]]; then docker rm -f "$runtime_container" >/dev/null 2>&1 || true; fi
}
trap cleanup EXIT
suite=(
    tests/unit/test_delivery_receiving_dialogue.py tests/unit/test_delivery_cash_change.py
    tests/unit/test_delivery_cooking_gas.py tests/unit/test_delivery_exchange_cylinders.py
    tests/unit/test_delivery_voice_authority.py
    tests/unit/test_delivery_customer_requests.py tests/unit/test_delivery_inbound_media.py
    tests/unit/test_delivery_conversation_address.py tests/unit/test_delivery_address_lookup.py
    tests/unit/test_delivery_whatsapp_dialogue.py
    tests/integration/test_delivery_change_dialogue_postgres.py tests/integration/test_delivery_wa_stock_postgres.py
    tests/integration/test_delivery_conversation_address_postgres.py tests/integration/test_delivery_split_broker.py
    tests/integration/test_delivery_cart_edits_postgres.py tests/integration/test_delivery_customer_handoff_postgres.py
    tests/integration/test_delivery_whatsapp_schedule_postgres.py tests/integration/test_delivery_replay_broker.py
    'tests/integration/test_delivery_media_postgres.py::test_authenticated_delivery_media_permission_ocr_voice_and_durable_state[provider-contract]'
    tests/integration/test_delivery_orders_postgres.py::test_pos_accepts_household_lpg_and_water_as_a_single_counter_order
    tests/integration/test_delivery_orders_postgres.py::test_last_stock_cannot_be_reserved_twice_and_cancel_releases
    tests/integration/test_subscription_devices_postgres.py::test_delivery_whatsapp_connection_checkout_with_same_device_and_explicit_confirmation
    tests/integration/test_delivery_broker_resilience.py tests/integration/test_delivery_broker_recovery_matrix.py
    tests/integration/test_delivery_late_review_postgres.py
    tests/integration/test_delivery_broker_load.py tests/integration/test_delivery_conversation_simulation_postgres.py
    tests/integration/test_onboarding_subscription_niche_postgres.py
    tests/integration/test_booking.py::test_hold_confirmation_cancel_and_idempotency_http
    tests/integration/test_dental_reception_postgres.py::test_reception_operates_without_a_clinical_grant_and_keeps_patient_identity
    tests/unit/test_qr_barber_service_phrases.py tests/unit/test_dental_workspace_context.py
)
if [[ "${ORION_COMBINED_FISCAL:-}" == true ]]; then
    suite+=(
        tests/unit/test_fiscal_core.py tests/unit/test_fiscal_authorizer.py
        tests/unit/test_fiscal_sales_xml.py tests/unit/test_fiscal_events.py
        tests/unit/test_fiscal_rtc.py tests/integration/test_fiscal_postgres.py
    )
fi
runtime_container=$(docker create -i --network host --workdir /srv/app "${env_api[@]}" \
    -e ORION_DELIVERY_LOAD_CLIENTS=1,5,20,50,100,200,500 -e ORION_DELIVERY_LOAD_REPORT=/tmp/orion-test-evidence/load.json \
    -e ORION_DELIVERY_RECOVERY_REPORT=/tmp/orion-test-evidence/recovery.json -e ORION_SIMULATION_OUTPUT=/tmp/orion-test-evidence/simulation \
    -e ORION_DELIVERY_CASH_EVIDENCE_DIR=/tmp/orion-test-evidence/cash -e ORION_DELIVERY_ADDRESS_EVIDENCE_DIR=/tmp/orion-test-evidence/addresses \
    -e PYTHONPATH=/opt/orion-test-deps:/srv/app/tests --mount "type=bind,source=$test_deps,target=/opt/orion-test-deps,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/tests,target=/srv/app/tests,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/scripts/delivery_simulation_cases.py,target=/srv/app/scripts/delivery_simulation_cases.py,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/scripts/simulate_delivery_conversations.py,target=/srv/app/scripts/simulate_delivery_conversations.py,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/scripts/qualify_delivery_test_store.py,target=/srv/app/scripts/qualify_delivery_test_store.py,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/scripts/review_delivery_transcripts.py,target=/srv/app/scripts/review_delivery_transcripts.py,readonly" \
    --mount "type=bind,source=$GITHUB_WORKSPACE/scripts/evaluate_delivery_audio.py,target=/srv/app/scripts/evaluate_delivery_audio.py,readonly" \
    --entrypoint sh "$api" -se -- "${suite[@]}")
api_status=0
docker start -ai "$runtime_container" <<'API_TESTS' || api_status=$?
mkdir -p /tmp/orion-test-evidence
# Audit the runtime distributions first; the two added packages are exclusively used by synthetic PDF tests.
env -u PYTHONPATH python -m pip check
python - <<'PY'
from importlib.metadata import version
from pathlib import Path
import reportlab
assert version("reportlab") == "4.4.9" and version("charset-normalizer") == "3.5.2"
assert Path(reportlab.__file__).resolve().is_relative_to("/opt/orion-test-deps")
PY
ffmpeg -version >/dev/null
tesseract --list-langs 2>/dev/null | grep -qx por
python - <<'PY'
import json, socket, threading, time, urllib.request
import uvicorn
# Bind an ephemeral socket on loopback, then request the actual ASGI application over HTTP.
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config("app.main:app", log_level="warning"))
    worker = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 45
        while not server.started and worker.is_alive() and time.monotonic() < deadline:
            time.sleep(.1)
        if not server.started:
            raise SystemExit("The final API failed startup")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{sock.getsockname()[1]}/health", timeout=3) as reply:
            assert reply.status == 200 and json.load(reply)["status"] == "ok"
        print("API HTTP /health 200", flush=True)
    finally:
        server.should_exit = True
        worker.join(10)
PY
# Six scripted requests in each of two voices. Test the final image's actual decoder
# here; transcription accuracy with model weights is measured by the independent ASR jobs.
python - <<'PY'
import asyncio,json
from pathlib import Path
from scripts.evaluate_delivery_audio import REQUIRED, assess
from app.subscription_device_audio import _normalize_audio

async def main():
    rows = []
    for corpus in ("delivery", "delivery-piper"):
        for name in REQUIRED:
            source = Path("tests/fixtures/audio")/corpus/(name+".ogg")
            data = bytearray(source.read_bytes())
            normalized, duration = await _normalize_audio(data, "audio/ogg", 300)
            if not normalized.startswith(b"OggS") or not 0 < duration < 300:
                raise SystemExit("Invalid normalized QA recording")
            rows.append({"corpus":corpus, "case":name, "seconds":duration})
    assert assess("retirada","Não consigo retirar, preciso de entrega.")["passed"]
    assert not assess("retirada","Posso retirar.")["passed"]
    Path("/tmp/orion-test-evidence/audio-normalization.json").write_text(json.dumps({
        "stage":"media decoding and labelled evaluator controls", "speech_recognition_run":False,
        "decoded":rows}, ensure_ascii=False, indent=2))
asyncio.run(main())
PY
python -m pytest -q -ra -p no:cacheprovider --tb=short --junitxml=/tmp/orion-test-evidence/pytest.xml "$@"
API_TESTS
container_status=$(docker inspect --format '{{.State.ExitCode}}' "$runtime_container")
docker cp "$runtime_container:/tmp/orion-test-evidence/." "$evidence/" || fail 'Could not collect the API evidence'
[[ $api_status == 0 && $container_status == 0 ]] || fail "API image qualification failed (exit $container_status)"
python - "$evidence" <<'PY'
import json,sys
from pathlib import Path
from xml.etree import ElementTree
evidence = Path(sys.argv[1])
cases = ElementTree.parse(evidence/"pytest.xml").findall(".//testcase")
if not cases or any(case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")):
    raise SystemExit("A required runtime test failed or skipped")
load = json.loads((evidence/"load.json").read_text())["rounds"]
if [r["clients"] for r in load] != [1,5,20,50,100,200,500] or not all(r["independent_database_assertions"] and not r["error_types"] for r in load):
    raise SystemExit("Missing load levels or failed independent PostgreSQL verification")
summary = json.loads((evidence/"simulation/summary.json").read_text())
recovery = json.loads((evidence/"recovery.json").read_text())
if summary["failure_reasons"] or not recovery["cases"] or recovery["passed"] != recovery["cases"] or recovery["errors"]:
    raise SystemExit("Simulation or recovery evidence incomplete")
print("Required image cases:", len(cases), "verified broker load sizes:", [r["clients"] for r in load])
PY

[[ $bridge_status == 0 ]] || fail "Bridge qualification failed (exit $bridge_status); see bridge.tap"

for ending in cancelled skipped todo; do
    grep -Eq "^# $ending 0$" "$evidence/bridge.tap" || fail "Incomplete bridge run ($ending)"
done
