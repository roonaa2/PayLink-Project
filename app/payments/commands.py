"""Background work on payments that have no clear result yet (FR-13), as the Command pattern.

Each command is one job on one payment, with the same execute() method. The runner does not
know what a command does, so it logs and protects all of them in the same way. Due commands
are built from the database, so waiting re-queries survive a restart.
"""
import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable

from fastapi.concurrency import run_in_threadpool

from app.biller_integration.models import PaymentStatus

from .service import Outcome, PaymentService

log = logging.getLogger("payments")


class PaymentCommand(ABC):
    def __init__(self, service: PaymentService, reference: str):
        self.service = service
        self.reference = reference

    def __str__(self) -> str:
        return f"{type(self).__name__}({self.reference})"

    @abstractmethod
    async def execute(self) -> None: ...


class StopWaitingForCallback(PaymentCommand):
    async def execute(self) -> None:
        outcome = Outcome(PaymentStatus.UNKNOWN, "No callback from the biller")
        await run_in_threadpool(self.service.apply_outcome, self.reference, outcome)


class RequeryPayment(PaymentCommand):
    async def execute(self) -> None:
        await self.service.requery(self.reference)


def due_commands(service: PaymentService) -> list[PaymentCommand]:
    stuck = [StopWaitingForCallback(service, ref) for ref in service.waiting_too_long()]
    unknown = [RequeryPayment(service, ref) for ref in service.due_for_requery()]
    return stuck + unknown


async def run(commands: Iterable[PaymentCommand]) -> None:
    for command in commands:
        try:
            await command.execute()
            log.info("done: %s", command)
        except Exception:  # One broken payment must not stop the others.
            log.exception("failed: %s", command)


async def run_due_commands(service: PaymentService) -> None:
    await run(await run_in_threadpool(due_commands, service))
