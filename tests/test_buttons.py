from dataclasses import replace
from pathlib import Path
import struct
import tempfile
import unittest

from open_inphic import buttons
from open_inphic.hid import DeviceError
from test_features import FakeMouse


class FlashMouse(FakeMouse):
    def __init__(self, mode=2):
        super().__init__()
        self._update(mode=mode)
        bank = bytearray(range(256))
        bank[30] = mode
        self.bank = buttons.updated(bank, buttons.DEFAULTS)
        self.fifo = bytearray()
        self.corrupt = False

    def _query(self, command, payload, attempts):
        start = self.current.settings.mode * 1024
        reply = bytearray(32)
        reply[2:2 + len(payload)] = payload
        if command == 0x52:
            address, size = struct.unpack("<HB", payload)
            offset = address - start
            assert 0 <= offset <= 256 - size and size <= 27
            reply[5:5 + size] = self.bank[offset:offset + size]
            return reply
        self.calls.append(command)
        assert attempts == 1
        if command == 0x60:
            assert payload == b"\x80\x00"
        elif command == 0x53:
            assert payload == bytes([start // 256, 255 - start // 256, 85, 170])
            self.bank = bytes([255]) * 256
            reply[4] = 1
        elif command == 0x51:
            assert payload[:2] == bytes([len(self.fifo), len(payload) - 2])
            assert len(payload) <= 13
            self.fifo.extend(payload[2:])
        elif command == 0x50:
            checksum = 0xFA21 + sum(self.fifo[::2]) + 256 * sum(self.fifo[1::2])
            assert payload == struct.pack("<HBBH", start, 0, 165, checksum & 65535)
            self.bank = bytes(self.fifo)
            if self.corrupt:
                self.bank = self.bank[:-1] + b"X"
            reply[5] = 1
        else:
            raise AssertionError(command)
        return reply


class ButtonsTest(unittest.TestCase):
    def setUp(self):
        self.mouse = FlashMouse()
        self.previous = buttons.snapshot(self.mouse)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.values = [0x2004, 0x4181, 0x3106, 0x3119, 0x50CD, 0x4801, 0x4800, 0xFFFF]

    def apply(self):
        return buttons.apply(self.mouse, self.previous, self.values, self.directory)

    def test_round_trip(self):
        _, bank, _ = self.apply()
        self.assertEqual(self.mouse.calls[-2:], [0x50, 0x60])
        original = self.previous[1]
        self.assertEqual(next(self.directory.iterdir()).read_bytes(), original)
        self.assertEqual(buttons.codes(bank), self.values)
        self.assertEqual(bank[32:], original[32:])
        self.assertEqual(bank[10:14], original[10:14])
        self.assertEqual(bank[20:31], original[20:31])
        self.assertEqual(list(map(buttons.label, self.values)),
                         ["A", "左键单击", "Ctrl+C", "Ctrl+V", "播放 / 暂停", "DPI 升", "DPI 降", "禁用"])

    def test_no_erase(self):
        for index, invalid in [(0, 0x8001), (1, 0xFFFF)]:
            old = self.values[index]
            self.values[index] = invalid
            with self.assertRaises(DeviceError):
                self.apply()
            self.values[index] = old
        self.values = buttons.DEFAULTS
        self.apply()
        self.assertEqual(self.mouse.calls, [0x60])
        self.assertFalse(list(self.directory.iterdir()))
        self.mouse.calls.clear()
        self.mouse.bank = self.mouse.bank[:-1] + b"X"
        with self.assertRaisesRegex(DeviceError, "变化"):
            self.apply()
        self.assertFalse(self.mouse.calls)

    def test_bad_erase_ack_stops_before_fifo(self):
        query = self.mouse._query

        def bad_ack(command, payload, attempts):
            reply = query(command, payload, attempts)
            if command == 0x53:
                reply[4] = 0
            return reply

        self.mouse._query = bad_ack
        with self.assertRaisesRegex(DeviceError, "原始备份.*回包"):
            self.apply()
        self.assertEqual(self.mouse.calls, [0x53])

    def test_factory_header_with_unset_mode(self):
        header = bytes.fromhex("81418241844188419041ffffffff02480142ff42" + "ff" * 11 + "cf")
        self.mouse.bank = header + self.mouse.bank[32:]
        self.previous = buttons.snapshot(self.mouse)
        self.assertEqual(buttons.codes(self.previous[1]), list(buttons.DEFAULTS))
        _, result, _ = self.apply()
        self.assertEqual(result[30], 0xFF)
        self.assertEqual(buttons.codes(result), self.values)

    def test_reject_other_layer_even_with_valid_checksum(self):
        self.mouse.bank = FlashMouse(1).bank
        with self.assertRaisesRegex(DeviceError, "模式"):
            buttons.snapshot(self.mouse)

    def test_invalid_header(self):
        self.mouse.bank = bytes(256)
        with self.assertRaisesRegex(DeviceError, "校验"):
            self.apply()
        self.assertFalse(self.mouse.calls)

    def test_wrong_mode_or_model(self):
        for mode, fwid in [(1, buttons.FWID), (2, 0)]:
            self.mouse = FlashMouse(mode)
            self.mouse.current = replace(self.mouse.current, mouse_fwid=fwid)
            with self.assertRaises(DeviceError):
                self.apply()
            self.assertFalse(self.mouse.calls)

    def test_backup_failure(self):
        self.directory = self.directory / "file"
        self.directory.touch()
        with self.assertRaises(OSError):
            self.apply()
        self.assertFalse(self.mouse.calls)

    def test_readback_failure(self):
        self.mouse.corrupt = True
        with self.assertRaisesRegex(DeviceError, "原始备份.*回读不一致"):
            self.apply()
        self.assertEqual(self.mouse.calls.count(0x53), 1)
        self.assertNotIn(0x60, self.mouse.calls)

    def test_reload_timeout_does_not_repeat_write(self):
        query = self.mouse._query

        def timeout(command, payload, attempts):
            result = query(command, payload, attempts)
            if command == 0x60:
                raise DeviceError("超时")
            return result

        self.mouse._query = timeout
        with self.assertRaisesRegex(DeviceError, "回读一致.*重新载入.*超时"):
            self.apply()
        self.assertEqual(self.mouse.calls.count(0x53), 1)
        self.assertEqual(self.mouse.calls.count(0x60), 1)
        self.assertEqual(buttons.codes(self.mouse.bank), self.values)
