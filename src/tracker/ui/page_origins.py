"""Pure mapping from a known navigation origin to its page source."""


FIRMS_ORIGIN_PAGE_KEY = "firms_origin_page"

_ORIGIN_PAGE_SOURCES = {
    "todo": "todo_page.py",
    "monitoring": "monitoring_page.py",
}


def page_source_for_origin(origin: object) -> str | None:
    """Return a known page source for an origin, or None for unknown values."""
    if not isinstance(origin, str):
        return None
    return _ORIGIN_PAGE_SOURCES.get(origin)
