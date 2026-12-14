from collections.abc import Callable
from typing import TypeVar

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


def process_job(job: InputT, handler: Callable[[InputT], OutputT]) -> OutputT:
    """Execute a job handler; durable scheduling is intentionally not configured yet."""
    return handler(job)
