#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# RESPONSIBILITY: check one completed point read through the binding layer and report the
# transport observed in its retained request diagnostics.
#
# Check runtime evidence rather than assuming a transport from configuration.
# This script requires the binding layer, reads one known seeded item and checks
# two independent things about it:
#
#   1  the binding counters moved   -> the operation really entered the binding layer
#   2  the driver's own diagnostics -> which transport was recorded for the read
#
# WHY BOTH: the counters prove the binding entry but say nothing about transport;
# the diagnostic summary names the transport but is only meaningful if the read it
# describes actually went through the binding layer. Either alone is partial evidence.
#
# THE DIAGNOSTIC IS SYNTHETIC: the binding formats the driver's per-attempt
# record into a summary string and returns it with the reply. The check reads
# it from that binding reply through the workload's binding wrapper
# (perf_backend_counters.install_binding_wrapper). Cosmos DB never sends it, so
# it will not appear in a network capture. It is produced by the code under
# test, which is exactly why the counter check above it matters.
#
# BUILD REQUIREMENT: the binding fills the summary and the _debug_* counters
# only in a probe build (--features test-probes; build it with
# PROFILING_BUILD_KIND=probe bash ./profiling_build_extension.sh). A customer
# build gives an invalid sample. test-probes also compiles test-only driver
# code, so record this check's result apart from customer-build performance
# runs; each session manifest names the build kind that produced it.
#
# This is a first read on a fresh client, not a latency baseline. The Rust driver
# handles endpoint discovery internally; this script neither discovers endpoints
# itself nor inventories the account's advertised endpoints.
# Diagnostic compaction can omit request records. Retain that coverage limit.
#
# VERDICT: prints exactly one line beginning "TRANSPORT VERDICT:" and exits
#   0  gateway_v2      -- binding entry and Gateway V2 diagnostics observed
#   1  gateway         -- binding entry and Gateway diagnostics observed
#   2  invalid sample  -- the read did not complete, did not enter the binding,
#                         produced no transport evidence, or named more than
#                         one data-plane transport. Prove nothing from it.
#
# Usage:
#   bash ./profiling_check_driver_transport.sh              # reads test-1 by default
#   PROFILING_CHECK_ITEM_ID=test-42 bash ./profiling_check_driver_transport.sh
# After a baseline, the script automatically reads that run's saved target.
# The target comes only from the validated profiling configuration.
# PROFILING_CHECK_ITEM_ID and PROFILING_CHECK_PARTITION_KEY_VALUE select the item, not another target.
# ---------------------------------------------------------------------------
set -uo pipefail
cd "$(dirname "$0")"

source ./profiling_common.sh || exit 2
profiling_load_env || exit 2

if [[ -z "${PROFILING_SESSION_DIR:-}" || ! -d "${PROFILING_SESSION_DIR}" ]]; then
  echo "ERROR: no profiling session is loaded, so this check has nowhere to save evidence." >&2
  echo "       Run: source ./profiling_load_session.sh <directory-name>" >&2
  exit 2
fi

# The loaded extension must match the recorded profiling session build.
profiling_load_session "${PROFILING_SESSION_DIR}" || exit 2

RECORDED_DATABASE=""
RECORDED_CONTAINER=""
RECORDED_PARTITION_KEY=""
BASELINE_TARGET_FILE="${PROFILING_SESSION_DIR}/light-load-baseline-${PROFILING_SESSION_ID}/baseline-target.env"
if [[ -f "${BASELINE_TARGET_FILE}" ]]; then
  # Written with printf %q by the baseline script. Historical field names are retained.
  # shellcheck disable=SC1090
  source "${BASELINE_TARGET_FILE}" || {
    echo "ERROR: could not load baseline target ${BASELINE_TARGET_FILE}." >&2
    exit 2
  }
  RECORDED_DATABASE="${BASELINE_DATABASE:-}"
  RECORDED_CONTAINER="${BASELINE_CONTAINER:-}"
  RECORDED_PARTITION_KEY="${BASELINE_PARTITION_KEY:-}"
fi

if [[ -f "$BASELINE_TARGET_FILE" ]] &&
   [[ "$RECORDED_DATABASE" != "$COSMOS_DATABASE" || "$RECORDED_CONTAINER" != "$COSMOS_CONTAINER" ||
      "$RECORDED_PARTITION_KEY" != "$COSMOS_PARTITION_KEY" ]]; then
  echo "ERROR: saved baseline target differs from the validated profiling configuration." >&2
  exit 2
fi
unset BASELINE_DATABASE BASELINE_CONTAINER BASELINE_PARTITION_KEY

READ_ITEM="${PROFILING_CHECK_ITEM_ID:-test-1}"
DIAGNOSTICS_FILE="${PROFILING_SESSION_DIR}/driver-diagnostics-sample.txt"
if [[ -e "${DIAGNOSTICS_FILE}" ]]; then
  echo "ERROR: transport evidence already exists; start a new profiling session to preserve it." >&2
  exit 2
fi

echo "=== Driver transport check: what did one completed read's diagnostics record? ==="
echo "    container : ${COSMOS_DATABASE}/${COSMOS_CONTAINER}"
echo "    item      : ${READ_ITEM}"
echo "    output    : ${DIAGNOSTICS_FILE}"
echo

PROFILING_CHECK_ITEM_ID="${READ_ITEM}" \
python3 - <<'PY' 2>&1 | tee "${DIAGNOSTICS_FILE}"
import asyncio
import os
import re
import sys

# Guarded for the same reason the verdicts are three-way: an ImportError would
# exit 1, which is this script's "standard Gateway" code. A missing extension
# would then be recorded as a successful binding read over plain Gateway -- the
# exact confusion these counters exist to prevent.
try:
    from azure.cosmos.aio import CosmosClient
    from azure.cosmos import _rust as binding
    import perf_backend_counters
except Exception as exc:
    print(f"could not import the SDK binding layer: {type(exc).__name__}: {exc}")
    print("TRANSPORT VERDICT: invalid sample -- the SDK or its binding layer failed to import")
    sys.exit(2)

ITEM = os.environ.get("PROFILING_CHECK_ITEM_ID", "test-1")

# The seeded container partitions on /id, so the item id and the partition-key
# value are the same string. A container with a different path needs an id and
# a matching partition-key value instead.
PK_PATH = os.environ.get("COSMOS_PARTITION_KEY", "id").lstrip("/")


async def main() -> int:
    seen = {"diagnostics": None}

    def capture(raw):
        seen["diagnostics"] = perf_backend_counters.binding_summary(raw)

    regions = [
        r.strip()
        for r in os.environ.get("COSMOS_PREFERRED_LOCATIONS", "").split(",")
        if r.strip()
    ]

    async with CosmosClient(
        os.environ["COSMOS_URI"], os.environ["COSMOS_KEY"],
        preferred_locations=regions,
    ) as client:
        try:
            backend = perf_backend_counters.install_binding_wrapper(client, True, on_reply=capture)
        except RuntimeError:
            backend = None
        print("runtime backend:", backend)
        if backend != "ItemOperationClient":
            print("TRANSPORT VERDICT: invalid sample -- the client does not use the binding layer")
            return 2
        for name in ("_debug_operation_count", "_debug_attempt_count", "_debug_retry_count"):
            if not hasattr(binding, name):
                print("TRANSPORT VERDICT: invalid sample -- no binding counters; this check needs a "
                      "probe build (PROFILING_BUILD_KIND=probe)")
                return 2

        container = client.get_database_client(
            os.environ["COSMOS_DATABASE"]
        ).get_container_client(os.environ["COSMOS_CONTAINER"])

        before_ops = binding._debug_operation_count()
        before_attempts = binding._debug_attempt_count()
        before_retries = binding._debug_retry_count()

        if PK_PATH == "id":
            pk_value = ITEM
        elif PK_PATH == "pk" and re.fullmatch(r"test-\d+", ITEM):
            pk_value = "pk-" + ITEM.removeprefix("test-")
        elif os.environ.get("PROFILING_CHECK_PARTITION_KEY_VALUE"):
            pk_value = os.environ["PROFILING_CHECK_PARTITION_KEY_VALUE"]
        else:
            print("TRANSPORT VERDICT: invalid sample -- supply PROFILING_CHECK_PARTITION_KEY_VALUE for this item")
            return 2
        try:
            item = await container.read_item(item=ITEM, partition_key=pk_value)
        except Exception as exc:
            print(f"read failed: {type(exc).__name__}: {exc}")
            print("TRANSPORT VERDICT: invalid sample -- the read did not complete")
            return 2

        ops = binding._debug_operation_count() - before_ops
        attempts = binding._debug_attempt_count() - before_attempts
        retries = binding._debug_retry_count() - before_retries

    print("item id:", item.get("id"))
    print("binding operation delta:", ops)
    print("recorded request-count delta:", attempts)
    print("retained non-initial request-count delta:", retries)
    print("diagnostics:", seen["diagnostics"] or "(no diagnostics summary in the binding reply)")

    # 1. Did this read enter the binding layer? One operation, at least one attempt. Retries
    #    are reported rather than failed: a retried read still proves the path,
    #    it just is not the clean single-attempt shape the baseline wants.
    if ops != 1:
        print(f"TRANSPORT VERDICT: invalid sample -- binding counted {ops} operations, expected 1")
        return 2
    if attempts < 1:
        print("TRANSPORT VERDICT: invalid sample -- the driver recorded no attempt")
        return 2
    if retries:
        print(f"note: {retries} retained non-initial request record(s) on this read")

    # 2. Which transport carried it?
    #
    #    Retained records can include metadata lookups, for example:
    #    transports=[metadata/gateway,data_plane/gateway_v2].
    #    Only the data-plane entries answer this question. A substring test for
    #    "gateway_v2" anywhere in that text is not safe: a retried read can have
    #    attempted standard Gateway and Gateway V2 in the same sample, and the
    #    substring would report Gateway V2 for a read that was mostly not. So
    #    collect the distinct data-plane transports and require exactly one --
    #    a sample that names two proves the path but cannot attribute latency.
    text = seen["diagnostics"] or ""
    data_plane = []
    for group in re.findall(r"transports=\[([^\]]*)\]", text):
        for entry in group.split(","):
            entry = entry.strip()
            if entry.startswith("data_plane/") and entry not in data_plane:
                data_plane.append(entry)
    if not data_plane:
        print("TRANSPORT VERDICT: invalid sample -- no data-plane transport in the diagnostics "
              "(only a probe build, PROFILING_BUILD_KIND=probe, returns the summary)")
        return 2
    if len(data_plane) > 1:
        print(
            "TRANSPORT VERDICT: invalid sample -- this read used more than one "
            f"data-plane transport ({', '.join(data_plane)}), so the latency "
            "cannot be attributed to either"
        )
        return 2
    if data_plane[0] == "data_plane/gateway_v2":
        print("TRANSPORT VERDICT: gateway_v2 -- binding entered, Gateway V2 observed")
        return 0
    if data_plane[0] == "data_plane/gateway":
        print("TRANSPORT VERDICT: gateway -- binding entered, Gateway observed")
        return 1
    print(
        "TRANSPORT VERDICT: invalid sample -- unrecognised data-plane transport "
        f"{data_plane[0]!r}"
    )
    return 2


try:
    sys.exit(asyncio.run(main()))
except SystemExit:
    raise
except Exception as exc:
    # Anything unhandled still has to leave a verdict behind, or the caller
    # would be left with an exit code and no statement of what was proved.
    print(f"unexpected failure: {type(exc).__name__}: {exc}")
    print("TRANSPORT VERDICT: invalid sample -- the check did not run to completion")
    sys.exit(2)
PY
pipeline_status=("${PIPESTATUS[@]}")
rc=${pipeline_status[0]}
if [[ "${pipeline_status[1]}" -ne 0 ]]; then exit 2; fi

# rc is cross-checked against the printed verdict for the same reason the
# import is guarded: a process that dies before deciding anything can still
# exit 0 or 1, and either would be read here as a proved path.
if ! grep -q '^TRANSPORT VERDICT:' "${DIAGNOSTICS_FILE}"; then
  echo >&2
  echo "!! No TRANSPORT VERDICT line was produced, so nothing was proved." >&2
  echo "   Treating this as an invalid sample. See ${DIAGNOSTICS_FILE} for what happened." >&2
  rc=2
else
  # A printed verdict is the decision; the exit code is only how it was
  # reported. Anything running after the decision could change the code while
  # the text stands, so disagreement resolves in favour of the text.
  verdict_word="$(sed -n 's/^TRANSPORT VERDICT: \([a-z_ ]*[a-z_0-9]\).*/\1/p' "${DIAGNOSTICS_FILE}" | tail -n 1)"
  case "${verdict_word}" in
    gateway_v2)      expected_rc=0 ;;
    gateway)         expected_rc=1 ;;
    "invalid sample") expected_rc=2 ;;
    *)               expected_rc=2 ;;
  esac
  if [[ "${rc}" != "${expected_rc}" ]]; then
    echo >&2
    echo "!! The printed verdict and the exit code disagree: verdict" >&2
    echo "   '${verdict_word}' implies ${expected_rc}, but the process exited ${rc}." >&2
    echo "   The sample is inconsistent; refusing a successful verdict." >&2
    rc=2
  fi
fi

echo
case ${rc} in
  0)
    echo "    Recorded in ${DIAGNOSTICS_FILE}."
    echo "    A completed read entered the binding layer; its retained request"
    echo "    diagnostics recorded Gateway V2."
    ;;
  1)
    echo "    Recorded in ${DIAGNOSTICS_FILE}."
    echo "    A completed read entered the binding layer; its retained request"
    echo "    diagnostics recorded Gateway, not Gateway V2."
    ;;
  *)
    echo "!! This sample proves nothing -- see the reason above." >&2
    echo "   Do not attach latency to a path that was not proved. Fix the cause" >&2
    echo "   and re-run before measuring." >&2
    ;;
esac
if [[ "${rc}" == 0 || "${rc}" == 1 ]]; then
  echo "    This is not an inventory of advertised endpoints or proof of every"
  echo "    attempt's transport. It does not establish every baseline read's path."
fi
exit ${rc}
