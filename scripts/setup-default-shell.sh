#!/usr/bin/env bash
# Drarchy: Set Fish as the default login shell for the current user.
set -euo pipefail

if (( EUID == 0 )); then
    echo 'Error: Run this script as a regular user, not with sudo.' >&2
    exit 1
fi

if ! command -v fish >/dev/null 2>&1; then
    echo 'Error: Fish is not installed.' >&2
    exit 1
fi

if ! command -v chsh >/dev/null 2>&1; then
    echo 'Error: chsh was not found.' >&2
    exit 1
fi

fish_path="$(command -v fish)"
user_name="$(id -un)"

if ! grep -Fxq -- "$fish_path" /etc/shells; then
    echo "Error: $fish_path is not listed in /etc/shells." >&2
    echo 'Check the Fish installation and /etc/shells before changing your shell.' >&2
    exit 1
fi

current_shell="$(getent passwd "$user_name" | cut -d: -f7)"
if [[ -z "$current_shell" ]]; then
    echo "Error: Could not determine the login shell for $user_name." >&2
    exit 1
fi

if [[ "$current_shell" == "$fish_path" ]]; then
    echo "Fish is already the default shell for $user_name ($fish_path)."
    exit 0
fi

printf 'Current default shell: %s\nNew default shell:     %s\n' "$current_shell" "$fish_path"
echo "Setting Fish as the default shell for $user_name ..."
chsh -s "$fish_path"

echo 'Done. Log out and log back in for the new default shell to take effect.'
echo "Verify: getent passwd \"\$USER\" | cut -d: -f7"
