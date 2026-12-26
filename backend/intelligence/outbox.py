"""Transport-independent outbox. Call explicitly with an isolated transport adapter."""
from collections.abc import Callable
from time import time
from typing import Protocol

from pydantic import ValidationError

from backend.realtime.receipt_ledger import ReceiptLedger
from .receipts import ReceiptAcknowledgement


class ReceiptTransport(Protocol):
    def send(self, payload: bytes) -> ReceiptAcknowledgement: ...


class ReceiptDeliveryConflict(Exception):
    """The receiver has a conflicting payload for this receipt identity."""


class ReceiptOutbox:
    max_attempts = 5
    lease_seconds = 30

    def __init__(self, ledger: ReceiptLedger, *, clock: Callable[[], float] = time):
        self._ledger = ledger
        self._clock = clock

    def deliver_one(self, transport: ReceiptTransport, *, include_retired=False) -> bool:
        """Attempt one due delivery. An explicit opt-in is required for historical receipts."""
        claim = self._ledger.claim(self._clock(), lease=self.lease_seconds,
                                   max_attempts=self.max_attempts, include_retired=include_retired)
        if claim is None:
            return False
        error, terminal = None, False
        try:
            # The claim transaction has committed. No database or simulator lock spans send().
            ack = ReceiptAcknowledgement.model_validate(transport.send(claim.payload))
            if ack.receipt_id != claim.receipt_id:
                error = "acknowledgement_mismatch"
        except ReceiptDeliveryConflict:
            error, terminal = "receipt_conflict", True
        except ValidationError:
            error = "invalid_acknowledgement"
        except Exception:
            error = "transport_unavailable"
        retry = 2 ** (claim.attempt - 1) if error and not terminal and claim.attempt < self.max_attempts else None
        self._ledger.finish_delivery(claim, self._clock(), error=error, retry_in=retry)
        return True
