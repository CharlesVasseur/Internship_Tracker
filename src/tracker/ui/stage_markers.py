"""Display labels for application stages in the Firms table."""

from tracker.models import APPLICATION_STAGES


STAGE_MARKERS: dict[str, str] = {
    "To research": "",
    "Contacted": "\U0001F535",
    "Applied": "\U0001F7E2",
    "Online assessment": "\U0001F7E1",
    "Online interview": "\U0001F7E1",
    "In-person interview": "\U0001F7E1",
    "Offer": "\U0001F7E3",
    "Rejected": "\U0001F534",
}


def stage_label(stage: object) -> str:
    """Return a display label without changing the underlying stage value."""
    if not isinstance(stage, str) or stage not in APPLICATION_STAGES:
        return str(stage)
    marker = STAGE_MARKERS[stage]
    return f"{marker} {stage}" if marker else stage
