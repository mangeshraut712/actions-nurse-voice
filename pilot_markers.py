"""Match the fixed CI fixture even when the agent uses Markdown emphasis."""
import re

_EMPHASIS = re.compile(
    r"(?<!\w)(_{1,3})(httpx|dependency-review|tests/test_client\.py:8)([.,!?;:।…]*)\1(?!\w)",
    re.IGNORECASE,
)


def plain_markers(text):
    return _EMPHASIS.sub(r"\2\3", text)
