import io
from typing import TYPE_CHECKING
from unittest.mock import patch

from prompt_toolkit.application.current import create_app_session
from prompt_toolkit.output.plain_text import PlainTextOutput

from uv_upx.services.collect_dependencies.models import DependencyGroupParsed, DependencySection
from uv_upx.services.dependency_up.ask_interactive_confirmation import ask_interactive_confirmation
from uv_upx.services.dependency_up.models.changes_list import ChangesItem
from uv_upx.services.dependency_up.parse_dependency import parse_dependency

if TYPE_CHECKING:
    import pathlib


def test_interactive_labels_are_literal(tmp_path: pathlib.Path) -> None:
    change = ChangesItem(from_item=parse_dependency("foo>=1"), to_item=parse_dependency("foo>=2"))
    group = DependencyGroupParsed(
        section=DependencySection.DEPENDENCY_GROUPS,
        group_name="dev & <tools>",
        dependencies=[],
        parsed_dependencies=[],
    )
    # A plain text output: the default one needs a real console on Windows, which a CI runner does not have.
    shown = io.StringIO()
    with (
        create_app_session(output=PlainTextOutput(shown)),
        patch("uv_upx.services.dependency_up.ask_interactive_confirmation.choice", return_value=True),
    ):
        assert ask_interactive_confirmation(change, group, tmp_path / "a&b" / "pyproject.toml")

    output = shown.getvalue()
    assert "Parent folder: a&b" in output
    assert "Group: dependency-groups[dev & <tools>]" in output
