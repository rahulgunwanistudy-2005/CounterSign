"""UCP discovery profile, served at /.well-known/ucp.

We publish discovery only. Checkout runs through ACP and our MCP server, so both are listed
under our own namespace instead of claiming the dev.ucp.shopping capabilities.
"""

from typing import Any

from packages.protocols.ap2 import public_jwk
from packages.settings import Settings

UCP_VERSION = "2026-08-25"
NAMESPACE = "com.github.rahulgunwanistudy_2005.countersign"
ACP_VERSION = "2026-04-17"


def business_profile(settings: Settings) -> dict[str, Any]:
    api, web = settings.api_url, settings.web_url
    return {
        "ucp": {
            "version": UCP_VERSION,
            "services": {
                f"{NAMESPACE}.storefront": [
                    {
                        "version": ACP_VERSION,
                        "spec": f"{web}/connect",
                        "transport": "mcp",
                        "endpoint": f"{api}/mcp",
                    },
                    {
                        "version": ACP_VERSION,
                        "spec": "https://github.com/agentic-commerce-protocol/agentic-commerce-protocol",
                        "transport": "rest",
                        "endpoint": f"{api}/acp",
                    },
                ]
            },
            "capabilities": {
                f"{NAMESPACE}.signed_receipt": [
                    {
                        "version": ACP_VERSION,
                        "spec": f"{web}/trust",
                        "schema": f"{api}/openapi.json",
                    }
                ]
            },
            "payment_handlers": {
                f"{NAMESPACE}.stripe_test": [
                    {
                        "id": "stripe_test",
                        "version": ACP_VERSION,
                        "spec": f"{web}/connect",
                        "config": {"mode": "test"},
                    }
                ]
            },
        },
        "keys": [*settings.key_ring.to_jwks()["keys"], public_jwk(settings.ap2_key)],
    }
