import os
from pathlib import Path
from types import SimpleNamespace

from drarchy_ui import DrarchyIconButton
from PySide6.QtCore import Qt

from drarchy_settings import system_information as linux
from drarchy_settings.pages import system_information as page_module


def _write(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_collects_linux_hardware_and_capacity(tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    sys = tmp_path / "sys"
    database = tmp_path / "pci.ids"
    monkeypatch.setattr(linux, "PROC", proc)
    monkeypatch.setattr(linux, "SYS", sys)
    monkeypatch.setattr(linux, "PCI_DATABASES", (database,))
    monkeypatch.setattr(linux.os, "cpu_count", lambda: 8)

    _write(proc, "cpuinfo", "processor\t: 0\nmodel name\t: Test CPU\nmodel name\t: Test CPU")
    _write(proc, "meminfo", "MemTotal: 8388608 kB\nMemAvailable: 4194304 kB")
    _write(sys, "class/dmi/id/sys_vendor", "Test vendor")
    _write(sys, "class/dmi/id/product_name", "Test machine")
    _write(tmp_path, "pci.ids", "1234  Vendor\n\t1abc  GPU\n\t\t5678 9abc  Subsystem")
    pci = sys / "bus/pci/devices/0000:01:00.0"
    _write(pci, "class", "0x030000")
    _write(pci, "vendor", "0x1234")
    _write(pci, "device", "0x1abc")
    _write(pci, "uevent", "DRIVER=amdgpu")
    drm = sys / "class/drm/card0"
    drm.mkdir(parents=True)
    (drm / "device").symlink_to(pci, target_is_directory=True)
    (sys / "block/nvme0n1/device").mkdir(parents=True)
    _write(sys, "block/nvme0n1/removable", "0")
    _write(sys, "block/nvme0n1/size", "2097152000")
    _write(sys, "block/loop0/removable", "0")
    _write(sys, "block/loop0/size", "2097152")
    (sys / "block/sda/device").mkdir(parents=True)
    _write(sys, "block/sda/removable", "1")
    _write(sys, "block/sda/size", "4194304")

    values = linux.collect_system_information()
    assert values["cpu"] == "Test CPU\n8 logical processors"
    assert values["device"] == "Test vendor Test machine"
    assert values["gpus"] == "Vendor GPU (amdgpu)"
    assert values["memory"] == "8.0 GiB usable"
    assert values["disk"] == "nvme0n1 · 1000.0 GiB"

    database.unlink()
    assert linux.collect_system_information()["gpus"] == "PCI 1234:1abc (amdgpu)"
    (proc / "meminfo").unlink()
    assert linux.collect_system_information()["memory"] == ""

    _write(proc, "meminfo", "MemTotal: 15728640 kB\nMemAvailable: 5242880 kB")
    _write(sys, "devices/system/edac/mc/mc0/size_mb", "8192")
    _write(sys, "devices/system/edac/mc/mc1/size_mb", "8192")
    assert linux.collect_system_information()["memory"] == "16.0 GiB installed"


def test_storage_falls_back_to_total_filesystem_capacity(tmp_path, monkeypatch):
    monkeypatch.setattr(linux, "SYS", tmp_path)
    monkeypatch.setattr(Path, "home", lambda: Path("/"))
    monkeypatch.setattr(
        linux.shutil, "disk_usage", lambda path: SimpleNamespace(total=100 * 1024**3)
    )
    assert linux.collect_system_information()["disk"] == "Root filesystem · 100.0 GiB"


def test_system_information_reads_local_host_when_opened(window, monkeypatch):
    window.sidebar.set_current_index(len(window.pages) - 1)
    page = window.stack.currentWidget()
    assert page.title == "System Information"
    assert {entry.group for entry in page.entries} == {
        "System",
        "Hardware",
        "Memory & storage",
        "Desktop",
    }
    values = {entry.title: entry.row.control for entry in page.entries}
    assert set(values) == {
        "Hostname",
        "Operating system",
        "Kernel version",
        "Architecture",
        "Device model",
        "CPU",
        "GPU",
        "Memory (RAM)",
        "Storage capacity",
        "Desktop environment",
        "Displays",
    }
    host = os.uname()
    assert values["Hostname"].text() == host.nodename
    assert values["Kernel version"].text() == f"{host.sysname} {host.release}"
    assert values["Memory (RAM)"].text() != "Coming soon"
    assert page.findChild(DrarchyIconButton) is None

    window.sidebar.set_current_index(0)
    monkeypatch.setattr(page_module, "collect_system_information", lambda: {"hostname": "new-host"})
    window.sidebar.set_current_index(len(window.pages) - 1)
    assert values["Hostname"].text() == "new-host"
    assert values["GPU"].text() == "Unavailable"
    assert values["Hostname"].textFormat() == Qt.TextFormat.PlainText


def test_system_information_values_use_available_width(window, qtbot, monkeypatch):
    gpu_name = "AMD Radeon RX 7900 XTX (amdgpu)"
    monkeypatch.setattr(page_module, "collect_system_information", lambda: {"gpus": gpu_name})
    window.resize(720, 400)
    window.sidebar.set_current_index(len(window.pages) - 1)
    page = window.stack.currentWidget()
    gpu = next(entry.row.control for entry in page.entries if entry.title == "GPU")

    text_width = gpu.fontMetrics().horizontalAdvance(gpu_name)
    qtbot.waitUntil(lambda: gpu.width() >= text_width)
    compact_width = gpu.width()
    window.resize(1100, 750)
    qtbot.waitUntil(lambda: gpu.width() > compact_width)
