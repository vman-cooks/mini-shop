#!/usr/bin/env bash
# =============================================================================
# Generate Python gRPC/protobuf stubs for every contract in contracts/proto/.
# Output: contracts/proto/gen/{payment,fraud,inventory}_pb2(_grpc).py
# Run via `make proto-gen` (uses the project venv through uv).
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROTO_DIR="${REPO_ROOT}/contracts/proto"
OUT_DIR="${PROTO_DIR}/gen"

mkdir -p "${OUT_DIR}"
# Packages need __init__.py files so imports like
# `from contracts.proto.gen import payment_pb2_grpc` resolve cleanly.
touch "${OUT_DIR}/__init__.py" "${PROTO_DIR}/__init__.py" \
      "${REPO_ROOT}/contracts/__init__.py"

# `uv run` resolves grpc_tools from the project environment.
cd "${REPO_ROOT}"
uv run python -m grpc_tools.protoc \
    --proto_path="${PROTO_DIR}" \
    --python_out="${OUT_DIR}" \
    --grpc_python_out="${OUT_DIR}" \
    "${PROTO_DIR}"/*.proto

# grpc_tools generates `import payment_pb2 as ...` module-level imports;
# rewrite them to package-relative so the stubs import cleanly from `gen/`.
if [[ "$OSTYPE" == "darwin"* ]]; then
    SED_INPLACE=(-i '')
else
    SED_INPLACE=(-i)
fi

for grpc_file in "${OUT_DIR}"/*_pb2_grpc.py; do
    [[ -e "${grpc_file}" ]] || continue
    sed "${SED_INPLACE[@]}" -E \
        's/^import ([a-z_]+)_pb2 as ([a-z_]+_pb2)/from . import \1_pb2 as \2/' \
        "${grpc_file}"
done

echo "Generated stubs in ${OUT_DIR}:"
ls -1 "${OUT_DIR}"








