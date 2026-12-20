"""Check the icon resources in the built source and binary distributions."""

import subprocess
import sys
from pathlib import Path
from tarfile import open as open_tar
from zipfile import ZipFile


def test_icon_assets_ship_in_wheel_and_sdist(tmp_path):
    project = Path(__file__).resolve().parents[1]
    icon_path = "drarchy_ui/assets/icons/"
    source_icon_path = f"src/{icon_path}"
    expected = {asset.name: asset.read_bytes() for asset in (project / source_icon_path).iterdir()}
    licenses = ("LICENSE-Lucide", "LICENSE-Feather")
    assert all(name in expected for name in licenses)

    result = subprocess.run(
        [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(tmp_path), str(project)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    (sdist_path,) = tmp_path.glob("*.tar.gz")
    with open_tar(sdist_path) as sdist:
        root = sdist_path.name.removesuffix(".tar.gz")
        prefix = f"{root}/{source_icon_path}"
        assets = {}
        for member in sdist.getmembers():
            if member.isfile() and member.name.startswith(prefix):
                with sdist.extractfile(member) as asset:
                    assets[member.name.removeprefix(prefix)] = asset.read()
        assert assets == expected

    (wheel_path,) = tmp_path.glob("*.whl")
    with ZipFile(wheel_path) as wheel:
        assets = {
            entry.removeprefix(icon_path): wheel.read(entry)
            for entry in wheel.namelist()
            if entry.startswith(icon_path) and not entry.endswith("/")
        }
        assert assets == expected
        (metadata,) = (entry for entry in wheel.namelist() if entry.endswith(".dist-info/METADATA"))
        dist_info = metadata.removesuffix("/METADATA")
        for name in licenses:
            assert wheel.read(f"{dist_info}/licenses/{source_icon_path}{name}") == expected[name]
