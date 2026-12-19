"""Settings values for a single window session."""

from typing import Any

from drarchy_core.models.settings import Settings


class SettingsState:
    """Keep Core defaults and UI-only values in memory."""

    def __init__(self) -> None:
        self._values = Settings().to_mapping()

    def value(self, key: str, default: Any = None) -> Any:
        current = self._values
        parts = key.split(".")
        for part in parts[:-1]:
            current = current.get(part, {})
        return current.get(parts[-1], default)

    def set_value(self, key: str, value: Any) -> None:
        current = self._values
        parts = key.split(".")
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = value

    @property
    def settings(self) -> Settings:
        """Return the Core-modeled values as a validated snapshot."""
        return Settings.from_mapping(self._values)
