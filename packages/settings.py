"""All configuration. Every secret the service needs is derived from one master seed."""

from datetime import timedelta
from functools import cached_property
from typing import Literal

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.ledger.canonical import b64url_decode
from packages.ledger.keys import KeyRing, PublicKey, SigningKey
from packages.protocols.ap2 import public_jwk

_DEV_SEED = "Y291bnRlcnNpZ24tbG9jYWwtZGV2ZWxvcG1lbnQtISE"
STRIPE_API = "https://api.stripe.com"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COUNTERSIGN_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = Field(
        "postgresql://localhost/countersign_dev", validation_alias="DATABASE_URL"
    )
    master_seed: str = _DEV_SEED
    retired_public_keys: list[dict[str, str]] = []
    api_url: str = "http://localhost:8000"
    web_url: str = "http://localhost:3000"

    stripe_secret_key: str = Field("sk_test_local", validation_alias="STRIPE_SECRET_KEY")
    stripe_webhook_secret: str = Field("whsec_local", validation_alias="STRIPE_WEBHOOK_SECRET")
    stripe_api_base: str = Field(STRIPE_API, validation_alias="STRIPE_API_BASE")

    # One model provider, chosen in packages/llm/providers.py. Empty key and URL mean no model.
    llm_api_key: str = Field("", validation_alias=AliasChoices("LLM_API_KEY", "GEMINI_API_KEY"))
    llm_provider: str = ""
    llm_base_url: str = ""
    llm_fast_model: str = ""
    llm_strong_model: str = ""
    llm_requests_per_minute: int = 8
    llm_timeout_seconds: float = 30
    llm_max_output_tokens: int = 4096

    resend_api_key: str = Field("", validation_alias="RESEND_API_KEY")
    mail_from: str = "Countersign <onboarding@resend.dev>"

    agent_keys: dict[str, str] = {"demo-agent-key": "Countersign demo shopper"}
    ap2_trusted_issuers: list[dict[str, str]] = []
    admin_token: str = ""

    platform_fee_bps: int = 1000
    seconds_per_policy_day: float = 86_400
    demo_mode: bool = False
    # Name of the header our host sets to the real client address. Empty means no proxy.
    client_ip_header: str = ""
    demo_orders_per_day: int = 300
    agent_calls_per_minute: int = 300
    dispute_buffer_hours: int = 24
    # Stripe test mode decides a dispute from this magic text. It is a simulation, and every
    # surface that shows the result says so.
    simulated_dispute_text: Literal["winning_evidence", "losing_evidence"] = "winning_evidence"
    embedded_worker: bool = False

    @field_validator("stripe_secret_key")
    @classmethod
    def _test_keys_only(cls, value: str) -> str:
        if not value.startswith(("sk_test_", "rk_test_")):
            raise ValueError("Countersign only runs with Stripe test keys")
        return value

    @model_validator(mode="after")
    def _production_is_configured(self) -> "Settings":
        if len(b64url_decode(self.master_seed)) != 32:
            raise ValueError("COUNTERSIGN_MASTER_SEED must be 32 bytes, base64url encoded")
        if self.environment == "production":
            if self.master_seed == _DEV_SEED:
                raise ValueError("set COUNTERSIGN_MASTER_SEED (run: make keygen)")
            if "demo-agent-key" in self.agent_keys:
                raise ValueError("set COUNTERSIGN_AGENT_KEYS")
            if self.stripe_webhook_secret == "whsec_local":  # noqa: S105
                raise ValueError("set STRIPE_WEBHOOK_SECRET")
        return self

    def _derive(self, purpose: str) -> bytes:
        return HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=f"countersign/{purpose}".encode()
        ).derive(b64url_decode(self.master_seed))

    @cached_property
    def signing_key(self) -> SigningKey:
        return SigningKey(self._derive("ledger"))

    @cached_property
    def ap2_key(self) -> ec.EllipticCurvePrivateKey:
        return self._p256("ap2")

    def _p256(self, purpose: str) -> ec.EllipticCurvePrivateKey:
        # The P-256 order is just under 2**256, so reduce into range and avoid zero.
        order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
        scalar = int.from_bytes(self._derive(purpose)) % (order - 1) + 1
        return ec.derive_private_key(scalar, ec.SECP256R1())

    @cached_property
    def demo_wallet_key(self) -> ec.EllipticCurvePrivateKey:
        """The demo's stand-in for a buyer's wallet. Trusted only in demo mode."""
        return self._p256("demo-wallet")

    @property
    def trusted_wallets(self) -> list[dict[str, str]]:
        demo = [public_jwk(self.demo_wallet_key)] if self.demo_mode else []
        return [*self.ap2_trusted_issuers, *demo]

    @cached_property
    def token_secret(self) -> bytes:
        return self._derive("tokens")

    @cached_property
    def email_pepper(self) -> bytes:
        return self._derive("emails")

    @cached_property
    def key_ring(self) -> KeyRing:
        retired = [PublicKey.from_jwk(jwk) for jwk in self.retired_public_keys]
        return KeyRing([self.signing_key.public, *retired])

    @property
    def payments_are_simulated(self) -> bool:
        """True when the local stand-in for Stripe is in use."""
        return self.stripe_api_base != STRIPE_API

    @property
    def rp_id(self) -> str:
        return self.web_url.split("//", 1)[-1].split("/", 1)[0].split(":", 1)[0]

    def scale(self, policy_time: timedelta) -> timedelta:
        """Demo deployments run the payout clock faster. The policy itself never changes."""
        return policy_time * (self.seconds_per_policy_day / 86_400)
