"""X9 PRO active-mode button table. Only the first bank of a layer is edited."""

from functools import reduce
from operator import xor
import os
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile

from .hid import DeviceError

FWID = 0x00710106
INDICES = (0, 1, 2, 3, 4, 7, 8, 9)
DEFAULTS = (0x4181, 0x4182, 0x4184, 0x4188, 0x4190, 0x4802, 0x4201, 0x42FF)
ACTIONS = dict(zip(DEFAULTS, ("左键单击", "右键单击", "中键", "后退", "前进", "DPI 循环", "向上滚动", "向下滚动")))
ACTIONS.update({
    0x4801: "DPI 升", 0x4800: "DPI 降", 0x50E9: "音量加", 0x50EA: "音量减",
    0x50E2: "静音", 0x50CD: "播放 / 暂停", 0x50B6: "上一曲", 0x50B5: "下一曲",
    0xFFFF: "禁用",
})
KEYS = dict(enumerate([*"ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890", "Enter", "Esc",
                       "Backspace", "Tab", "Space", "-", "=", "[", "]", "\\"], 4))
KEYS.update(enumerate([";", "'", "`", ",", ".", "/", "Caps Lock",
                       *(f"F{i}" for i in range(1, 13)), "Print Screen", "Scroll Lock",
                       "Pause", "Insert", "Home", "Page Up", "Delete", "End", "Page Down",
                       "→", "←", "↓", "↑"], 51))
MODIFIERS = ("Ctrl", "Shift", "Alt", "Win")


def keyboard_code(code):
    return (code & 255) in KEYS and (code >> 8 == 0x20 or 0x31 <= code >> 8 <= 0x3F)


def label(code):
    if code in ACTIONS:
        return ACTIONS[code]
    key = code & 255
    if keyboard_code(code):
        return "".join(name + "+" for i, name in enumerate(MODIFIERS)
                       if code & (256 << i)) + KEYS[key]
    return f"原始 0x{code:04X}"


def codes(bank):
    return [struct.unpack_from("<H", bank, 2 * i)[0] for i in INDICES]


def updated(bank, values):
    if len(values) != len(INDICES) or DEFAULTS[0] not in values:
        raise DeviceError("请至少保留一个左键单击。")
    result = bytearray(bank)
    for index, old, new in zip(INDICES, codes(bank), values):
        if new != old:
            if type(new) is not int or (new not in ACTIONS and not keyboard_code(new)):
                raise DeviceError("不支持的按键动作。")
            struct.pack_into("<H", result, index * 2, new)
    result[31] = reduce(xor, result[:31], 0x5A)
    return bytes(result)


def exchange(mouse, command, payload, echo, status=None):
    reply = mouse._query(command, payload, attempts=3 if command == 0x52 else 1)
    if reply[2:2 + echo] != payload[:echo] or (status is not None and reply[status] != 1):
        raise DeviceError(f"Flash 命令 0x{command:02x} 回包校验失败。")
    return reply


def read_bank(mouse, mode):
    data = bytearray()
    for offset in range(0, 256, 27):
        size = min(27, 256 - offset)
        payload = struct.pack("<HB", mode * 1024 + offset, size)
        data.extend(exchange(mouse, 0x52, payload, 3)[5:5 + size])
    if len(data) != 256 or data[30] not in (mode, 0xFF) or reduce(xor, data[:32]) != 0x5A:
        raise DeviceError("按键表模式或校验值异常，已停止。")
    return bytes(data)


def snapshot(mouse):
    state = mouse.state()
    if not state.online or state.mouse_fwid != FWID or not state.settings:
        raise DeviceError("请连接并唤醒 X9 PRO。")
    mode = state.settings.mode
    if mode not in range(4):
        raise DeviceError("配置模式异常。")
    return state, read_bank(mouse, mode)


def reload_config(mouse, backup=None):
    # SetKeyDefine reloads the active configuration separately from Flash commit.
    saved = f"按键已写入且回读一致，原始备份 {backup}。" if backup else ""
    try:
        mouse._query(0x60, b"\x80\x00", attempts=1)
    except (DeviceError, OSError) as error:
        raise DeviceError(f"{saved}重新载入配置未确认（{error}），请重新读取后再载入。") from error
    return f"{saved}设备已响应重新载入请求，请试按验证。"


def apply(mouse, previous, values, directory: Path):
    state, bank = snapshot(mouse)
    old_state, original = previous
    mode = state.settings.mode
    if (state.node != old_state.node or state.connection != old_state.connection
            or mode != old_state.settings.mode or bank != original):
        raise DeviceError("设备、模式或按键表已变化，请重新读取。")
    target = updated(bank, values)
    if target == bank:
        return state, bank, reload_config(mouse)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=directory, prefix=f"x9-mode{mode + 1}-", suffix=".bin",
                            delete=False) as backup:
        backup.write(bank)
        backup.flush()
        os.fsync(backup.fileno())
    if Path(backup.name).read_bytes() != bank:
        raise DeviceError("按键备份校验失败，已取消写入。")
    number = mode * 4
    try:
        exchange(mouse, 0x53, bytes((number, number ^ 255, 0x55, 0xAA)), 1, 4)
        for offset in range(0, 256, 11):
            chunk = target[offset:offset + 11]
            payload = bytes((offset, len(chunk))) + chunk
            exchange(mouse, 0x51, payload, len(payload))
        checksum = (0xFA21 + sum(struct.unpack("<128H", target))) & 0xFFFF
        # A byte count of zero encodes the full 256-byte FIFO.
        exchange(mouse, 0x50, struct.pack("<HBBH", mode * 1024, 0, 0xA5, checksum), 3, 5)
        verified = read_bank(mouse, mode)
        if verified != target:
            raise DeviceError("按键区回读不一致。")
    except (DeviceError, OSError) as error:
        raise DeviceError(f"写入未确认，原始备份 {backup.name}。{error}") from error
    return state, verified, reload_config(mouse, backup.name)
