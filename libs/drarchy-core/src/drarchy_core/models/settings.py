"""Typed models for Drarchy's user settings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from drarchy_core.exceptions import ConfigValidationError


def _section(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ConfigValidationError(f"Setting section {key!r} must be a table")
    return value


def _string(data: dict[str, Any], key: str, default: str, path: str) -> str:
    value = data.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise ConfigValidationError(f"Setting {path!r} must be a non-empty string")
    return value


def _boolean(data: dict[str, Any], key: str, default: bool, path: str) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise ConfigValidationError(f"Setting {path!r} must be a boolean")
    return value


def _integer(data: dict[str, Any], key: str, default: int, path: str, *, minimum: int = 0) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigValidationError(f"Setting {path!r} must be an integer >= {minimum}")
    return value


@dataclass(frozen=True, slots=True)
class AppearanceSettings:
    """Appearance-related user settings."""

    theme: str = "drarchy-midnight"


@dataclass(frozen=True, slots=True)
class DesktopSettings:
    """Window manager behavior controlled by the user."""

    layout: str = "dwindle"
    animations: bool = True


@dataclass(frozen=True, slots=True)
class KeyboardSettings:
    """Keyboard settings."""

    layout: str = "de"


@dataclass(frozen=True, slots=True)
class MouseSettings:
    """Pointer settings."""

    sensitivity: int | float = 0


@dataclass(frozen=True, slots=True)
class TouchpadSettings:
    """Touchpad settings."""

    natural_scroll: bool = False


@dataclass(frozen=True, slots=True)
class InputSettings:
    """Input device settings."""

    keyboard: KeyboardSettings = field(default_factory=KeyboardSettings)
    mouse: MouseSettings = field(default_factory=MouseSettings)
    touchpad: TouchpadSettings = field(default_factory=TouchpadSettings)


@dataclass(frozen=True, slots=True)
class PowerSettings:
    """Idle power-management timeouts in seconds."""

    lock_timeout: int = 300
    display_timeout: int = 330
    suspend_timeout: int = 1800


@dataclass(frozen=True, slots=True)
class UpdateSettings:
    """Update-check behavior."""

    automatic_check: bool = True
    check_interval_hours: int = 24
    notifications: bool = True


@dataclass(frozen=True, slots=True)
class ApplicationSettings:
    """Preferred desktop applications."""

    terminal: str = "kitty"
    file_manager: str = "dolphin"
    browser: str = "firefox"
    launcher: str = "wofi"


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated representation of ``settings.toml`` known fields."""

    schema_version: int = 1
    appearance: AppearanceSettings = field(default_factory=AppearanceSettings)
    desktop: DesktopSettings = field(default_factory=DesktopSettings)
    input: InputSettings = field(default_factory=InputSettings)
    power: PowerSettings = field(default_factory=PowerSettings)
    updates: UpdateSettings = field(default_factory=UpdateSettings)
    applications: ApplicationSettings = field(default_factory=ApplicationSettings)

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any]) -> Settings:
        """Validate known settings and construct an immutable model."""

        schema_version = mapping.get("schema_version", 1)
        if isinstance(schema_version, bool) or schema_version != 1:
            raise ConfigValidationError("Setting 'schema_version' must be integer 1")

        appearance = _section(mapping, "appearance")
        desktop = _section(mapping, "desktop")
        input_data = _section(mapping, "input")
        keyboard = _section(input_data, "keyboard")
        mouse = _section(input_data, "mouse")
        touchpad = _section(input_data, "touchpad")
        power = _section(mapping, "power")
        updates = _section(mapping, "updates")
        applications = _section(mapping, "applications")

        sensitivity = mouse.get("sensitivity", 0)
        if isinstance(sensitivity, bool) or not isinstance(sensitivity, (int, float)):
            raise ConfigValidationError("Setting 'input.mouse.sensitivity' must be a number")
        if not -1.0 <= sensitivity <= 1.0:
            raise ConfigValidationError(
                "Setting 'input.mouse.sensitivity' must be between -1.0 and 1.0"
            )

        return cls(
            schema_version=1,
            appearance=AppearanceSettings(
                theme=_string(appearance, "theme", "drarchy-midnight", "appearance.theme")
            ),
            desktop=DesktopSettings(
                layout=_string(desktop, "layout", "dwindle", "desktop.layout"),
                animations=_boolean(desktop, "animations", True, "desktop.animations"),
            ),
            input=InputSettings(
                keyboard=KeyboardSettings(
                    layout=_string(keyboard, "layout", "de", "input.keyboard.layout")
                ),
                mouse=MouseSettings(sensitivity=sensitivity),
                touchpad=TouchpadSettings(
                    natural_scroll=_boolean(
                        touchpad,
                        "natural_scroll",
                        False,
                        "input.touchpad.natural_scroll",
                    )
                ),
            ),
            power=PowerSettings(
                lock_timeout=_integer(power, "lock_timeout", 300, "power.lock_timeout"),
                display_timeout=_integer(power, "display_timeout", 330, "power.display_timeout"),
                suspend_timeout=_integer(power, "suspend_timeout", 1800, "power.suspend_timeout"),
            ),
            updates=UpdateSettings(
                automatic_check=_boolean(
                    updates, "automatic_check", True, "updates.automatic_check"
                ),
                check_interval_hours=_integer(
                    updates,
                    "check_interval_hours",
                    24,
                    "updates.check_interval_hours",
                    minimum=1,
                ),
                notifications=_boolean(updates, "notifications", True, "updates.notifications"),
            ),
            applications=ApplicationSettings(
                terminal=_string(applications, "terminal", "kitty", "applications.terminal"),
                file_manager=_string(
                    applications,
                    "file_manager",
                    "dolphin",
                    "applications.file_manager",
                ),
                browser=_string(applications, "browser", "firefox", "applications.browser"),
                launcher=_string(applications, "launcher", "wofi", "applications.launcher"),
            ),
        )

    def to_mapping(self) -> dict[str, Any]:
        """Return a plain nested mapping suitable for TOML serialization."""

        return asdict(self)


DEFAULT_SETTINGS = Settings().to_mapping()
