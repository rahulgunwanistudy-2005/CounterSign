"""Every job kind and the use case that runs it."""

from functools import partial

from packages.application import cases, checkout, payouts, webhooks
from packages.application.app import App
from packages.storage.outbox import Handler


def build_handlers(app: App) -> dict[str, Handler]:
    return {
        cases.STEP_JOB: partial(cases.run_step, app),
        cases.REFUND_JOB: partial(cases.run_refund, app),
        cases.FIX_EXPIRY_JOB: partial(cases.run_fix_expiry, app),
        checkout.SETTLE_JOB: partial(checkout.run_settle, app),
        payouts.RELEASE_JOB: partial(payouts.run_release, app),
        webhooks.EVENT_JOB: partial(webhooks.process, app),
    }
