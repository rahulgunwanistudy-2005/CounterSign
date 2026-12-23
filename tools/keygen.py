"""Print the two secrets a deployment makes for itself, ready to paste into the host.

Put them in the host's secret settings, never in the repo. The master seed signs the ledger, so
never lose or share it.
"""

import json
import secrets

from packages.ledger.canonical import b64url_encode

if __name__ == "__main__":
    agent_keys = {secrets.token_hex(24): "Countersign demo shopper"}
    print(f"COUNTERSIGN_MASTER_SEED={b64url_encode(secrets.token_bytes(32))}")
    print(f"COUNTERSIGN_AGENT_KEYS={json.dumps(agent_keys, separators=(',', ':'))}")
