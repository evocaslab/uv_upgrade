from typing import TYPE_CHECKING

from uv_upx.services.collect_top_level_dependencies.collect_top_level_dependencies import collect_top_level_dependencies

if TYPE_CHECKING:
    import pathlib

    import pytest

PYPROJECT = """[project]
name = "demo"
version = "0.1.0"
dependencies = [
    "httpx>=1.0",
    "pydantic>=2.0; python_version >= '3.10'",
    "rich",
]
"""


def test_collect_lists_all_dependencies(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text(PYPROJECT)

    collect_top_level_dependencies(project_root_path=tmp_path)

    captured = capsys.readouterr()
    assert captured.out == "\n".join(
        (
            pyproject.as_uri(),
            "  project.dependencies:",
            "    httpx>=1.0",
            "    pydantic>=2.0; python_version >= '3.10'",
            "    rich",
            "----------",
            "====================",
            "",
        ),
    )


def test_collect_only_special_cases(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text(PYPROJECT)

    collect_top_level_dependencies(project_root_path=tmp_path, only_special_cases=True)

    captured = capsys.readouterr()
    assert captured.out == "\n".join(
        (
            pyproject.as_uri(),
            "  project.dependencies:",
            "    pydantic>=2.0; python_version >= '3.10'",
            "    rich",
            "----------",
            "====================",
            "",
        ),
    )
