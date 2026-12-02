import pytest
from pydantic import ValidationError

from packages.settings import Settings

pytestmark = pytest.mark.unit
SEED = "A" * 43


@pytest.mark.parametrize("key", ["sk_live_abc", "rk_live_abc", "pk_test_abc", ""])
def test_only_stripe_test_keys_are_accepted(key: str) -> None:
    with pytest.raises(ValidationError, match="test keys"):
        Settings(_env_file=None, STRIPE_SECRET_KEY=key)


@pytest.mark.parametrize("missing", ["master_seed", "agent_keys", "STRIPE_WEBHOOK_SECRET"])
def test_production_refuses_to_start_with_development_secrets(missing: str) -> None:
    ready = {
        "environment": "production",
        "master_seed": SEED,
        "agent_keys": {"k": "agent"},
        "STRIPE_WEBHOOK_SECRET": "whsec_real",
    }
    assert Settings(_env_file=None, **ready).environment == "production"  # type: ignore[arg-type]
    ready.pop(missing)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **ready)  # type: ignore[arg-type]


def test_one_seed_gives_separate_stable_keys() -> None:
    first, second = Settings(_env_file=None), Settings(_env_file=None)
    assert first.signing_key.key_id == second.signing_key.key_id
    assert len({first.token_secret, first.email_pepper}) == 2
    other = Settings(_env_file=None, master_seed=SEED)
    assert other.signing_key.key_id != first.signing_key.key_id


def test_the_demo_wallet_is_trusted_only_in_demo_mode() -> None:
    assert Settings(_env_file=None).trusted_wallets == []
    assert len(Settings(_env_file=None, demo_mode=True).trusted_wallets) == 1
