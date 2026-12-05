"""Include the canonical theme in wheels and source archives."""

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

RESOURCE = "src/drarchy_core/resources/drarchy-midnight/theme.toml"


class CustomBuildHook(BuildHookInterface):
    """Include the repository theme when building from a checkout."""

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        """Map the canonical theme to its package-resource location."""
        root = Path(self.root)
        if (root / RESOURCE).is_file():
            return  # The source archive already contains the resource.
        source = root.parent.parent / "themes" / "drarchy-midnight" / "theme.toml"
        if not source.is_file():
            raise FileNotFoundError(f"Canonical Drarchy theme not found: {source}")
        build_data["force_include"][str(source)] = RESOURCE
