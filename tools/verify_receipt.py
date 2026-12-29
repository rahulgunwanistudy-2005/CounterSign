"""Check a receipt without any network.

python -m tools.verify_receipt receipt.json --keys keys.json
python -m tools.verify_receipt receipt.json --keys keys.json --pin ed25519-3ba078807fa7ee9a
"""

import argparse
import json
import sys
from pathlib import Path

from packages.ledger.keys import KeyRing, PublicKey
from packages.ledger.receipt import verify_receipt


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a CounterSign verdict receipt offline")
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--keys", type=Path, required=True, help="the published key file")
    parser.add_argument("--pin", help="only trust this key id, for example one you saved earlier")
    args = parser.parse_args()

    jwks = json.loads(args.keys.read_text())["keys"]
    keys = [PublicKey.from_jwk(jwk) for jwk in jwks]
    if args.pin:
        keys = [key for key in keys if key.key_id == args.pin]
    checks = verify_receipt(json.loads(args.receipt.read_text()), KeyRing(keys))
    for check in checks:
        print(f"{'pass' if check.passed else 'FAIL'}  {check.name}: {check.detail}")
    failed = sum(not check.passed for check in checks)
    print(f"{len(checks) - failed} of {len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
