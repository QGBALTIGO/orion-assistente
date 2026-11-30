#!/usr/bin/env bash
# The surrounding lab owns the ephemeral database and its cleanup.
set -euo pipefail
artifact_dir=$(mktemp -d)
trap 'rm -rf -- "$artifact_dir"' EXIT
export ORION_DELIVERY_LOAD_REPORT="$artifact_dir/load.json" ORION_DELIVERY_RECOVERY_REPORT="$artifact_dir/recovery.json"
python -m pytest -q -p no:cacheprovider tests/unit/test_delivery_receiving_dialogue.py \
  tests/integration/test_delivery_whatsapp_schedule_postgres.py \
  tests/integration/test_delivery_broker_resilience.py tests/integration/test_delivery_broker_recovery_matrix.py \
  tests/integration/test_delivery_broker_load.py tests/integration/test_delivery_conversation_address_postgres.py \
  tests/integration/test_delivery_customer_handoff_postgres.py tests/integration/test_delivery_change_dialogue_postgres.py
python -m pytest -q -p no:cacheprovider tests/unit/test_delivery_cash_change.py
python -m scripts.simulate_delivery_conversations --output-dir "$artifact_dir"
python - "$artifact_dir/summary.json" <<'PY'
import json
from pathlib import Path
import sys
data = json.loads(Path(sys.argv[1]).read_text())
print("ORION_DELIVERY_QUALIFICATION", json.dumps({"source":data["source_sha256"], "counts":data["counts"],
                                                "database":data["postgresql"]}, ensure_ascii=False), flush=True)
PY
