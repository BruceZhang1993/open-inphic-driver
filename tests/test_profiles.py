from unittest.mock import patch

import pytest

from open_inphic import profiles
from open_inphic.hid import DeviceError
from test_features import FakeMouse


def test_round_trip_and_restore(tmp_path):
    mouse = FakeMouse()
    original = profiles.snapshot(mouse.state())
    path = profiles.profile_path(tmp_path, "办公")
    profiles.save(path, original)
    mouse.set_dpi(900, 7)
    mouse.set_slot(7, 1)
    mouse.set_rate(500, 2)
    mouse.set_usb_rate(125, 0)
    mouse.set_mode(2)
    mouse.set_led(direction=1)
    mouse.set_advance(bluetooth_sleep=3, line_correct=True)
    profiles.apply(mouse, profiles.read(path))
    assert profiles.snapshot(mouse.state()) == original
    assert mouse.calls.index(("slot", 3, 1)) < mouse.calls.index(("disable", 7))


def test_single_mode_preserves_shared_settings():
    mouse = FakeMouse()
    data = profiles.snapshot(mouse.state())
    data["led"]["direction"] = 1
    data["levels"][0] = 1
    data["usb"][0] = 1
    profiles.apply(mouse, data, 3)
    assert mouse.settings.mode == 0
    assert mouse.settings.levels == (2, 2, 2, 1)
    assert mouse.settings.usb_rates == (3, 3, 3, 1)
    assert mouse.settings.wireless_rates == (0, 3, 3, 0)
    assert mouse.settings.led.direction == 0


@pytest.mark.parametrize("key,value", [
    ("version", True), ("fwid", 42), ("dpi", [123] * 8), ("levels", [7] * 4),
    ("usb", [False] * 4), ("advance", {}), ("led", None),
])
def test_rejected_before_write(key, value):
    mouse = FakeMouse()
    data = profiles.snapshot(mouse.state())
    data["mode"] = 2
    data[key] = value
    with pytest.raises((DeviceError, ValueError)):
        profiles.apply(mouse, data)
    assert not mouse.calls


def test_failure_stops_later_writes():
    mouse = FakeMouse()
    data = profiles.snapshot(mouse.state())
    data["mode"] = 3
    data["levels"][0] = 1
    data["usb"][0] = 1
    with patch.object(mouse, "set_usb_rate", side_effect=OSError("offline")):
        with pytest.raises(DeviceError, match="部分应用"):
            profiles.apply(mouse, data)
    assert mouse.calls == [("slot", 2, 0)]


def test_invalid_files(tmp_path):
    with pytest.raises(ValueError):
        profiles.profile_path(tmp_path, "../unsafe")
    path = tmp_path / "bad.json"
    path.write_bytes(b" " * 16385)
    with pytest.raises(ValueError):
        profiles.read(path)
