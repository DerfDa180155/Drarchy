from .base import SettingsPage


class SoundPage(SettingsPage):
    title = "Sound"
    description = "Choose audio devices and adjust speaker and microphone levels."
    icon = "audio-lines"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        output = self.group("Output")
        self.pending(
            output, "Output device", "Choose where applications play audio.", icon="speaker"
        )
        self.pending(output, "Output volume", "Set the playback level.", icon="volume-2")
        self.pending(output, "Mute output", "Silence audio playback.", icon="volume-off")

        microphone = self.group("Input")
        self.pending(
            microphone, "Input device", "Choose the microphone used by applications.", icon="mic"
        )
        self.pending(
            microphone,
            "Microphone volume",
            "Set the input level for recordings and calls.",
            icon="sliders-vertical",
        )
        self.pending(
            microphone, "Mute microphone", "Silence the selected input device.", icon="mic-off"
        )
