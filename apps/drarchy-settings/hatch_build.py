"""Include the repository license in package artifacts."""

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        if (root / "LICENSE").is_file():
            return  # Hatchling picks up the license bundled in the source archive.

        license_file = root.parent.parent / "LICENSE"
        if not license_file.is_file():
            raise FileNotFoundError(f"Repository license not found: {license_file}")
        destination = "LICENSE" if self.target_name == "sdist" else "drarchy_settings/LICENSE"
        build_data["force_include"][str(license_file)] = destination
