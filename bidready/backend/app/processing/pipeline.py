from collections.abc import Callable, Iterable
from typing import TypeVar

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


def run_pipeline(
    value: InputT,
    stages: Iterable[Callable[[object], object]],
) -> object:
    """Run ordered processing stages; a raised stage error stops the pipeline."""
    result: object = value
    for stage in stages:
        result = stage(result)
    return result
