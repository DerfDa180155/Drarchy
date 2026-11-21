#!/usr/bin/env bash
# Installs the Arch packages listed in packages/packages-installed.txt
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
PACKAGE_FILE="$REPO_DIR/packages/packages-installed.txt"
MODE="install"

usage() {
    cat <<'USAGE'
Usage: ./scripts/install-packages.sh [--list | --dry-run] [--file PATH]

  (no option)     Install packages from the text file using pacman
  --list          Display the loaded package names only
  --dry-run       Show the packages and command without running it
  --file PATH     Use a different package list (including future sublists)
  -h, --help      Show this help message

Installation performs a single full Arch system upgrade:
  sudo pacman -Syu --needed <packages>

Note: This script installs packages only from configured
pacman repositories, not from the AUR. It affects the current system.
USAGE
}

while (($#)); do
    case "$1" in
        --list) MODE="list"; shift ;;
        --dry-run) MODE="dry-run"; shift ;;
        --file)
            if (($# < 2)); then echo "Missing file path after --file" >&2; exit 2; fi
            PACKAGE_FILE="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [[ ! -f "$PACKAGE_FILE" ]]; then
    echo "Package list not found: $PACKAGE_FILE" >&2
    exit 1
fi

# Allow comments, blank lines, and duplicates; reject invalid package names.
declare -a packages=()
declare -A seen=()
line_number=0
while IFS= read -r line || [[ -n "$line" ]]; do
    ((line_number+=1))
    line="${line%%#*}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" ]] && continue
    if [[ ! "$line" =~ ^[a-zA-Z0-9@._+-]+$ || "$line" == -* ]]; then
        echo "Invalid package name in $PACKAGE_FILE:$line_number: $line" >&2
        exit 1
    fi
    if [[ -z "${seen[$line]+x}" ]]; then
        packages+=("$line")
        seen[$line]=1
    fi
done < "$PACKAGE_FILE"

if ((${#packages[@]} == 0)); then
    echo "No packages found in $PACKAGE_FILE." >&2
    exit 1
fi

printf 'Package list: %s\n' "$PACKAGE_FILE"
printf 'Packages: %s\n' "${#packages[@]}"

if [[ "$MODE" == "list" || "$MODE" == "dry-run" ]]; then
    printf '  %s\n' "${packages[@]}"
fi

if [[ "$MODE" == "list" ]]; then exit 0; fi

if ((EUID == 0)); then
    cmd=(pacman -Syu --needed "${packages[@]}")
else
    cmd=(sudo pacman -Syu --needed "${packages[@]}")
fi

if [[ "$MODE" == "dry-run" ]]; then
    printf '\nWould run:\n'
    printf ' %q' "${cmd[@]}"
    printf '\n'
    exit 0
fi

if ! command -v pacman >/dev/null 2>&1; then
    echo "Error: pacman was not found." >&2
    exit 1
fi
if ((EUID != 0)) && ! command -v sudo >/dev/null 2>&1; then
    echo "Error: sudo is not installed." >&2
    exit 1
fi

printf '\nInstalling packages and updating the system with pacman ...\n'
if "${cmd[@]}"; then
    echo "Done. Packages installed successfully."
else
    echo "Package installation failed. Check package names and repositories." >&2
    exit 1
fi
