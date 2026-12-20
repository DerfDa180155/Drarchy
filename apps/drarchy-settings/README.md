# Drarchy Settings

Drarchy Settings is the native settings application for the Drarchy Linux distribution. It
uses the defaults defined in Drarchy Core and the widgets, spacing, fonts, and icons from Drarchy UI.
Theme discovery uses Drarchy's system and user theme directories and includes bundled Midnight.
An editable checkout also exposes the themes in the repository.

Most changes stay in the application session. **Network** and **Bluetooth** apply changes to
the running system. Fields marked **Coming soon** are awaiting system integration.

## Install and run

From the repository root, using Python 3.11 or newer:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ./libs/drarchy-core -e ./libs/drarchy-ui -e './apps/drarchy-settings[dev]'
drarchy-settings
```

You can also start the installed app with `python -m drarchy_settings`. Use **Ctrl+F** to search
for settings, and **Enter** to open the first result.

On the **Status Bar** page, use each module's dropdown to move it to the left, center, or
right section. Drag the handle to the left of the module name to place it between other
modules. You can also focus the handle and use the up and down arrow keys.

The **System Information** page shows the Linux host, CPU, GPU, RAM and storage capacities,
and displays. It reads these details when you open the page.

## Network and Bluetooth on Arch Linux

The Drarchy package list includes `networkmanager`, `polkit`, and `bluez`. On an Arch installation
using NetworkManager for its interfaces, enable both system services:

```sh
sudo systemctl enable --now NetworkManager.service bluetooth.service
```

Run Drarchy Settings as your regular desktop user. The **Network** tab scans and connects to Wi-Fi,
manages saved profiles and Ethernet links, and shows interface addresses. New Wi-Fi profiles support
open, Enhanced Open, and WPA Personal networks. Existing compatible NetworkManager profiles can
also be used for enterprise networks. The **Bluetooth** tab can select and power an adapter, scan,
pair with on-screen PIN or passkey prompts, connect, disconnect, and forget devices. Both tabs
display an unavailable state if their service or hardware is missing.

Build the standalone package with `python -m build apps/drarchy-settings`. Install the wheel
alongside the Drarchy Core and Drarchy UI wheels from this repository when those dependencies
are unavailable from your package index.

The wheel and source archive include the [repository's MIT license](../../LICENSE).

## Development

`SettingsState` holds local values and exposes a validated Core snapshot for modeled settings.
Each page builds its controls with the shared widgets. The initial Waybar module order follows
[`config/waybar/layout.jsonc`](../../config/waybar/layout.jsonc).

```sh
QT_QPA_PLATFORM=offscreen python -m pytest apps/drarchy-settings/tests
ruff check apps/drarchy-settings
```
