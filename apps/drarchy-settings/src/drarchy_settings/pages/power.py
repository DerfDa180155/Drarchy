from .base import SettingsPage


def duration_label(seconds: int) -> str:
    if seconds == 0:
        return "Never"
    minutes, remainder = divmod(seconds, 60)
    if remainder:
        return f"{minutes} min {remainder} s" if minutes else f"{remainder} s"
    return f"{minutes} min"


class PowerPage(SettingsPage):
    title = "Power"
    description = "Manage screen locking, idle timeouts, and the power profile."
    icon = "power"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        idle = self.group("Idle & screen lock")
        initial = self.state.settings.power.lock_timeout
        lock_enabled = self.row(
            idle,
            "Automatic screen lock",
            "Lock the session when idle.",
            self.toggle("power.lock_enabled", default=bool(initial)),
            icon="lock",
        )
        self._lock_time = self.row(
            idle,
            "Lock after",
            "Time before the session locks.",
            self.combo(
                "power.lock_delay",
                [(duration_label(n), n) for n in sorted({60, 120, 600, 900, initial} - {0})],
                default=initial,
            ),
            icon="timer",
        )
        self._lock_time.setEnabled(lock_enabled.isChecked())
        lock_enabled.toggled.connect(self._lock_time.setEnabled)
        lock_enabled.toggled.connect(self._update_lock)
        self._lock_time.currentIndexChanged.connect(
            lambda: self._update_lock(lock_enabled.isChecked())
        )

        for key, title, description, times, icon in (
            (
                "display_timeout",
                "Screen timeout",
                "Turn off the display after this idle time.",
                (0, 60, 120, 300, 600, 900),
                "monitor-off",
            ),
            (
                "suspend_timeout",
                "Suspend timeout",
                "Suspend the session after this idle time.",
                (0, 600, 900, 2700, 3600),
                "moon",
            ),
        ):
            key = f"power.{key}"
            choices = [(duration_label(n), n) for n in sorted({*times, self.state.value(key)})]
            self.row(idle, title, description, self.combo(key, choices), icon=icon)

        profile = self.group("Power profile")
        self.pending(profile, "Power mode", "Balance power usage and responsiveness.", icon="gauge")

    def _update_lock(self, enabled: bool) -> None:
        self.state.set_value("power.lock_timeout", self._lock_time.currentData() if enabled else 0)
