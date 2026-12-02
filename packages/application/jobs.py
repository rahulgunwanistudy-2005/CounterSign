"""Every job kind and the use case that runs it."""

from functools import partial

from packages.application import checkout, disputes, payouts, webhooks
from packages.application.app import App
from packages.storage.outbox import Handler


def build_handlers(app: App) -> dict[str, Handler]:
    return {
        checkout.RECOVER_JOB: partial(checkout.recover, app),
        checkout.EMAIL_JOB: partial(checkout.send_receipt, app),
        checkout.CHECKPOINT_JOB: partial(checkout.checkpoint, app),
        payouts.RELEASE_JOB: partial(payouts.release, app),
        disputes.PIPELINE_JOB: partial(disputes.run_pipeline, app),
        webhooks.EVENT_JOB: partial(webhooks.process, app),
    }
