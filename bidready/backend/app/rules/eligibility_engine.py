from collections.abc import Iterable


def all_mandatory_conditions_met(
    conditions: Iterable[bool],
) -> bool:
    """Evaluate explicit mandatory conditions without AI interpretation."""
    return all(conditions)
