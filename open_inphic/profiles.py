"""Portable snapshots of the writable mouse settings."""

from dataclasses import asdict
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .hid import (ADVANCE_FLAGS, DeviceError, EMPTY_DPI, LED_EFFECTS, RATES,
                  WIRELESS_DEEP_SLEEP_MINUTES, WIRELESS_SLEEP_SECONDS)


def snapshot(state):
    if not state or not state.online or not state.settings or not state.mouse_fwid:
        raise DeviceError("请先连接可配置的鼠标。")
    settings = state.settings
    slots = state.slots
    dpi = [None if code == EMPTY_DPI else slots.get(i, 0)
           for i, code in enumerate(state.dpi_codes, 1)]
    led = asdict(settings.led)
    del led["color"]  # The driver cannot set color.
    profile = dict(version=1, fwid=state.mouse_fwid, dpi=dpi, mode=settings.mode,
                   levels=list(settings.levels), usb=list(settings.usb_rates),
                   wireless=list(settings.wireless_rates), led=led,
                   advance=asdict(settings.advance))
    validate(profile)
    return profile


def validate(data):
    def number(value, limit):
        return type(value) is int and 0 <= value < limit

    def fields(values, limits):
        return (isinstance(values, dict) and values.keys() == limits.keys()
                and all(type(values[k]) is bool if limit is bool else number(values[k], limit)
                        for k, limit in limits.items()))

    advance = dict(wireless_sleep=len(WIRELESS_SLEEP_SECONDS),
                   wireless_deep=len(WIRELESS_DEEP_SLEEP_MINUTES),
                   bluetooth_sleep=8, bluetooth_deep=8, lift=4, line_correct=bool)
    advance.update({key: bool for key, _, _ in ADVANCE_FLAGS})
    if not (isinstance(data, dict) and data.keys() == {
            "version", "fwid", "dpi", "mode", "levels", "usb", "wireless", "led", "advance"}
            and type(data["version"]) is int and data["version"] == 1
            and number(data["fwid"], 2**32) and data["fwid"]
            and number(data["mode"], 4)
            and isinstance(data["dpi"], list) and len(data["dpi"]) == 8
            and all(v is None or (number(v, 65536) and v) for v in data["dpi"])
            and all(isinstance(data[k], list) and len(data[k]) == 4
                    and all(number(v, size) for v in data[k])
                    for k, size in (("levels", 8), ("usb", len(RATES)), ("wireless", len(RATES))))
            and all(data["dpi"][v] is not None for v in data["levels"])
            and fields(data["led"], dict(mode=32, direction=2, brightness=8, speed=8))
            and data["led"]["mode"] in LED_EFFECTS
            and fields(data["advance"], advance)):
        raise ValueError("配置格式、参数或 DPI 档位引用无效。")


def profile_path(folder, name):
    if not re.fullmatch(r"[\w .()-]{1,48}", name) or name.startswith(".") or name != name.strip():
        raise ValueError("名称限 1–48 个文字、数字、空格或 _ . ( ) -，不能以点开头。")
    return folder / (name + ".json")


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("配置文件超过 16 KiB。")
    try:
        data = json.loads(raw.decode("utf-8"))
    except RecursionError as error:
        raise ValueError("配置嵌套过深。") from error
    validate(data)
    return data


def save(path, data):
    validate(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, mode="w", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(data, stream, indent=2)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def apply(mouse, data, target=-1):
    validate(data)
    state = mouse.state()
    before = snapshot(state)
    if data["fwid"] != before["fwid"]:
        raise DeviceError("配置与当前鼠标型号不匹配。")
    if target == -1:
        if not set(data["dpi"]).difference({None}).issubset(
                value for code, value in (state.dpi_table or {}).items() if code != EMPTY_DPI):
            raise DeviceError("配置包含设备不支持的 DPI。")
        desired = data
    else:
        if target not in range(4):
            raise ValueError("目标模式无效。")
        desired = snapshot(state)
        source = data["mode"]
        dpi = data["dpi"][data["levels"][source]]
        if dpi not in before["dpi"]:
            raise DeviceError(f"请先启用一个 {dpi} DPI 档位，或选择完整恢复。")
        desired["levels"][target] = before["dpi"].index(dpi)
        for key in ("usb", "wireless"):
            desired[key][target] = data[key][source]
    try:
        # Populate new slots before moving references, then retire unused slots.
        for i, dpi in enumerate(desired["dpi"]):
            if dpi is not None and dpi != before["dpi"][i]:
                mouse.set_dpi(dpi, i + 1)
        for i, level in enumerate(desired["levels"]):
            if level != before["levels"][i]:
                mouse.set_slot(level + 1, i)
            for key, setter in (("usb", mouse.set_usb_rate), ("wireless", mouse.set_rate)):
                if desired[key][i] != before[key][i]:
                    setter(RATES[desired[key][i]], i)
        for i, dpi in enumerate(desired["dpi"]):
            if dpi is None and before["dpi"][i] is not None:
                mouse.disable_slot(i + 1)
        if desired["led"] != before["led"]:
            mouse.set_led(**desired["led"])
        if desired["advance"] != before["advance"]:
            mouse.set_advance(**desired["advance"])
        if desired["mode"] != before["mode"]:
            mouse.set_mode(desired["mode"])
        state = mouse.state()
        if snapshot(state) != desired:
            raise DeviceError("最终回读与目标配置不一致。")
        return state, "配置已应用并回读确认。"
    except (DeviceError, OSError, ValueError) as error:
        raise DeviceError(f"配置可能已部分应用，请刷新核对。{error}") from error
