#!/usr/bin/env bash
# Drarchy: Link development configuration files from the Git repository into ~/.config.
set -euo pipefail

if (( EUID == 0 )); then
    echo 'Error: Do not run this script with sudo! The links belong in your home directory.' >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_root="$(cd -- "$script_dir/.." && pwd -P)"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"

if [[ ! -d "$repo_root/config/hypr" ]]; then
    echo "Error: $repo_root does not look like the Drarchy repository." >&2
    echo 'Place this script in <Drarchy>/scripts/ and run it from there.' >&2
    exit 1
fi

mkdir -p -- "$config_home"
backup_dir=''

backup_existing() {
    local path="$1" relative backup_path
    relative="${path#"$config_home"/}"
    if [[ -z "$backup_dir" ]]; then
        backup_dir="${XDG_STATE_HOME:-$HOME/.local/state}/drarchy/backups/$(date +%Y%m%d-%H%M%S)-$$"
    fi
    backup_path="$backup_dir/$relative"
    mkdir -p -- "$(dirname -- "$backup_path")"
    mv -- "$path" "$backup_path"
    printf '  Backed up: %s -> %s\n' "$path" "$backup_path"
}

link_one() {
    local source="$1" dest="$2" source_resolved dest_resolved
    if [[ ! -e "$source" ]]; then
        printf '  Skipped (source missing): %s\n' "$source"
        return 0
    fi
    source_resolved="$(readlink -f -- "$source")"
    if [[ -L "$dest" ]]; then
        dest_resolved="$(readlink -f -- "$dest" || true)"
        if [[ "$source_resolved" == "$dest_resolved" ]]; then
            printf '  Already linked correctly: %s\n' "$dest"
            return 0
        fi
    fi
    if [[ -e "$dest" || -L "$dest" ]]; then
        backup_existing "$dest"
    fi
    mkdir -p -- "$(dirname -- "$dest")"
    ln -s -- "$source" "$dest"
    printf '  Linked: %s -> %s\n' "$dest" "$source"
}

# Fish is an exception: fish_variables stays local and must NOT be tracked in Git.
prepare_fish_dir() {
    local fish_home="$config_home/fish" old_target=''
    if [[ -L "$fish_home" ]]; then
        old_target="$(readlink -f -- "$fish_home" || true)"
        backup_existing "$fish_home"
        mkdir -p -- "$fish_home"
        if [[ -n "$old_target" && -f "$old_target/fish_variables" ]]; then
            cp -n -- "$old_target/fish_variables" "$fish_home/fish_variables"
            echo '  Copied existing fish_variables to the local Fish directory.'
        fi
    elif [[ -e "$fish_home" && ! -d "$fish_home" ]]; then
        backup_existing "$fish_home"
        mkdir -p -- "$fish_home"
    else
        mkdir -p -- "$fish_home"
    fi
}

printf 'Repository: %s\nConfig destination: %s\n\n' "$repo_root" "$config_home"

# Entire directories: changes in the repository take effect immediately.
for name in hypr kitty waybar wofi wlogout; do
    link_one "$repo_root/config/$name" "$config_home/$name"
done

# Fish/Starship: link only their main configuration files.
prepare_fish_dir
link_one "$repo_root/config/fish/config.fish" "$config_home/fish/config.fish"
link_one "$repo_root/config/starship/starship.toml" "$config_home/starship.toml"

echo
if [[ -n "$backup_dir" ]]; then
    echo "Backups: $backup_dir"
else
    echo 'No existing configurations needed to be backed up.'
fi
if [[ -n "${STARSHIP_CONFIG:-}" && "$STARSHIP_CONFIG" != "$config_home/starship.toml" ]]; then
    echo "Note: STARSHIP_CONFIG currently points to $STARSHIP_CONFIG instead of $config_home/starship.toml."
fi
echo 'Done. Restart running applications or reload their configurations if needed.'
