"""Qt Quick entry point for the Linux X9 PRO settings app."""

import argparse
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import sys

try:
    from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
    from PyQt6.QtGui import QIcon
    from PyQt6.QtQml import QQmlApplicationEngine
    from PyQt6.QtQuick import QQuickWindow
    from PyQt6.QtWidgets import QApplication, QFileDialog, QSystemTrayIcon
except ImportError as error:
    raise SystemExit(f"启动图形界面需要 PyQt6 和 Qt Quick：{error}") from error

from . import buttons
from . import firmware as firmware_module
from .hid import (
    ADVANCE_FLAGS,
    BLUETOOTH_READ_ONLY,
    CONNECTION_LABELS,
    BluetoothMouse,
    DeviceBusy,
    DeviceError,
    DeviceState,
    EMPTY_DPI,
    LED_EFFECTS,
    LED_STEPS,
    LIFT_LABELS,
    MODELS,
    RATE_COLORS,
    RATES,
    RECEIVERS,
    WIRELESS_DEEP_SLEEP_MINUTES,
    WIRELESS_SLEEP_SECONDS,
    X9_EFFECTS,
    AdvanceSetting,
    Led,
    add_connection_arguments,
    firmware_version,
    open_mouse,
)
from . import profiles
from .tray import Tray


def autostart_command() -> str:
    source = Path(__file__).resolve().parents[1] / "inphic_gui.py"
    if source.is_file():
        args = [sys.executable, str(source)]
    else:
        args = [str(Path(sys.argv[0]).absolute())]

    def quote(arg):
        for char in '\\"$`':
            arg = arg.replace(char, '\\' + char)
        return '"' + arg.replace('\\', '\\\\').replace('%', '%%') + '"'

    return " ".join(map(quote, args))


class Controller(QObject):
    mappingChanged = pyqtSignal()
    profilesChanged = pyqtSignal()
    profileSelected = pyqtSignal(str)
    autostartChanged = pyqtSignal()
    deviceChanged = pyqtSignal()
    editorChanged = pyqtSignal()
    busyChanged = pyqtSignal()
    messageChanged = pyqtSignal()
    finished = pyqtSignal(object, bool)
    firmwareFileChanged = pyqtSignal()
    firmwareReadyChanged = pyqtSignal()
    upgradeProgressChanged = pyqtSignal()
    upgradingChanged = pyqtSignal()
    forceUpgradeChanged = pyqtSignal()
    upgradeProgressSignal = pyqtSignal(int)
    upgradeDone = pyqtSignal(bool, str)
    fetchDone = pyqtSignal(bool, str, str)

    def __init__(self, node: Path | None, connection: str = "auto"):
        super().__init__()
        config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        self._profiles = Path(config) / "open-inphic" / "profiles"
        self._autostart = Path(config) / "autostart" / "open-inphic.desktop"
        self.node = node
        self.connection = connection
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.finished.connect(self._finished)
        self.upgradeProgressSignal.connect(self._set_upgrade_progress)
        self.upgradeDone.connect(self._upgrade_finished)
        self.fetchDone.connect(self._fetch_finished)
        self._mapping = None
        self._state = None
        self._device = self._describe(None)
        self._busy = False
        self._message = ""
        self._firmware_file = ""
        self._firmware_info = ""
        self._firmware_ready = False
        self._upgrade_progress = 0
        self._upgrading = False
        self._force_upgrade = False
        self._firmware_needs_force = False

    @pyqtProperty("QVariantMap", notify=deviceChanged)
    def device(self):
        return self._device

    @pyqtProperty("QVariantMap", notify=editorChanged)
    def editor(self):
        return self._device

    @pyqtProperty(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    @pyqtProperty(str, notify=messageChanged)
    def message(self):
        return self._message

    @pyqtProperty(str, notify=firmwareFileChanged)
    def firmwareFile(self):
        return self._firmware_file

    @pyqtProperty(str, notify=firmwareFileChanged)
    def firmwareFileInfo(self):
        return self._firmware_info

    @pyqtProperty(bool, notify=firmwareReadyChanged)
    def firmwareReady(self):
        return self._firmware_ready

    @pyqtProperty(int, notify=upgradeProgressChanged)
    def upgradeProgress(self):
        return self._upgrade_progress

    @pyqtProperty(bool, notify=upgradingChanged)
    def upgrading(self):
        return self._upgrading

    @pyqtProperty(bool, notify=forceUpgradeChanged)
    def forceUpgrade(self):
        return self._force_upgrade

    @pyqtProperty(bool, notify=firmwareFileChanged)
    def firmwareNeedsForce(self):
        return self._firmware_needs_force

    @staticmethod
    def _effects(state: DeviceState | None) -> tuple[int, ...]:
        """Effects offered in the UI.

        Only the X9 table is verified, so an unknown or offline model keeps the X9
        list instead of falling back to every known effect number.
        """
        model = state.model if state else None
        return tuple(sorted(LED_EFFECTS)) if model and model != "X9" else X9_EFFECTS

    @staticmethod
    def _describe(state: DeviceState | None):
        settings = state.settings if state else None
        slots = state.slots if state else {}
        table = state.dpi_table if state else None
        slot_numbers = list(slots)
        current_slot = settings.levels[settings.mode] + 1 if settings else 0
        led = settings.led if settings else Led(1, 0, 0, 0, 0)
        advance = settings.advance if settings else AdvanceSetting(2, 1, 2, 1, 1)
        effects = Controller._effects(state)
        receiver = state if state and state.connection == "2.4g" else None
        receiver_name = RECEIVERS.get(receiver.receiver_fwid, "—") if receiver else "—"
        receiver_firmware = (
            firmware_version(receiver.receiver_fwid, receiver.receiver_firmware)
            if receiver else "—"
        )
        battery = "—"
        if state and state.online and state.battery is not None and 0 <= state.battery <= 100:
            battery = f"{state.battery}%"
            if state.charging is not None:
                battery += " · 充电中" if state.charging else " · 未充电"
        return {
            "supportsButtons": bool(settings and state.mouse_fwid == buttons.FWID),
            "connected": state is not None,
            "online": bool(state and state.online),
            "configurable": settings is not None,
            "connection": CONNECTION_LABELS[state.connection] if state else "",
            "battery": battery,
            "firmware": (
                firmware_version(state.mouse_fwid, state.firmware)
                if state and state.firmware is not None else "—"
            ),
            "firmwareHex": f"0x{state.firmware:04x}" if state and state.firmware is not None else "—",
            "receiverFirmware": receiver_firmware,
            "receiverFirmwareHex": (
                f"0x{receiver.receiver_firmware:04x}" if receiver else "—"
            ),
            "model": (state.model if state else None) or "—",
            "receiver": receiver_name,
            "receiverSummary": f"{receiver_name} · {receiver_firmware}" if receiver else "—",
            "mode": str(settings.mode + 1) if settings else "—",
            "modeIndex": settings.mode if settings else -1,
            "modeLabels": [f"配置模式 {index + 1}" for index in range(4)],
            "supportedDpi": sorted({dpi for code, dpi in (table or {}).items() if code != EMPTY_DPI}),
            "allSlots": [f"第 {i} 档 · " + (f"{slots[i]} DPI" if i in slots else "未启用")
                         for i in range(1, len(state.dpi_codes) + 1)] if settings else [],
            "levels": list(settings.levels) if settings else [],
            "rates": list(settings.wireless_rates) if settings else [],
            "usbRates": list(settings.usb_rates) if settings else [],
            "ledDirection": led.direction,
            "slotNumbers": slot_numbers,
            "slotValues": list(slots.values()),
            "slotLabels": [f"第 {slot} 档 · {dpi} DPI" for slot, dpi in slots.items()],
            "slotIndex": slot_numbers.index(current_slot) if current_slot in slots else -1,
            "rateLabels": [f"{rate} Hz · {color}" for rate, color in zip(RATES, RATE_COLORS)],
            "rateIndex": settings.wireless_rates[settings.mode] if settings else -1,
            "usbRateIndex": settings.usb_rates[settings.mode] if settings else -1,
            "ledEffects": list(effects),
            "ledEffectLabels": [LED_EFFECTS[mode] for mode in effects],
            "ledEffectIndex": effects.index(led.mode) if led.mode in effects else -1,
            "ledBrightness": min(led.brightness, LED_STEPS - 1),
            "ledSpeed": min(led.speed, LED_STEPS - 1),
            "sleepLabels": [f"{value} 秒" for value in WIRELESS_SLEEP_SECONDS],
            "sleepIndex": advance.wireless_sleep,
            "deepSleepLabels": [f"{value} 分钟" for value in WIRELESS_DEEP_SLEEP_MINUTES],
            "deepSleepIndex": advance.wireless_deep,
            "bluetoothSleepIndex": advance.bluetooth_sleep,
            "bluetoothDeepSleepIndex": advance.bluetooth_deep,
            "liftLabels": list(LIFT_LABELS),
            "liftIndex": advance.lift,
            "advanceFlags": [
                {"key": name, "label": label, "value": getattr(advance, name)}
                for name, _, label in ADVANCE_FLAGS
            ] + [
                {"key": "line_correct", "label": "直线修正", "value": advance.line_correct},
            ],
            "flags": {
                **{name: getattr(advance, name) for name, _, _ in ADVANCE_FLAGS},
                "line_correct": advance.line_correct,
            },
        }

    def _start(self, operation=None, *, background=False):
        if self._busy:
            return
        self._busy = True
        self.busyChanged.emit()
        if not background:
            self._message = "正在读取设备…" if operation is None else "正在设置并回读…"
            self.messageChanged.emit()
        future = self.executor.submit(self._work, operation, self._state, background)
        future.add_done_callback(lambda result: self.finished.emit(result, background))

    def _work(self, operation, previous, background):
        node, connection = self.node, self.connection
        if operation is not None and previous is not None and previous.node is not None:
            node, connection = previous.node, previous.connection
        with open_mouse(node, connection) as mouse:
            if isinstance(mouse, BluetoothMouse):
                if operation is not None:
                    raise DeviceError(BLUETOOTH_READ_ONLY)
                return mouse.state(), BLUETOOTH_READ_ONLY
            if (background and previous is not None and previous.connection == "2.4g"
                    and (previous.node is None or
                         (mouse.node == previous.node and mouse.connection == previous.connection))):
                power = mouse.power_status()
                if not power.online:
                    return replace(previous, online=False, battery=power.battery,
                                   charging=power.charging, firmware=None, settings=None,
                                   dpi_codes=b"", dpi_table=None, mouse_fwid=0), "移动或轻按鼠标即可唤醒。"
                if previous.online:
                    return replace(previous, battery=power.battery, charging=power.charging), ""
                return mouse.state(power), ""
            if operation is not None:
                result = operation(mouse)
                if result is not None:
                    return result
            try:
                state = mouse.state()
            except (DeviceError, OSError) as error:
                if operation is None:
                    raise
                return None, f"设置已确认。刷新设备状态失败（{error}）"
        if not state.online:
            return state, "移动或轻按鼠标即可唤醒。"
        return state, "设置已回读确认。" if operation is not None else ""

    @pyqtSlot(object, bool)
    def _finished(self, future: Future, background: bool):
        mapping = None
        try:
            result = future.result()
            if len(result) == 3:
                state, bank, message = result
                mapping = (state, bank)
            else:
                state, message = result
        except DeviceBusy as error:
            state, message = self._state, str(error)
        except (DeviceError, OSError) as error:
            state, message = None, str(error)
        except Exception as error:  # noqa: BLE001
            # An unexpected failure would otherwise escape a Qt slot and abort the app.
            state, message = self._state, f"操作失败：{error}"
        connection_changed = (
            (state is None) != (self._state is None)
            or bool(state and state.online) != bool(self._state and self._state.online)
            or bool(state and self._state and (state.connection, state.node) !=
                    (self._state.connection, self._state.node))
        )
        if mapping or connection_changed or (self._mapping and (
                not state or not state.settings or state.mouse_fwid != buttons.FWID
                or state.settings.mode != self._mapping[0].settings.mode)):
            self._mapping = mapping
            self.mappingChanged.emit()
        self._state = state
        description = self._describe(state)
        device_changed = description != self._device
        self._device = description
        self._busy = False
        if not background or connection_changed or state is None:
            self._message = message
            self.messageChanged.emit()
        if device_changed:
            self.deviceChanged.emit()
        if not background or connection_changed:
            self.editorChanged.emit()
        self.busyChanged.emit()

    @pyqtProperty("QVariantMap", constant=True)
    def buttonOptions(self):
        return {"actions": list(buttons.ACTIONS.values()), "codes": list(buttons.ACTIONS),
                "keys": list(buttons.KEYS.values()), "usages": list(buttons.KEYS),
                "defaults": list(buttons.DEFAULTS), "modifiers": list(buttons.MODIFIERS)}

    @pyqtProperty("QVariantList", notify=mappingChanged)
    def mapping(self):
        return buttons.codes(self._mapping[1]) if self._mapping else []

    @pyqtSlot(int, result=str)
    def buttonLabel(self, code):
        return buttons.label(code)

    @pyqtSlot()
    def readButtons(self):
        self._start(lambda mouse: (*buttons.snapshot(mouse), "已读取当前模式的按键。"))

    @pyqtSlot("QVariantList")
    def applyButtons(self, values):
        previous = self._mapping
        if previous:
            directory = self._profiles.parent / "button-backups"
            self._start(lambda mouse: buttons.apply(mouse, previous, values, directory))

    @property
    def state(self) -> DeviceState | None:
        return self._state

    def poll(self):
        self._start(background=True)

    @pyqtSlot(result=bool)
    def canHide(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            return True
        self._message = "系统托盘暂不可用，窗口保持打开。"
        self.messageChanged.emit()
        return False

    @pyqtProperty(bool, notify=autostartChanged)
    def autostart(self):
        try:
            lines = self._autostart.read_bytes().splitlines()
        except OSError:
            return False
        return b"Hidden=true" not in lines and b"X-GNOME-Autostart-enabled=false" not in lines

    @pyqtSlot(bool)
    def setAutostart(self, enabled):
        try:
            if enabled:
                self._autostart.parent.mkdir(parents=True, exist_ok=True)
                self._autostart.write_text(
                    "[Desktop Entry]\nType=Application\nName=Open INPHIC\n"
                    f"Icon=open-inphic\nExec={autostart_command()} --autostart\n",
                    encoding="utf-8",
                )
            else:
                self._autostart.unlink(missing_ok=True)
        except OSError as error:
            self._message = f"无法修改开机自启动：{error}"
            self.messageChanged.emit()
        self.autostartChanged.emit()

    @pyqtSlot()
    def refresh(self):
        self._start(None)

    @pyqtProperty("QStringList", notify=profilesChanged)
    def profileNames(self):
        return sorted(path.stem for path in self._profiles.glob("*.json") if path.is_file())

    @pyqtSlot(str, str, str, int)
    def profile_action(self, action, selected, name, target):
        if self._busy:
            return
        try:
            if action in ("new", "rename", "copy", "import"):
                dest = profiles.profile_path(self._profiles, name)
                if dest.exists():
                    raise ValueError("名称已存在，请换一个名称。")
            if action == "import":
                path, _ = QFileDialog.getOpenFileName(None, "导入配置", "", "JSON (*.json)")
                if not path:
                    return
                profiles.save(dest, profiles.read(Path(path)))
            elif action in ("new", "update"):
                if action == "update":
                    dest = profiles.profile_path(self._profiles, selected)

                def capture(mouse):
                    state = mouse.state()
                    profiles.save(dest, profiles.snapshot(state))
                    self.profilesChanged.emit()
                    self.profileSelected.emit(dest.stem)
                    return state, f"已保存配置「{dest.stem}」。"

                self._start(capture)
                return
            else:
                src = profiles.profile_path(self._profiles, selected)
                if action == "delete":
                    src.unlink()
                elif action == "rename":
                    src.rename(dest)
                elif action == "copy":
                    profiles.save(dest, profiles.read(src))
                elif action == "export":
                    path, _ = QFileDialog.getSaveFileName(None, "导出配置", src.name, "JSON (*.json)")
                    if not path:
                        return
                    profiles.save(Path(path), profiles.read(src))
                elif action == "apply":
                    data = profiles.read(src)
                    self._start(lambda mouse: profiles.apply(mouse, data, target))
                    return
                else:
                    return
            self.profilesChanged.emit()
            if action in ("rename", "copy", "import"):
                self.profileSelected.emit(name)
            elif action == "export":
                self.profileSelected.emit(selected)
            self._message = {"rename": "配置已重命名。", "copy": "已复制配置。",
                             "import": "已导入配置。", "delete": "已删除配置。",
                             "export": "已导出配置。"}[action]
        except (ValueError, OSError, DeviceError) as error:
            self._message = str(error)
        self.messageChanged.emit()

    @pyqtSlot(int)
    def disable_slot(self, slot):
        def disable(mouse):
            state = mouse.state()
            if not state.settings or slot - 1 in state.settings.levels or len(state.slots) <= 1:
                raise ValueError("请先将使用该档位的配置模式切换到其他档位。")
            mouse.disable_slot(slot)

        self._start(disable)

    @pyqtSlot(int)
    @pyqtSlot(int, int)
    def set_slot(self, slot: int, *mode: int):
        self._start(lambda mouse: mouse.set_slot(slot, *mode))

    @pyqtSlot(int, int)
    def set_dpi(self, slot: int, dpi: int):
        self._start(lambda mouse: mouse.set_dpi(dpi, slot))

    @pyqtSlot(int)
    @pyqtSlot(int, int)
    def set_rate(self, index: int, *mode: int):
        if 0 <= index < len(RATES):
            self._start(lambda mouse: mouse.set_rate(RATES[index], *mode))

    @pyqtSlot(int)
    @pyqtSlot(int, int)
    def set_usb_rate(self, index: int, *mode: int):
        if 0 <= index < len(RATES):
            self._start(lambda mouse: mouse.set_usb_rate(RATES[index], *mode))

    @pyqtSlot(int)
    def set_mode(self, index: int):
        if 0 <= index <= 3:
            self._start(lambda mouse: mouse.set_mode(index))

    @pyqtSlot(int)
    def set_led_effect(self, index: int):
        effects = self._effects(self._state)
        if 0 <= index < len(effects):
            self._start(lambda mouse: mouse.set_led(mode=effects[index]))

    @pyqtSlot(int, int, int)
    @pyqtSlot(int, int, int, int)
    def apply_led(self, effect: int, brightness: int, speed: int, direction=None):
        """一次提交灯效模式、亮度和速度，界面上的「应用」走这里。

        灯效模式必须和亮度、速度一起写：单独写亮度只更新 b[10]，选中的模式不会生效。
        """
        effects = self._effects(self._state)
        if not 0 <= effect < len(effects):
            return
        # 厂商界面把速度滑块画成协议 Speed 的反码，滑块 0 最慢对应协议 3。
        ui_speed = max(0, min(3, speed))
        self._start(
            lambda mouse: mouse.set_led(
                mode=effects[effect], brightness=brightness, speed=3 - ui_speed, direction=direction
            )
        )

    @pyqtSlot(int, int)
    @pyqtSlot(int, int, bool)
    def set_sleep(self, primary: int, deep: int, bluetooth: bool = False):
        changes = (dict(bluetooth_sleep=primary, bluetooth_deep=deep) if bluetooth
                   else dict(wireless_sleep=primary, wireless_deep=deep))
        self._start(lambda mouse: mouse.set_advance(**changes))

    @pyqtSlot(int)
    def set_lift(self, index: int):
        self._start(lambda mouse: mouse.set_advance(lift=index))

    @pyqtSlot(str, bool)
    def set_flag(self, name: str, value: bool):
        if name in {key for key, _, _ in ADVANCE_FLAGS} | {"line_correct"}:
            self._start(lambda mouse: mouse.set_advance(**{name: value}))

    def _set_firmware_file(self, path: Path | str):
        self._firmware_file = str(path)
        self._firmware_needs_force = False
        try:
            image = firmware_module.parse_firmware(path)
        except (DeviceError, OSError) as error:
            self._firmware_info = f"{Path(path).name}：{error}"
            self._firmware_ready = False
        else:
            current = None
            if self._state is not None and self._state.firmware is not None:
                # Do not let a stale receiver version block recovery when the
                # mouse is already sitting in its bootloader.
                if not firmware_module.bootloader_nodes():
                    current = self._state.firmware
            note = ""
            if current is not None and image.version == current:
                self._firmware_needs_force = True
                note = " · 与当前版本相同，无需升级"
            elif current is not None and image.version < current:
                self._firmware_needs_force = True
                note = " · 低于当前版本，需要强制"
            self._firmware_info = (
                f"{image.model} · {image.version_text} · "
                f"{len(image.data)} 字节{note}"
            )
            self._firmware_ready = True
        self.firmwareFileChanged.emit()
        self.firmwareReadyChanged.emit()

    @pyqtSlot(bool)
    def setForceUpgrade(self, value: bool):
        value = bool(value)
        if value != self._force_upgrade:
            self._force_upgrade = value
            self.forceUpgradeChanged.emit()

    @pyqtSlot()
    def choose_firmware(self):
        if self._busy:
            return
        path, _ = QFileDialog.getOpenFileName(
            None,
            "选择鼠标固件",
            str(Path.home()),
            "固件文件 (*.bin);;所有文件 (*)",
        )
        if path:
            self._set_firmware_file(path)

    @pyqtProperty("QStringList", constant=True)
    def firmwareModels(self):
        return ["自动识别鼠标"] + [f"{name} · 0x{fwid:08x}" for fwid, name in MODELS.items()]

    @pyqtProperty("QStringList", constant=True)
    def receiverModels(self):
        return [f"{name} · 0x{fwid:08x}" for fwid, name in RECEIVERS.items()]

    def _expected_fwid(self, index):
        if index:
            return list(MODELS)[index - 1]
        if self._state is not None:
            if self._state.mouse_fwid:
                return self._state.mouse_fwid
            if self._state.pairing:
                return self._state.pairing.firmware_id or None
        return None

    @pyqtSlot()
    @pyqtSlot(str, int, str, bool, bool)
    def download_firmware(self, source="online", model=0, url="", no_helper=False, save_as=False):
        if self._busy or not 0 <= model <= len(MODELS):
            return
        options = {}
        if source in ("installer", "app_exe"):
            title = "选择官方安装包" if source == "installer" else "选择已解包的英云主程序"
            path, _ = QFileDialog.getOpenFileName(None, title, "", "应用程序 (*.exe)")
            if not path:
                return
            options[source] = Path(path)
        elif url:
            options["url"] = url
        if no_helper:
            options["allow_helper_download"] = False
        if save_as:
            output, _ = QFileDialog.getSaveFileName(None, "另存固件", "", "固件 (*.bin)")
            if not output:
                return
            options["output"] = Path(output)
        if self._busy:
            return
        expected = self._expected_fwid(model)
        self._busy = True
        self._upgrading = True
        self._upgrade_progress = 0
        self._message = "正在提取固件…" if source != "online" else "正在下载并提取固件…"
        self.busyChanged.emit()
        self.upgradingChanged.emit()
        self.upgradeProgressChanged.emit()
        self.messageChanged.emit()
        future = self.executor.submit(self._fetch_work, expected, options)
        future.add_done_callback(self._fetch_done)

    @pyqtSlot()
    @pyqtSlot(bool, int, str, str)
    def upgrade_firmware(self, preview=False, model=0, device="", backup=""):
        if self._busy or not self._firmware_ready:
            return
        path = self._firmware_file
        try:
            firmware_module.parse_firmware(path)
        except (DeviceError, OSError) as error:
            self._message = str(error)
            self.messageChanged.emit()
            return
        if not 0 <= model <= len(MODELS):
            return
        expected = self._expected_fwid(0)
        if model and expected and expected != self._expected_fwid(model):
            self._message = "所选型号与当前设备不匹配。"
            self.messageChanged.emit()
            return
        options = {}
        if preview:
            options["dry_run"] = True
        else:
            if device:
                options["device"] = Path(device)
            if backup:
                options["backup_path"] = Path(backup)
        if not preview and self._firmware_needs_force and not self._force_upgrade:
            self._message = (
                "当前固件与所选版本相同或更高；"
                "请先勾选「强制重刷相同版本/降级」。"
            )
            self.messageChanged.emit()
            return
        self._busy = True
        self._upgrading = True
        self._upgrade_progress = 0
        self._message = "正在校验固件…" if preview else "正在升级固件，请勿断开 USB…"
        self.busyChanged.emit()
        self.upgradingChanged.emit()
        self.upgradeProgressChanged.emit()
        self.messageChanged.emit()
        future = self.executor.submit(
            self._upgrade_work, path, self._force_upgrade, expected or self._expected_fwid(model), options
        )
        future.add_done_callback(self._upgrade_done)

    def _fetch_work(self, expected, options):
        def progress(value: int, _message: str):
            self.upgradeProgressSignal.emit(value)

        try:
            path = firmware_module.fetch_firmware(
                expected, progress=progress, **options
            )
        except (DeviceError, OSError) as error:
            return False, str(error), ""
        except Exception as error:  # noqa: BLE001
            return False, f"获取固件失败：{error}", ""
        return True, f"固件已获取：{path}", str(path)

    def _fetch_done(self, future: Future):
        try:
            ok, message, path = future.result()
        except Exception as error:  # noqa: BLE001
            ok, message, path = False, f"获取固件失败：{error}", ""
        self.fetchDone.emit(ok, message, path)

    @pyqtSlot(bool, str, str)
    def _fetch_finished(self, ok: bool, message: str, path: str):
        self._busy = False
        self._upgrading = False
        if ok and path:
            self._set_firmware_file(path)
        self._message = message
        self.busyChanged.emit()
        self.upgradingChanged.emit()
        self.upgradeProgressChanged.emit()
        self.messageChanged.emit()

    def _upgrade_work(self, path, force, expected, options):
        def progress(value: int, _message: str):
            self.upgradeProgressSignal.emit(value)

        try:
            result = firmware_module.upgrade_mouse(
                path, expected_fwid=expected, progress=progress, force=force, **options
            )
        except (DeviceError, OSError) as error:
            return False, str(error)
        except Exception as error:  # noqa: BLE001
            return False, f"固件升级失败：{error}"
        if options.get("dry_run"):
            return True, (f"预演通过，未写入。Boot 0x{result.boot_fwid:08x} · "
                          f"写入 {len(result.prepared.data)} 字节 · "
                          f"appCS={result.prepared.app_checksum:04x} · "
                          f"flashCS={result.prepared.flash_checksum:04x}")
        if result.confirmed:
            return (
                True,
                f"固件升级完成并已回读：{result.app_firmware.version_text}。"
                f"原 Flash 备份：{result.backup}。请点击「刷新」更新界面。",
            )
        if result.app_firmware is not None:
            return (
                False,
                f"设备回读固件 {result.app_firmware.version_text} 与目标 "
                f"{result.image.version_text} 不一致。",
            )
        if result.rebooted:
            return (
                True,
                f"固件 {result.image.version_text} 已写入并校验，设备已重启；"
                f"原 Flash 备份：{result.backup}。请重新插拔鼠标后点击「刷新」。",
            )
        return (
            False,
            "固件已写入并校验，但设备仍停留在 Bootloader。"
            "请拔插 USB 后重试；原 Flash 备份已保存。",
        )

    def _upgrade_done(self, future: Future):
        try:
            ok, message = future.result()
        except Exception as error:  # noqa: BLE001
            ok, message = False, f"固件升级失败：{error}"
        self.upgradeDone.emit(ok, message)

    @pyqtSlot(int)
    def _set_upgrade_progress(self, value: int):
        value = max(0, min(100, int(value)))
        if value != self._upgrade_progress:
            self._upgrade_progress = value
            self.upgradeProgressChanged.emit()

    @pyqtSlot(bool, str)
    def _upgrade_finished(self, ok: bool, message: str):
        self._busy = False
        self._upgrading = False
        if ok:
            self._upgrade_progress = 100
        self._message = message
        self.busyChanged.emit()
        self.upgradingChanged.emit()
        self.upgradeProgressChanged.emit()
        self.messageChanged.emit()


def main() -> int:
    parser = argparse.ArgumentParser(description="INPHIC X9 PRO 图形配置界面")
    parser.add_argument("--autostart", action="store_true", help="登录时等待系统托盘就绪")
    add_connection_arguments(parser)
    args = parser.parse_args()
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Open INPHIC")
    app.setDesktopFileName("open-inphic")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "ui" / "open-inphic.png")))
    app.setQuitOnLastWindowClosed(False)
    if not args.autostart and not QSystemTrayIcon.isSystemTrayAvailable():
        print("未找到系统托盘。请启用桌面的通知区域后再启动。", file=sys.stderr)
        return 1

    controller = Controller(args.device, args.connection)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"backend": controller, "visible": False})
    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parent / "ui" / "Main.qml")))
    try:
        windows = engine.rootObjects()
        if not windows:
            return 1
        window = windows[0]
        if not isinstance(window, QQuickWindow):
            return 1
        tray = Tray(app, window, controller)
        # 启动时只显示托盘图标，设置窗口由托盘图标或菜单按需打开。
        tray.show(window_visible=False)
        return app.exec()
    finally:
        controller.executor.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
