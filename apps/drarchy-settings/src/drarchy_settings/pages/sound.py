from .base import SettingsPage


class SoundPage(SettingsPage):
    title = "Sound"
    description = "Choose audio devices and adjust speaker and microphone levels."
    icon = "settings"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        output = self.group("Output")
        self.pending(output, "Output device", "Choose where applications play audio.")
        self.pending(output, "Output volume", "Set the playback level.")
        self.pending(output, "Mute output", "Silence audio playback.")

        microphone = self.group("Input")
        self.pending(microphone, "Input device", "Choose the microphone used by applications.")
        self.pending(
            microphone, "Microphone volume", "Set the input level for recordings and calls."
        )
        self.pending(microphone, "Mute microphone", "Silence the selected input device.")
