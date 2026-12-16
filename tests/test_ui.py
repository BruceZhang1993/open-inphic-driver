"""GUI wiring checks: controls exist, dispatch, gate on connection state, and theme."""

from contextlib import contextmanager, nullcontext
from dataclasses import replace
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from PyQt6 import sip
from PyQt6.QtCore import Q_ARG, QMetaObject, QObject, QPoint, QPointF, Qt, QUrl
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from open_inphic import firmware
from open_inphic.gui import Controller
from open_inphic.hid import BluetoothMouse, RATES

from test_features import FakeMouse

BUTTONS = ["refresh", "applyMode", "applySlot", "applyDpi", "applyRate",
           "applyUsbRate", "applyLed", "applySleep"]
FIRMWARE_BUTTONS = ["chooseFirmware", "downloadFirmware", "applyFirmware"]
COMBOS = ["configMode", "dpiSlot", "pollingRate", "usbPollingRate", "ledEffect",
          "ledBrightness", "ledSpeed", "sleepConnection", "sleepTime", "deepSleepTime", "liftHeight"]
FIELDS = ["dpiValue", "operationStatus"]
SWITCHES = ["flag_ultra_low_delay", "flag_ultra_low_power", "flag_ripple_control",
            "flag_move_wake_up", "flag_line_correct"]
PROGRESS = ["upgradeProgress"]
CHECKS = ["forceUpgrade", "autostart"]


class UiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.mouse = FakeMouse()

        @contextmanager
        def fake_connection(_node, _connection):
            yield self.mouse

        patch("open_inphic.gui.open_mouse", fake_connection).start()
        self.addCleanup(patch.stopall)
        availability = patch.object(QSystemTrayIcon, "isSystemTrayAvailable", return_value=True)
        availability.start()
        self.controller = Controller(None)
        self.addCleanup(self.controller.executor.shutdown)
        self.engine = QQmlApplicationEngine()
        self.addCleanup(sip.delete, self.engine)
        self.warnings = []
        self.engine.warnings.connect(lambda warnings: self.warnings.extend(
            str(warning.toString()) for warning in warnings))
        self.engine.setInitialProperties({"backend": self.controller})
        qml = Path(__file__).resolve().parents[1] / "open_inphic" / "ui" / "Main.qml"
        self.engine.load(QUrl.fromLocalFile(str(qml)))
        self.window, = self.engine.rootObjects()
        self.settle()

    def test_button_mapping(self):
        from test_buttons import FlashMouse
        self.mouse = FlashMouse(0)
        self.select("settingsTabs", 5)
        self.click("readButtons")
        self.select("buttonAction", 1)
        self.click("assignButton")
        self.assertFalse(self.item("applyButtons").property("enabled"))
        self.click("defaultButtons")
        self.item("buttonEditor").setProperty("selected", 3)
        self.select("buttonCategory", 1)
        self.select("buttonAction", 2)
        self.click("assignButton")
        self.item("buttonEditor").setProperty("selected", 4)
        self.select("buttonCategory", 0)
        self.select("buttonAction", 10)
        self.click("assignButton")
        with tempfile.TemporaryDirectory() as config:
            self.controller._profiles = Path(config) / "profiles"
            self.click("applyButtons")
        self.assertEqual(self.controller.mapping[3:5], [0x2006, 0x50E9])
        self.assertEqual(self.item("applyButtons").property("text"), "重新载入配置")
        self.mouse.calls.clear()
        self.click("applyButtons")
        self.assertEqual(self.mouse.calls, [0x60])
        self.assertEqual(self.warnings, [])

    def test_autostart(self):
        with tempfile.TemporaryDirectory() as config:
            entry = Path(config) / "autostart" / "open-inphic.desktop"
            self.controller._autostart = entry
            self.controller.autostartChanged.emit()
            option = self.item("autostart")
            self.assertFalse(option.property("checked"))
            for enabled in (True, False):
                option.setProperty("checked", enabled)
                QMetaObject.invokeMethod(option, "toggled")
                self.assertEqual(entry.exists(), enabled)
                self.assertEqual(self.controller.autostart, enabled)
                if enabled:
                    self.assertIn(" --autostart", entry.read_text())

    def settle(self, timeout=3.0):
        deadline = time.monotonic() + timeout
        while self.controller.busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        self.assertFalse(self.controller.busy)

    def open_window(self, width=None):
        """Load a separate window, optionally created at the given width.

        Resizing one window repeatedly is unreliable without a compositor:
        nested Qt Quick layouts can keep the geometry of the previous width.
        Creating each window at its final size exercises the real layout.
        """
        engine = QQmlApplicationEngine()
        properties = {"backend": self.controller}
        if width is not None:
            properties["width"] = width
        engine.setInitialProperties(properties)
        qml = Path(__file__).resolve().parents[1] / "open_inphic" / "ui" / "Main.qml"
        engine.load(QUrl.fromLocalFile(str(qml)))
        self.assertFalse(self.warnings, self.warnings)
        window, = engine.rootObjects()
        self.addCleanup(sip.delete, engine)
        deadline = time.monotonic() + 3.0
        while self.controller.busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        return window

    def item(self, name):
        item = self.window.findChild(QObject, name)
        self.assertIsNotNone(item, f"缺少控件 {name}")
        return item

    def click(self, name):
        button = self.item(name)
        self.assertTrue(button.property("enabled"), f"{name} 应可用")
        button.metaObject().invokeMethod(button, "clicked")
        self.settle()

    def select(self, name, index):
        combo = self.item(name)
        combo.setProperty("currentIndex", index)
        self.app.processEvents()

    def test_edit_inactive_mode_and_slots(self):
        self.select("configMode", 1)
        QMetaObject.invokeMethod(self.item("configMode"), "activated", Q_ARG(int, 1))
        self.assertEqual(self.item("pollingRate").property("currentIndex"), 3)
        self.select("dpiSlot", 6)
        self.assertFalse(self.item("applySlot").property("enabled"))
        self.item("dpiValue").setProperty("text", "900")
        self.click("applyDpi")
        self.assertEqual(self.mouse.current.slots[7], 900)
        self.assertEqual(self.item("configMode").property("currentIndex"), 1)
        self.select("dpiSlot", 6)
        self.click("applySlot")
        self.assertEqual(self.mouse.settings.levels, (2, 6, 2, 2))
        self.assertEqual(self.mouse.settings.mode, 0)
        self.assertFalse(self.item("disableSlot").property("enabled"))
        self.select("dpiSlot", 0)
        self.click("disableSlot")
        self.assertNotIn(1, self.mouse.current.slots)

    def test_direction(self):
        self.select("settingsTabs", 1)
        self.select("ledDirection", 1)
        self.click("applyLed")
        self.assertEqual(self.mouse.settings.led.direction, 1)

    def test_profile_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            self.controller._profiles = Path(directory) / "profiles"
            self.select("settingsTabs", 4)
            self.item("profileName").setProperty("text", "办公")
            self.click("newProfile")
            self.assertEqual(self.controller.profileNames, ["办公"])
            self.mouse.set_mode(3)
            self.click("applyProfile")
            self.assertEqual(self.mouse.settings.mode, 3)
            QMetaObject.invokeMethod(self.item("profileConfirm"), "accept")
            self.settle()
            self.assertEqual(self.mouse.settings.mode, 0)
            run = self.controller.profile_action
            run("copy", "办公", "游戏", -1)
            self.assertEqual(self.item("profilesBox").property("currentText"), "游戏")
            run("rename", "游戏", "绘图", -1)
            run("delete", "办公", "", -1)
            self.assertEqual(self.controller.profileNames, ["绘图"])
            path = str(Path(directory) / "export.json")
            with patch("open_inphic.gui.QFileDialog.getSaveFileName", return_value=(path, "")):
                run("export", "绘图", "", -1)
            with patch("open_inphic.gui.QFileDialog.getOpenFileName", return_value=(path, "")):
                run("import", "", "办公", -1)
            self.assertEqual(self.controller.profileNames, ["办公", "绘图"])
            self.assertFalse(self.warnings, self.warnings)

    def test_qml_loads_without_warnings(self):
        self.assertEqual(self.warnings, [])

    def test_every_control_exists(self):
        for name in (
            BUTTONS + FIRMWARE_BUTTONS + COMBOS + FIELDS + SWITCHES + PROGRESS
            + CHECKS
        ):
            self.item(name)
        self.item("scroll")
        self.item("upgradeDialog")

    def test_no_horizontal_overflow_at_minimum_width(self):
        names = (
            BUTTONS + FIRMWARE_BUTTONS + COMBOS + FIELDS + SWITCHES + PROGRESS
            + CHECKS + ["scroll", "ledDirection", "disableSlot", "profilesBox", "applyProfile",
                        "readButtons", "buttonAction", "assignButton", "applyButtons"]
        )
        for width in (640, 520, 448):
            window = self.open_window(width)
            self.assertEqual(window.width(), width)
            tabs = window.findChild(QObject, "settingsTabs")
            for page in range(6):
                tabs.setProperty("currentIndex", page)
                if page == 1:
                    window.findChild(QObject, "ledEffect").setProperty("currentIndex", 2)
                QTest.qWait(50)
                for name in names:
                    item = window.findChild(QObject, name)
                    self.assertIsNotNone(item, f"缺少控件 {name}")
                    if not item.property("visible"):
                        continue
                    pos = item.mapToItem(window.contentItem(), QPointF(0, 0))
                    right = pos.x() + item.property("width")
                    self.assertLessEqual(right, width + 0.5, f"{name} 在 {width}px 下超出窗口")

    def test_led_panel_controls_share_one_action_column(self):
        self.select("settingsTabs", 1)
        self.select("ledEffect", 2)
        self.settle()
        widths = {name: self.item(name).property("width")
                  for name in ("ledEffect", "ledBrightness", "ledSpeed")}
        self.assertEqual(len(set(widths.values())), 1, widths)
        sleeps = {self.item(name).property("width")
                  for name in ("sleepTime", "deepSleepTime")}
        self.assertEqual(len(sleeps), 1)
        self.assertGreater(self.item("applyLed").property("width"), 0)

    def test_settings_pages_and_led_parameters(self):
        self.assertTrue(self.item("dpiValue").property("visible"))
        self.assertFalse(self.item("ledEffect").property("visible"))
        self.select("settingsTabs", 1)
        for index, brightness, speed in [(0, False, False), (2, True, True), (4, True, False)]:
            self.select("ledEffect", index)
            self.assertEqual(self.item("ledBrightness").property("visible"), brightness)
            self.assertEqual(self.item("ledSpeed").property("visible"), speed)
        self.assertEqual(self.mouse.calls, [])

    def test_constant_light_preserves_hidden_speed(self):
        self.select("settingsTabs", 1)
        speed = self.mouse.settings.led.speed
        self.select("ledEffect", 2)
        self.select("ledSpeed", speed)
        self.select("ledEffect", 4)
        self.click("applyLed")
        self.assertEqual(self.mouse.settings.led.mode, 5)
        self.assertEqual(self.mouse.settings.led.speed, speed)

    def test_low_power_gates_both_polling_rates(self):
        for low_power in (True, False):
            self.controller.set_flag("ultra_low_power", low_power)
            self.settle()
            for name in ("pollingRate", "usbPollingRate", "applyRate", "applyUsbRate"):
                self.assertEqual(self.item(name).property("enabled"), not low_power)

    def test_unsupported_dpi_suggests_device_value(self):
        self.item("dpiValue").setProperty("text", "2411")
        self.assertFalse(self.item("applyDpi").property("enabled"))
        self.assertIn("2400 DPI", self.item("dpiHint").property("text"))
        self.assertEqual(self.mouse.calls, [])

    def test_apply_buttons_dispatch_to_the_controller(self):
        self.select("configMode", 2)
        self.click("applyMode")
        self.assertEqual(self.controller.device["mode"], "3")

        self.select("dpiSlot", 4)
        self.click("applySlot")
        self.assertEqual(self.mouse.calls[-1][0], "slot")

        self.item("dpiValue").setProperty("text", "3200")
        self.click("applyDpi")
        self.assertEqual(self.mouse.calls[-1][0], "dpi")

        self.select("pollingRate", 1)
        self.click("applyRate")
        self.assertEqual(self.mouse.calls[-1], ("rate", RATES[1], 2))

        self.select("usbPollingRate", 2)
        self.click("applyUsbRate")
        self.assertEqual(self.mouse.calls[-1], ("usb_rate", RATES[2], 2))

        self.select("settingsTabs", 1)
        self.select("ledEffect", 2)
        self.select("ledBrightness", 1)
        self.select("ledSpeed", 0)
        self.click("applyLed")
        self.assertEqual(self.mouse.settings.led.mode, 3)
        self.assertEqual(self.controller.device["ledEffectLabels"][2], "呼吸模式")

        self.select("sleepTime", 0)
        self.select("deepSleepTime", 6)
        self.click("applySleep")
        self.assertEqual(self.mouse.settings.advance.wireless_sleep, 0)
        self.assertEqual(self.mouse.settings.advance.wireless_deep, 6)

    def test_lift_combo_applies_on_selection(self):
        combo = self.item("liftHeight")
        combo.setProperty("currentIndex", 3)
        QMetaObject.invokeMethod(combo, "activated", Q_ARG("int", 3))
        self.settle()
        self.assertEqual(self.mouse.settings.advance.lift, 3)

    def test_bluetooth_status_disables_editing_and_refreshes_after_switching_back(self):
        mouse = BluetoothMouse(Path("/dev/hidraw999"), "INPHIC X9 PRO")
        with patch("open_inphic.gui.open_mouse", return_value=nullcontext(mouse)):
            self.controller.poll()
            self.settle()
        self.assertEqual(self.item("connectionStatus").property("text"), "蓝牙 · 在线")
        self.assertFalse(self.item("applyMode").property("enabled"))
        self.controller.poll()
        self.settle()
        self.assertEqual(self.item("connectionStatus").property("text"), "2.4G · 在线")
        self.assertTrue(self.item("applyMode").property("enabled"))

    def test_bluetooth_sleep_edit_uses_bluetooth_fields(self):
        combo = self.item("sleepConnection")
        self.select("sleepConnection", 1)
        QMetaObject.invokeMethod(combo, "activated", Q_ARG("int", 1))
        self.assertEqual(self.item("sleepTime").property("currentIndex"), 2)
        self.select("sleepTime", 4)
        self.select("deepSleepTime", 3)
        self.click("applySleep")
        advance = self.mouse.settings.advance
        self.assertEqual((advance.bluetooth_sleep, advance.bluetooth_deep), (4, 3))
        self.assertEqual((advance.wireless_sleep, advance.wireless_deep), (2, 1))

    def test_switches_react_to_real_clicks(self):
        self.window.resize(640, 900)
        self.settle(1.0)
        self.select("settingsTabs", 2)
        self.settle()
        scroll = self.item("scroll")
        flickable = scroll.property("contentItem")
        switch = self.item("flag_ripple_control")
        before = switch.mapToItem(self.window.contentItem(), QPointF(0, 0)).y()
        flickable.setProperty("contentY", max(0, before - 300))
        self.settle(1.0)

        for expected in (True, False):
            pos = switch.mapToItem(self.window.contentItem(), QPointF(10, 10))
            QTest.mouseClick(self.window, Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier,
                             QPoint(int(pos.x()), int(pos.y())))
            self.settle()
            self.assertEqual(switch.property("checked"), expected)
            self.assertEqual(self.mouse.settings.advance.ripple_control, expected)

    def test_editor_follows_device_after_refresh(self):
        self.controller.apply_led(2, 2, 1)
        self.settle()
        self.assertEqual(self.item("ledEffect").property("currentIndex"), 2)
        self.assertEqual(self.item("ledBrightness").property("currentIndex"), 2)
        # 速度滑块是协议 Speed 的反码：设备存 2，界面显示 3-2=1。
        self.assertEqual(self.item("ledSpeed").property("currentIndex"), 1)

        self.controller.set_sleep(1, 2)
        self.settle()
        self.assertEqual(self.item("sleepTime").property("currentIndex"), 1)
        self.assertEqual(self.item("deepSleepTime").property("currentIndex"), 2)

    def test_invalid_firmware_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.bin"
            path.write_bytes(b"\0" * 8)
            with patch(
                "open_inphic.gui.QFileDialog.getOpenFileName",
                return_value=(str(path), ""),
            ):
                self.controller.choose_firmware()
            self.app.processEvents()
        self.assertFalse(self.controller.firmwareReady)
        self.assertIn("太小", self.controller.firmwareFileInfo)
        self.assertFalse(self.item("applyFirmware").property("enabled"))

    def test_firmware_download_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x9.bin"
            data = bytearray(64)
            data[16:20] = (0x00710106).to_bytes(4, "little")
            data[20:22] = (0xEC02).to_bytes(2, "big")
            path.write_bytes(bytes(data))
            seen = {}

            def fake_fetch(target_fwid=None, progress=None):
                seen["target"] = target_fwid
                if progress:
                    progress(42, "half")
                return path

            with patch("open_inphic.firmware.fetch_firmware", side_effect=fake_fetch):
                self.controller.download_firmware()
                self.settle()

            self.assertEqual(seen["target"], 0x00710106)
        self.assertFalse(self.controller.busy)
        self.assertFalse(self.controller.upgrading)
        self.assertTrue(self.controller.firmwareReady)
        self.assertIn("X9", self.controller.firmwareFileInfo)
        self.assertIn("固件已获取", self.controller.message)

    def test_local_installer_and_preview(self):
        from test_firmware import image_bytes

        self.select("settingsTabs", 3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x9.bin"
            path.write_bytes(image_bytes())
            installer = Path(directory) / "setup.exe"
            with patch("open_inphic.gui.QFileDialog.getOpenFileName",
                       return_value=(str(installer), "")), patch.object(
                    firmware, "fetch_firmware", return_value=path) as fetch:
                self.click("chooseInstaller")
                self.assertEqual(fetch.call_args.kwargs["installer"], installer)
            with patch.object(firmware, "upgrade_mouse", wraps=firmware.upgrade_mouse) as upgrade:
                self.click("previewFirmware")
                self.assertTrue(upgrade.call_args.kwargs["dry_run"])
                self.assertIn("预演通过", self.controller.message)

    def test_firmware_same_version_requires_force(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x9.bin"
            data = bytearray(64)
            data[16:20] = (0x00710106).to_bytes(4, "little")
            data[20:22] = (0xEB02).to_bytes(2, "big")
            path.write_bytes(bytes(data))
            with patch(
                "open_inphic.gui.QFileDialog.getOpenFileName",
                return_value=(str(path), ""),
            ):
                self.controller.choose_firmware()
            self.app.processEvents()

            self.assertTrue(self.controller.firmwareNeedsForce)
            self.assertIn("无需升级", self.controller.firmwareFileInfo)
            self.assertFalse(self.item("applyFirmware").property("enabled"))

            with patch(
                "open_inphic.firmware.upgrade_mouse",
                side_effect=AssertionError("must not run without force"),
            ):
                self.controller.upgrade_firmware()
            self.assertFalse(self.controller.busy)
            self.assertIn("强制", self.controller.message)

            self.controller.setForceUpgrade(True)
            self.app.processEvents()
            self.assertTrue(self.controller.forceUpgrade)
            self.assertTrue(self.item("applyFirmware").property("enabled"))

            image = firmware.parse_firmware(path)
            profile = firmware.boot_profile(firmware.MOUSE_BOOT_FAMILY)
            prepared = firmware.prepare_image(image, profile)
            result = firmware.UpgradeResult(
                image=image,
                boot=firmware.FirmwareInfo(0x0071FF00, 0x0100),
                profile=profile,
                prepared=prepared,
                backup=path.with_suffix(".backup"),
                app_ack=True,
                rebooted=True,
                app_firmware=firmware.FirmwareInfo(0x00710106, 0xEB02),
            )
            seen = {}

            def fake_upgrade(_path, expected_fwid=None, progress=None, force=False):
                seen["force"] = force
                if progress:
                    progress(50, "half")
                return result

            with patch("open_inphic.firmware.upgrade_mouse", side_effect=fake_upgrade):
                self.controller.upgrade_firmware()
                self.settle()

            self.assertTrue(seen["force"])
        self.assertIn("升级完成", self.controller.message)

    def test_firmware_selection_and_upgrade_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x9.bin"
            data = bytearray(64)
            data[16:20] = (0x00710106).to_bytes(4, "little")
            data[20:22] = (0xEC02).to_bytes(2, "big")
            path.write_bytes(bytes(data))

            with patch(
                "open_inphic.gui.QFileDialog.getOpenFileName",
                return_value=(str(path), ""),
            ):
                self.controller.choose_firmware()
            self.app.processEvents()
            self.assertTrue(self.controller.firmwareReady)
            self.assertIn("X9", self.controller.firmwareFileInfo)
            self.assertTrue(self.item("applyFirmware").property("enabled"))

            image = firmware.parse_firmware(path)
            profile = firmware.boot_profile(firmware.MOUSE_BOOT_FAMILY)
            prepared = firmware.prepare_image(image, profile)
            result = firmware.UpgradeResult(
                image=image,
                boot=firmware.FirmwareInfo(0x0071FF00, 0x0100),
                profile=profile,
                prepared=prepared,
                backup=path.with_suffix(".backup"),
                app_ack=True,
                rebooted=True,
                app_firmware=firmware.FirmwareInfo(0x00710106, 0xEC02),
            )
            seen = {}

            def fake_upgrade(_path, expected_fwid=None, progress=None, force=False):
                seen["expected"] = expected_fwid
                seen["force"] = force
                if progress:
                    progress(42, "half")
                return result

            with patch("open_inphic.firmware.upgrade_mouse", side_effect=fake_upgrade):
                self.controller.upgrade_firmware()
                self.settle()

            self.assertEqual(seen["expected"], 0x00710106)
            self.assertFalse(seen["force"])
        self.assertFalse(self.controller.busy)
        self.assertFalse(self.controller.upgrading)
        self.assertEqual(self.controller.upgradeProgress, 100)
        self.assertIn("升级完成", self.controller.message)

    def test_offline_keeps_the_x9_effect_list(self):
        self.mouse.current = replace(self.mouse.current, online=False, settings=None)
        self.controller.poll()
        self.settle()
        self.assertEqual(self.controller.device["ledEffects"], [1, 2, 3, 4, 5])
        self.assertEqual(self.controller.device["ledEffectLabels"][0], "关闭灯光")

    def test_controls_disable_when_mouse_is_offline(self):
        self.mouse.current = replace(self.mouse.current, online=False, settings=None)
        self.controller.poll()
        self.settle()
        for name in BUTTONS[1:] + COMBOS + SWITCHES + FIELDS[:1]:
            self.assertFalse(self.item(name).property("enabled"), name)
        self.assertTrue(self.item("refresh").property("enabled"))
        self.assertTrue(self.item("chooseFirmware").property("enabled"))
        self.assertTrue(self.item("downloadFirmware").property("enabled"))
        self.assertFalse(self.item("applyFirmware").property("enabled"))
        self.assertFalse(self.item("upgradeProgress").property("visible"))
        self.assertEqual(self.controller.device["mode"], "—")


if __name__ == "__main__":
    unittest.main()
