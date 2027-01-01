import pytest

from uv_upx.services.dependency_up.models.dependency_parsed import DependencyParsed, VersionConstraint
from uv_upx.services.dependency_up.parse_dependency import parse_dependency
from uv_upx.services.package_name import PackageName


@pytest.mark.parametrize(
    ("dependency_string", "expected"),
    [
        (  # Only name
            "foo",
            DependencyParsed(
                package_name=PackageName("foo"),
            ),
        ),
        #
        (  # Simple version constraint
            "foo>=32.0",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="32.0",
                    ),
                ],
            ),
        ),
        (  # Simple version constraint
            "foo<=32.0",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator="<=",
                        version="32.0",
                    ),
                ],
            ),
        ),
        (  # Multiple version constraints
            "foo[bla,xyz]>=32.0,!=33,<34;python_version<'3.11'",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="32.0",
                    ),
                    VersionConstraint(
                        operator="!=",
                        version="33",
                    ),
                    VersionConstraint(
                        operator="<",
                        version="34",
                    ),
                ],
                extras=["bla", "xyz"],
                marker="python_version<'3.11'",
            ),
        ),
        (  # Multiple version constraints
            'foo[bla,xyz] >=32.0, !=33, <34 ;python_version<"3.11"',
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="32.0",
                    ),
                    VersionConstraint(
                        operator="!=",
                        version="33",
                    ),
                    VersionConstraint(
                        operator="<",
                        version="34",
                    ),
                ],
                extras=["bla", "xyz"],
                marker='python_version<"3.11"',
            ),
        ),
        (  # Single not-equal constraint
            "foo!=2.0",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator="!=",
                        version="2.0",
                    ),
                ],
            ),
        ),
        (  # Lower bound with not-equal constraint
            "foo>=1,!=1.5",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="1",
                    ),
                    VersionConstraint(
                        operator="!=",
                        version="1.5",
                    ),
                ],
            ),
        ),
        (  # A single version with an epoch
            "foo>=1!2.0",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="1!2.0",
                    ),
                ],
            ),
        ),
        (  # A version with an epoch
            "foo>=1!2.0,!=1!3.0",
            DependencyParsed(
                package_name=PackageName("foo"),
                version_constraints=[
                    VersionConstraint(
                        operator=">=",
                        version="1!2.0",
                    ),
                    VersionConstraint(
                        operator="!=",
                        version="1!3.0",
                    ),
                ],
            ),
        ),
    ],
)
def test_parse_dependency(
    dependency_string: str,
    expected: DependencyParsed,
) -> None:
    result = parse_dependency(dependency_string)
    assert result == expected


@pytest.mark.parametrize(
    "dependency_string",
    [
        "foo>=1!2.0",
        "foo>=1!2.0,!=1!3.0",
        "foo!=2.0",
        "foo>=1,!=1.5",
    ],
)
def test_parse_dependency_round_trip(dependency_string: str) -> None:
    assert parse_dependency(dependency_string).get_full_spec() == dependency_string


def test_parse_dependency_rejects_missing_comma_before_not_equal() -> None:
    with pytest.raises(ValueError, match="Invalid version constraint"):
        _ = parse_dependency("foo>=1!=1.5")
