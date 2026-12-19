"""Collect a read-only system snapshot from Linux."""

import os
import platform
import re
import shutil
from pathlib import Path

PROC = Path("/proc")
SYS = Path("/sys")
PCI_DATABASES = (Path("/usr/share/hwdata/pci.ids"), Path("/usr/share/misc/pci.ids"))
PCI_ENTRY = re.compile(r"^(\t?)([0-9a-f]{4})[ \t]+(.+)$", re.MULTILINE)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _entries(path: Path) -> list[Path]:
    try:
        return sorted(path.iterdir())
    except OSError:
        return []


def _fields(text: str) -> list[tuple[str, str]]:
    fields = []
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields.append((key.strip(), value.strip()))
    return fields


def _bytes(value: int) -> str:
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if amount < 1024:
            return f"{amount:g} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} TiB"


def _os_name() -> str:
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        return ""
    return release.get("PRETTY_NAME") or release.get("NAME", "")


def _cpu() -> str:
    fields = _fields(_read(PROC / "cpuinfo"))
    details = list(dict.fromkeys(value for key, value in fields if key == "model name" and value))
    if not details:
        alternate = dict(fields)
        name = alternate.get("Hardware") or alternate.get("Processor")
        if name:
            details.append(name)
    threads = os.cpu_count()
    if threads is not None:
        details.append(f"{threads} logical {'processor' if threads == 1 else 'processors'}")
    return "\n".join(details)


def _memory() -> str:
    total = dict(_fields(_read(PROC / "meminfo"))).get("MemTotal", "").split()
    usable = 0
    if len(total) == 2 and total[0].isdecimal() and total[1] == "kB":
        usable = int(total[0]) * 1024
    sizes = [
        _read(controller / "size_mb")
        for controller in _entries(SYS / "devices/system/edac/mc")
        if re.fullmatch(r"mc\d+", controller.name)
    ]
    if sizes and all(size.isdecimal() for size in sizes):
        installed = sum(map(int, sizes)) * 1024**2
        if installed and installed >= usable:
            return f"{_bytes(installed)} installed"
    return f"{_bytes(usable)} usable" if usable else ""


def _pci_names(devices: set[tuple[str, str]]) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    if not devices:
        return {}, {}
    database = next((data for path in PCI_DATABASES if (data := _read(path))), "")
    vendors = {identifier for identifier, _ in devices}
    vendor_names = {}
    device_names = {}
    vendor = ""
    for match in PCI_ENTRY.finditer(database):
        indent, identifier, label = match.groups()
        if indent:
            if (vendor, identifier) in devices:
                device_names[vendor, identifier] = label
        else:
            vendor = identifier
            if vendor in vendors:
                vendor_names[vendor] = label
    return vendor_names, device_names


def _gpus() -> str:
    devices = {
        Path(os.path.realpath(device))
        for card in _entries(SYS / "class/drm")
        if re.fullmatch(r"card\d+", card.name) and (device := card / "device").is_dir()
    }
    devices.update(
        Path(os.path.realpath(entry))
        for entry in _entries(SYS / "bus/pci/devices")
        if _read(entry / "class").startswith("0x03")
    )
    adapters = []
    for path in sorted(devices):
        properties = dict(
            line.split("=", 1) for line in _read(path / "uevent").splitlines() if "=" in line
        )
        vendor = _read(path / "vendor").removeprefix("0x")
        device = _read(path / "device").removeprefix("0x")
        adapters.append((vendor, device, properties, path))
    vendors, models = _pci_names({(vendor, device) for vendor, device, _, _ in adapters if vendor})
    descriptions = []
    for vendor, device, properties, path in adapters:
        if vendor and device:
            model = models.get((vendor, device), f"PCI {vendor}:{device}")
            name = " ".join(part for part in (vendors.get(vendor), model) if part)
        else:
            name = properties.get("OF_FULLNAME") or properties.get("DRIVER") or path.name
        driver = properties.get("DRIVER")
        if driver and driver != name:
            name += f" ({driver})"
        descriptions.append(name)
    return "\n".join(descriptions)


def _storage() -> str:
    drives = []
    for disk in _entries(SYS / "block"):
        if not (disk / "device").exists() or _read(disk / "removable") != "0":
            continue
        if re.fullmatch(r"mmcblk\d+(boot\d+|rpmb)", disk.name):
            continue
        sectors = _read(disk / "size")
        if sectors.isdecimal() and (count := int(sectors)):
            drives.append(f"{disk.name} · {_bytes(count * 512)}")
    if drives:
        return "\n".join(drives)

    root = Path("/")
    capacities = []
    if root_capacity := _disk_capacity(root):
        capacities.append(f"Root filesystem · {root_capacity}")
    try:
        home = Path.home()
        separate_home = home.stat().st_dev != root.stat().st_dev
    except (OSError, RuntimeError):
        separate_home = False
    if separate_home and (home_capacity := _disk_capacity(home)):
        capacities.append(f"Home filesystem · {home_capacity}")
    return "\n".join(capacities)


def _disk_capacity(path: Path) -> str:
    try:
        total = shutil.disk_usage(path).total
    except OSError:
        return ""
    return _bytes(total) if total else ""


def collect_system_information() -> dict[str, str]:
    """Return display-ready Linux values, with empty strings for unavailable data."""
    host = os.uname()
    dmi = SYS / "class/dmi/id"
    return {
        "hostname": host.nodename,
        "os": _os_name(),
        "kernel": f"{host.sysname} {host.release}",
        "architecture": host.machine,
        "device": " ".join(filter(None, (_read(dmi / "sys_vendor"), _read(dmi / "product_name")))),
        "cpu": _cpu(),
        "gpus": _gpus(),
        "memory": _memory(),
        "disk": _storage(),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP")
        or os.environ.get("XDG_SESSION_DESKTOP", ""),
    }
