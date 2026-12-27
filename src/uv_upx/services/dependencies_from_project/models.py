from typing import NewType

from pydantic import Field, PrivateAttr, RootModel

from uv_upx.services.package_name import PackageName

Version = NewType("Version", str)

type DependenciesRegistryInternal = dict[PackageName, Version]


class DependenciesRegistry(RootModel[DependenciesRegistryInternal]):
    """Registry of dependencies with their versions.

    Source of truth for the dependencies.
    """

    root: DependenciesRegistryInternal = Field(default_factory=dict)

    _forked: dict[PackageName, list[Version]] = PrivateAttr(default_factory=dict[PackageName, list[Version]])

    def add_locked(self, name: PackageName, version: Version) -> None:
        """Add one entry of the lock file. Of a package locked at several versions, `root` keeps the last."""
        known = self.root.get(name)
        if known is not None and known != version:
            versions = self._forked.setdefault(name, [known])
            if version not in versions:
                versions.append(version)
        self.root[name] = version

    def get_forked_versions(self, name: PackageName) -> list[Version]:
        """The versions of a package that is locked at several (by markers or conflicting groups), else nothing."""
        return self._forked.get(name, [])

    def __getitem__(self, item: PackageName) -> Version:
        return self.root[item]

    def __setitem__(self, key: PackageName, value: Version) -> None:
        self.root[key] = value
