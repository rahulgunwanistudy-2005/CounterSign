"""Prefixed random ids. 128 bits, so an id is also an unguessable nonce."""

import secrets
from typing import Literal

Prefix = Literal["crt", "prd", "ver", "ord", "dlv", "acc", "cas", "rfd", "rev", "req", "evt"]


def new_id(prefix: Prefix) -> str:
    return f"{prefix}_{secrets.token_hex(16)}"
