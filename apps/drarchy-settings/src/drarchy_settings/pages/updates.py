from .base import SettingsPage


class UpdatesPage(SettingsPage):
    title = "Updates"
    description = "Choose when Drarchy checks for updates and shows notifications."
    icon = "cloud-download"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        preferences = self.group("Update preferences")
        auto = self.row(
            preferences,
            "Automatic update checks",
            "Check for updates on a schedule.",
            self.toggle("updates.automatic_check"),
            icon="calendar-clock",
        )
        hours = self.state.settings.updates.check_interval_hours
        intervals = [
            (f"Every {n} hours" if n != 1 else "Every hour", n)
            for n in sorted({1, 6, 12, 48, 168, hours})
        ]
        interval = self.row(
            preferences,
            "Check interval",
            "Time between automatic checks.",
            self.combo("updates.check_interval_hours", intervals),
            icon="clock",
        )
        interval.setEnabled(auto.isChecked())
        auto.toggled.connect(interval.setEnabled)
        self.row(
            preferences,
            "Update notifications",
            "Show an alert when updates are available.",
            self.toggle("updates.notifications"),
            icon="bell-ring",
        )
        manual = self.group("Update status")
        self.pending(
            manual, "Manual update check", "Check for available updates.", icon="package-search"
        )
