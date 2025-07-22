"""
Interface with ADB.
"""

import shutil
import subprocess


def set_location(
    latitude: float, longitude: float, altitude: float | None = None
) -> None:
    """
    Set location using ADB.

    See https://developer.android.com/studio/run/emulator-console.
    """
    adb = shutil.which("adb")
    assert adb is not None

    args = [adb, "emu", "geo", "fix", f"{longitude}", f"{latitude}"]
    if altitude is not None:
        args.append(f"{altitude}")

    subprocess.run(
        args,
        check=True,
        capture_output=True,
    )
