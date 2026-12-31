import pytest
from pydantic import ValidationError

from packages.settings import Settings

pytestmark = pytest.mark.unit
SEED = "A" * 43


@pytest.mark.parametrize("key", ["rzp_live_abc", "sk_test_abc", " rzp_live_x"])
def test_only_razorpay_test_keys_are_accepted(key: str) -> None:
    with pytest.raises(ValidationError, match="test keys"):
        Settings(_env_file=None, RAZORPAY_KEY_ID=key, RAZORPAY_KEY_SECRET="s")


def test_real_test_keys_need_their_secret() -> None:
    with pytest.raises(ValidationError, match="RAZORPAY_KEY_SECRET"):
        Settings(_env_file=None, RAZORPAY_KEY_ID="rzp_test_abc")
    settings = Settings(_env_file=None, RAZORPAY_KEY_ID="rzp_test_abc", RAZORPAY_KEY_SECRET="s")
    assert not settings.payments_are_simulated


def test_no_keys_means_the_simulator() -> None:
    assert Settings(_env_file=None).payments_are_simulated
    assert Settings(_env_file=None, RAZORPAY_KEY_ID="").payments_are_simulated


def test_a_route_account_must_look_like_one() -> None:
    with pytest.raises(ValidationError, match="acc_"):
        Settings(_env_file=None, RAZORPAY_LINKED_ACCOUNT="merchant-7")


@pytest.mark.parametrize("missing", ["master_seed", "agent_keys", "RAZORPAY_WEBHOOK_SECRET"])
def test_production_refuses_to_start_with_development_secrets(missing: str) -> None:
    ready = {
        "environment": "production",
        "master_seed": SEED,
        "agent_keys": {"k": "agent"},
        "RAZORPAY_KEY_ID": "rzp_test_abc",
        "RAZORPAY_KEY_SECRET": "secret",
        "RAZORPAY_WEBHOOK_SECRET": "whsec",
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


def test_the_demo_clock_scales_policy_time() -> None:
    from datetime import timedelta

    fast = Settings(_env_file=None, seconds_per_policy_day=20)
    assert fast.scale(timedelta(days=7)) == timedelta(seconds=140)
    assert Settings(_env_file=None).scale(timedelta(days=7)) == timedelta(days=7)


def test_a_groq_key_can_be_named_for_its_provider() -> None:
    settings = Settings(_env_file=None, GROQ_API_KEY="gsk_example")
    assert settings.llm_api_key == "gsk_example"
