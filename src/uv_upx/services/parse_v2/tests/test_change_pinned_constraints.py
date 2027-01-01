from typing import TYPE_CHECKING

from uv_upx.services.parse_v2.change_pinned_constraints import change_pinned_constraints
from uv_upx.services.parse_v2.collect_dependencies import collect_top_level_dependencies

if TYPE_CHECKING:
    import pathlib


def test_a_wildcard_pin_is_not_relaxed(tmp_path: pathlib.Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    before = """[project]
name = "demo"
version = "0.1.0"
dependencies = ["foo==1.2.*", "bar==3.0"]
"""
    _ = pyproject.write_text(before)

    change_pinned_constraints(collect_top_level_dependencies(project_root_path=tmp_path))

    # `>=1.2.*` is not a valid constraint.
    assert pyproject.read_text() == before.replace("bar==", "bar>=")
