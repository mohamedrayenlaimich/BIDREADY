from collections.abc import Callable
from typing import TypeVar

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


class IntelligenceNotConfigured(RuntimeError):
    """Raised when an intelligence workflow has no configured provider."""


def run_intelligence_workflow(
    source: InputT,
    provider: Callable[[InputT], OutputT] | None,
    validate: Callable[[OutputT], OutputT],
) -> OutputT:
    if provider is None:
        raise IntelligenceNotConfigured("No intelligence provider is configured.")
    return validate(provider(source))
