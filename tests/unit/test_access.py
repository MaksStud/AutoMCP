import pytest

from auto_mcp.openapi.access import Access
from tests.unit.enrich_helpers import make_tool


@pytest.mark.parametrize(
    ("method", "read_only", "destructive"),
    [("get", True, False), ("post", False, False), ("put", False, True), ("patch", False, True), ("delete", False, True)],
)
def test_client_sees_hints_from_the_method(method: str, read_only: bool, destructive: bool) -> None:
    """Without a saved level the HTTP method decides."""
    shown = make_tool(method=method).model_dump(by_alias=True)

    assert shown["annotations"] == {"readOnlyHint": read_only, "destructiveHint": destructive}


def test_saved_level_wins_over_the_method() -> None:
    """A person may set any level in the file."""
    tool = make_tool(method="post")
    tool.access = Access.READ

    assert tool.model_dump(by_alias=True)["annotations"]["readOnlyHint"] is True
