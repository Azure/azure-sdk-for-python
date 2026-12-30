#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# RESPONSIBILITY: make sure every item the profiled reads can ask for exists and
# matches the document profile being measured.
#
# The point-read workload does not create what it reads. It picks an id with
# random.randint(0, COSMOS_MAX_ITEM_INDEX) and reads it. Any id in that range
# that was never seeded comes back 404, and a 404 takes a different code path:
# it contributes to failed-call measurements, not successful-call P99. A partially seeded container
# therefore quietly contaminates the very numbers the session exists to
# produce.
#
# WHY IT CHECKS THE WHOLE RANGE: an interior item can be missing while both
# ends are present -- a single delete, or a seeding run that failed partway.
# Sampling the endpoints would call that container ready. The range is 1,001
# items by default. Verification consumes service capacity; its actual charge
# and duration depend on the target and responses.
#
# WHY ONLY "NOT FOUND" COUNTS AS MISSING: a timeout, 403, 429, DNS or TLS
# failure means the probe could not answer the question. Treating those as
# "missing" would reseed 1,001 items because of a transient fault, and would
# hide a real credential or connectivity problem behind a write storm. Anything
# that is not a 404 stops this script instead.
#
# WHY IT CHECKS THE DOCUMENT PROFILE: the default and large profiles use the same
# item ids. Without this check, a run labelled large could read small items left
# by an earlier run. If any item does not match, this script stops and changes
# nothing. Run it again whenever WORKLOAD_DOC_PROFILE changes.
#
# Usage:
#   bash profiling_prepare_test_items.sh --confirm-target <endpoint> <database> <container>
#   PROFILING_FORCE_SEED=1 replaces the items even when they exist, including items
#   that do not match the profile.
# ---------------------------------------------------------------------------
set -uo pipefail
cd "$(dirname "$0")"

source ./profiling_common.sh || exit 2
profiling_load_env || exit 2
profiling_confirm_target "$@" || exit 2
bash ./profiling_check_target.sh "$@" || exit 1

echo "=== Test items ==="
echo "    target : ${COSMOS_DATABASE}/${COSMOS_CONTAINER}"
echo "    profile: ${WORKLOAD_DOC_PROFILE:-default}, indexes 0 .. ${COSMOS_MAX_ITEM_INDEX}"

verify_test_items() {
  python3 - <<'PY'
import os
import sys

from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from workload_utils import WORKLOAD_DOC_PROFILE, _item_keys, matches_seed_profile

uri = os.environ["COSMOS_URI"]
key = os.environ["COSMOS_KEY"]
database = os.environ["COSMOS_DATABASE"]
container_name = os.environ["COSMOS_CONTAINER"]
max_index = int(os.environ["COSMOS_MAX_ITEM_INDEX"])

pk_field = os.environ.get("COSMOS_PARTITION_KEY", "id")
if pk_field not in {"id", "pk"} or max_index < 0:
    raise SystemExit("Expected a nonnegative item index and partition field id or pk")


def probe_ids(index):
    fields = _item_keys(index)
    return fields["id"], fields[pk_field]


try:
    client = CosmosClient(uri, key)
    container = (
        client
        .get_database_client(database)
        .get_container_client(container_name)
    )
except Exception as exc:
    print(f"    cannot reach {database}/{container_name}: {exc}")
    sys.exit(3)

missing = []
total = max_index + 1
try:
    for index in range(total):
        item_id, pk_value = probe_ids(index)
        try:
            item = container.read_item(item_id, partition_key=pk_value)
        except CosmosResourceNotFoundError:
            missing.append(item_id)
            continue
        except Exception as exc:
            print(f"    probe failed on {item_id}: {type(exc).__name__}: {exc}")
            sys.exit(3)
        if not matches_seed_profile(item, index):
            print(f"    {item_id} does not match the {WORKLOAD_DOC_PROFILE} document profile.", file=sys.stderr)
            sys.exit(5)
finally:
    client.close()

if missing:
    shown = ", ".join(missing[:10])
    more = f" (and {len(missing) - 10} more)" if len(missing) > 10 else ""
    print(f"    missing {len(missing)} of {total}: {shown}{more}")
    # Keep missing data distinct from interpreter/import failures (exit 1).
    sys.exit(4)
print(f"    verified all {total} items (partition key /{pk_field})")
sys.exit(0)
PY
}

needs_seed=0
if [[ "${PROFILING_FORCE_SEED:-0}" == "1" ]]; then
  echo "    PROFILING_FORCE_SEED=1, reseeding before readback."
  needs_seed=1
else
  verify_test_items
  case $? in
    0) needs_seed=0 ;;
    4) needs_seed=1 ;;
    5)
      echo "!! Check the target and profile. To replace the existing items, rerun with PROFILING_FORCE_SEED=1." >&2
      exit 1
      ;;
    *)
      echo "!! Could not verify the test items, so they will not be replaced blindly." >&2
      echo "   Fix the connectivity or permission problem above and re-run." >&2
      exit 1
      ;;
  esac
fi

if [[ ${needs_seed} -eq 0 ]]; then
  echo "=== Test items complete; nothing to do ==="
  exit 0
fi

echo "    Seeding $(( COSMOS_MAX_ITEM_INDEX + 1 )) items with initial-setup.py ..."
# initial-setup.py upserts, so re-running it repairs a partial range without
# needing to work out which ids are absent.
if ! python3 initial-setup.py; then
  echo "ERROR: seeding failed; the item range is not verified for measurement." >&2
  exit 1
fi
echo "    Verifying the full item range after seeding ..."
if ! verify_test_items; then
  echo "ERROR: seeded data did not pass readback; do not start the measured workload." >&2
  exit 1
fi
echo "=== Test items prepared and verified ==="
exit 0
