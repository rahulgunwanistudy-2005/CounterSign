"""Prefixed random ids. 128 bits, so a session id is also an unguessable nonce."""

import secrets
from typing import Literal

Prefix = Literal[
    "cs", "ord", "itm", "con", "dlv", "acc", "led", "chk", "dsp", "pkt", "hld", "trf", "rfd", "req"
]


def new_id(prefix: Prefix) -> str:
    return f"{prefix}_{secrets.token_hex(16)}"
