#!/bin/sh
# Regenerates packages/protocols/acp_models.py from the vendored ACP OpenAPI document.
set -eu
cd "$(dirname "$0")/.."
uv run datamodel-codegen \
  --input packages/protocols/specs/acp/2026-04-17/openapi/openapi.agentic_checkout.yaml \
  --input-file-type openapi --output packages/protocols/acp_models.py \
  --output-model-type pydantic_v2.BaseModel --target-python-version 3.12 \
  --use-union-operator --use-standard-collections --disable-timestamp --use-annotated \
  --custom-file-header '# Generated from the ACP 2026-04-17 OpenAPI document by tools/generate_acp_models.sh.'
