"""All configuration. Every secret the service needs is derived from one master seed."""

from datetime import timedelta
from functools import cached_property
from typing import Literal

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.ledger.canonical import b64url_decode
from packages.ledger.keys import KeyRing, PublicKey, SigningKey

_DEV_SEED = "Y291bnRlcnNpZ24tbG9jYWwtZGV2ZWxvcG1lbnQtISE"
RAZORPAY_API = "https://api.razorpay.com"
SIMULATED_KEY = "rzp_test_simulator"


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

    # Razorpay test mode. Without keys, the built-in simulator stands in.
    razorpay_key_id: str = Field(SIMULATED_KEY, validation_alias="RAZORPAY_KEY_ID")
    razorpay_key_secret: str = Field("", validation_alias="RAZORPAY_KEY_SECRET")
    razorpay_webhook_secret: str = Field("", validation_alias="RAZORPAY_WEBHOOK_SECRET")
    razorpay_api_base: str = Field(RAZORPAY_API, validation_alias="RAZORPAY_API_BASE")
    # A Route linked account (acc_...) for the demo creators. Empty means the ledger holds.
    razorpay_linked_account: str = Field("", validation_alias="RAZORPAY_LINKED_ACCOUNT")

    # One model provider, chosen in packages/llm/providers.py. Empty key and URL mean no model.
    llm_api_key: str = Field(
        "", validation_alias=AliasChoices("LLM_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY")
    )
    llm_provider: str = ""
    llm_base_url: str = ""
    llm_fast_model: str = ""
    llm_strong_model: str = ""
    llm_requests_per_minute: int = 20
    llm_timeout_seconds: float = 20
    llm_max_output_tokens: int = 2048

    # Keys for agents that call the MCP server, mapped to the agent's name.
    agent_keys: dict[str, str] = {"demo-agent-key": "CounterSign demo agent"}
    admin_token: str = ""

    platform_fee_bps: int = 1000
    hold_days: int = 7
    seconds_per_policy_day: float = 86_400
    fix_window_hours: int = 48
    demo_mode: bool = False
    # Name of the header our host sets to the real client address. Empty means no proxy.
    client_ip_header: str = ""
    orders_per_day: int = 500
    reports_per_day: int = 300
    agent_calls_per_minute: int = 120
    embedded_worker: bool = False
    worker_poll_seconds: float = 0.2

    @field_validator("razorpay_key_id")
    @classmethod
    def _test_keys_only(cls, value: str) -> str:
        # An empty value (as compose passes for an unset variable) means no account: the simulator.
        if not value:
            return SIMULATED_KEY
        if not value.startswith("rzp_test_"):
            raise ValueError("CounterSign only runs with Razorpay test keys (rzp_test_...)")
        return value

    @model_validator(mode="after")
    def _configured(self) -> "Settings":
        if len(b64url_decode(self.master_seed)) != 32:
            raise ValueError("COUNTERSIGN_MASTER_SEED must be 32 bytes, base64url encoded")
        if not self.payments_are_simulated and not self.razorpay_key_secret:
            raise ValueError("set RAZORPAY_KEY_SECRET with RAZORPAY_KEY_ID")
        if self.razorpay_linked_account and not self.razorpay_linked_account.startswith("acc_"):
            raise ValueError("RAZORPAY_LINKED_ACCOUNT must be a Route account id (acc_...)")
        if self.environment == "production":
            if self.master_seed == _DEV_SEED:
                raise ValueError("set COUNTERSIGN_MASTER_SEED (run: make keygen)")
            if "demo-agent-key" in self.agent_keys:
                raise ValueError("set COUNTERSIGN_AGENT_KEYS")
            if not self.payments_are_simulated and not self.razorpay_webhook_secret:
                raise ValueError("set RAZORPAY_WEBHOOK_SECRET")
        return self

    def _derive(self, purpose: str) -> bytes:
        return HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=f"countersign/{purpose}".encode()
        ).derive(b64url_decode(self.master_seed))

    @cached_property
    def signing_key(self) -> SigningKey:
        return SigningKey(self._derive("ledger"))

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
        """True when the built-in Razorpay simulator is in use."""
        return self.razorpay_key_id == SIMULATED_KEY

    @property
    def clock_scale(self) -> float:
        """Demo deployments run the hold clock faster. The policy itself never changes."""
        return self.seconds_per_policy_day / 86_400

    def scale(self, policy_time: timedelta) -> timedelta:
        return policy_time * self.clock_scale

    @property
    def hold(self) -> timedelta:
        return timedelta(days=self.hold_days)
