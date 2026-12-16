import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window

    required property var backend
    property bool allowExit: false
    readonly property bool editable: backend.device.configurable && !backend.busy

    title: "INPHIC X9 PRO"
    width: 640
    height: 720
    minimumWidth: 448
    minimumHeight: 420
    visible: true

    onClosing: close => {
        if (window.allowExit)
            return
        close.accepted = false
        if (backend.canHide())
            window.hide()
    }
    Component.onCompleted: backend.refresh()

    function fetchFirmware(source) {
        backend.download_firmware(source, firmwareModel.currentIndex, installerUrl.text.trim(),
            noHelper.checked, saveFirmware.checked)
    }

    function syncSlot() {
        const device = backend.device
        const index = device.slotNumbers.indexOf(slotBox.currentIndex + 1)
        dpiField.text = index < 0 ? "" : String(device.slotValues[index])
    }

    function syncMode() {
        const device = backend.device
        const mode = modeBox.currentIndex
        slotBox.currentIndex = device.levels[mode] ?? -1
        rateBox.currentIndex = device.rates[mode] ?? -1
        usbRateBox.currentIndex = device.usbRates[mode] ?? -1
        syncSlot()
    }

    function syncSleep() {
        const device = window.backend.editor
        const bluetooth = sleepConnection.currentIndex === 1
        sleepBox.currentIndex = bluetooth ? device.bluetoothSleepIndex : device.sleepIndex
        deepSleepBox.currentIndex = bluetooth ? device.bluetoothDeepSleepIndex : device.deepSleepIndex
    }

    Connections {
        target: window.backend
        function onProfileSelected(name) {
            profilesBox.currentIndex = profilesBox.find(name)
            profileName.clear()
        }
        function onEditorChanged() {
            const device = window.backend.device
            if (modeBox.currentIndex < 0 || modeBox.activeMode !== device.modeIndex)
                modeBox.currentIndex = device.modeIndex
            modeBox.activeMode = device.modeIndex
            window.syncMode()
            ledDirection.currentIndex = device.ledDirection
            ledEffectBox.currentIndex = device.ledEffectIndex
            ledBrightnessBox.currentIndex = device.ledBrightness
            ledSpeedBox.currentIndex = 3 - device.ledSpeed
            window.syncSleep()
            liftBox.currentIndex = device.liftIndex
            // 开关的 checked 会在用户点击时断开绑定，刷新后按回读值重新对齐。
            flagUltraLowDelay.checked = device.flags.ultra_low_delay
            flagUltraLowPower.checked = device.flags.ultra_low_power
            flagRippleControl.checked = device.flags.ripple_control
            flagMoveWakeUp.checked = device.flags.move_wake_up
            flagLineCorrect.checked = device.flags.line_correct
        }
    }

    header: TabBar {
        id: tabs
        objectName: "settingsTabs"
        onCurrentIndexChanged: scroll.contentItem.contentY = 0
        TabButton { text: "指针性能" }
        TabButton { text: "灯效与休眠" }
        TabButton { text: "高级功能" }
        TabButton { text: "固件升级" }
        TabButton { text: "配置文件" }
        TabButton { text: "按键" }
    }

    footer: Label {
        textFormat: Text.PlainText
        objectName: "operationStatus"
        padding: 10
        text: window.backend.message
        maximumLineCount: 4
        elide: Text.ElideRight
        wrapMode: Text.Wrap
    }

    ScrollView {
        id: scroll
        objectName: "scroll"
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            x: 12
            y: 12
            width: scroll.availableWidth - 24
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    spacing: 4

                    Label {
                        text: window.backend.device.online && window.backend.device.model !== "—"
                            ? "INPHIC " + window.backend.device.model
                            : "INPHIC X9 PRO"
                        font.weight: Font.DemiBold
                    }

                    Label {
                        objectName: "connectionStatus"
                        text: window.backend.device.online ? window.backend.device.connection + " · 在线"
                            : window.backend.device.connected ? window.backend.device.connection + " · 鼠标离线"
                            : "等待连接"
                    }
                }

                Item { Layout.fillWidth: true }

                CheckBox {
                    objectName: "autostart"
                    text: "开机自启动"
                    checked: window.backend.autostart
                    onToggled: {
                        window.backend.setAutostart(checked)
                        checked = window.backend.autostart
                    }
                }

                Button {
                    objectName: "refresh"
                    text: "刷新"
                    enabled: !window.backend.busy
                    onClicked: window.backend.refresh()
                }
            }

            Panel {
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Metric { title: "电量"; value: window.backend.device.battery }
                    Metric { title: "型号"; value: window.backend.device.model }
                    Metric { title: "配置模式"; value: window.backend.device.mode }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Metric { title: "鼠标固件"; value: window.backend.device.firmware }
                    Metric {
                        title: "接收器"
                        value: window.backend.device.receiverSummary
                        visible: value !== "—"
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 5
                ButtonEditor {
                    Layout.fillWidth: true
                    backend: window.backend
                }
            }

            Panel {
                visible: tabs.currentIndex === 0
                Label { text: "配置模式"; font.weight: Font.DemiBold }
                Label {
                    text: "当前使用模式 " + window.backend.device.mode + "。选择模式即可编辑档位和回报率，点击切换配置才会激活。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true

                    ComboBox {
                        id: modeBox
                        property int activeMode: -1
                        onActivated: window.syncMode()
                        objectName: "configMode"
                        Layout.fillWidth: true
                        model: window.backend.editor.modeLabels
                        currentIndex: -1
                        enabled: window.editable
                        Accessible.name: "配置模式"
                    }

                    Button {
                        objectName: "applyMode"
                        text: "切换配置"
                        enabled: window.editable && modeBox.currentIndex >= 0
                        onClicked: window.backend.set_mode(modeBox.currentIndex)
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 0
                Label { text: "指针速度（DPI）"; font.weight: Font.DemiBold }

                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: "档位数值由所有模式共享。保存数值可启用空档，正在使用的档位不能停用。"
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "目标档位" }
                    ComboBox {
                        id: slotBox
                        objectName: "dpiSlot"
                        Layout.fillWidth: true
                        model: window.backend.editor.allSlots
                        readonly property bool used: window.backend.device.slotNumbers.includes(currentIndex + 1)
                        currentIndex: -1
                        enabled: window.editable
                        Accessible.name: "DPI 档位"
                        onActivated: window.syncSlot()
                    }

                    Button {
                        objectName: "applySlot"
                        text: "切换档位"
                        enabled: window.editable && slotBox.used
                        onClicked: window.backend.set_slot(slotBox.currentIndex + 1, modeBox.currentIndex)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true

                    Label { text: "档位数值" }
                    TextField {
                        id: dpiField
                        readonly property var values: window.backend.editor.supportedDpi
                        readonly property bool supported: acceptableInput && values.includes(Number(text))
                        objectName: "dpiValue"
                        Layout.fillWidth: true
                        placeholderText: "档位数值（DPI）"
                        Accessible.name: "档位数值（DPI）"
                        validator: IntValidator { bottom: 1; top: 65535 }
                        inputMethodHints: Qt.ImhDigitsOnly
                        selectByMouse: true
                        enabled: window.editable && slotBox.currentIndex >= 0
                    }

                    Button {
                        objectName: "applyDpi"
                        text: slotBox.used ? "保存数值" : "启用档位"
                        enabled: dpiField.enabled && dpiField.supported
                        onClicked: window.backend.set_dpi(
                            slotBox.currentIndex + 1,
                            Number(dpiField.text)
                        )
                    }
                }
                Button {
                    objectName: "disableSlot"
                    text: "停用所选档位"
                    enabled: window.editable && slotBox.used
                        && !window.backend.device.levels.includes(slotBox.currentIndex)
                    onClicked: window.backend.disable_slot(slotBox.currentIndex + 1)
                }
                Label {
                    objectName: "dpiHint"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    visible: dpiField.enabled && !dpiField.supported && dpiField.values.length > 0
                    text: visible ? "设备不支持该数值，最接近的可用值为 " + dpiField.values.reduce(
                        (a, b) => Math.abs(a - Number(dpiField.text)) <= Math.abs(b - Number(dpiField.text)) ? a : b
                    ) + " DPI。" : ""
                }
            }

            Panel {
                visible: tabs.currentIndex === 0
                Label { text: "回报率"; font.weight: Font.DemiBold }
                Label {
                    text: window.backend.device.flags.ultra_low_power
                        ? "超低功耗已开启，回报率固定为 125 Hz。请先在「高级功能」中关闭超低功耗。"
                        : "回报率越高，鼠标每秒上报的位置越多。两种连接分别保存。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true

                    Label { text: "2.4G"; Layout.preferredWidth: 52 }

                    ComboBox {
                        id: rateBox
                        objectName: "pollingRate"
                        Layout.fillWidth: true
                        model: window.backend.editor.rateLabels
                        currentIndex: -1
                        enabled: window.editable && !window.backend.device.flags.ultra_low_power
                        Accessible.name: "2.4G 回报率"
                    }

                    Button {
                        objectName: "applyRate"
                        text: "保存"
                        enabled: rateBox.enabled && rateBox.currentIndex >= 0
                        onClicked: window.backend.set_rate(rateBox.currentIndex, modeBox.currentIndex)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true

                    Label { text: "有线"; Layout.preferredWidth: 52 }

                    ComboBox {
                        id: usbRateBox
                        objectName: "usbPollingRate"
                        Layout.fillWidth: true
                        model: window.backend.editor.rateLabels
                        currentIndex: -1
                        enabled: window.editable && !window.backend.device.flags.ultra_low_power
                        Accessible.name: "有线回报率"
                    }

                    Button {
                        objectName: "applyUsbRate"
                        text: "保存"
                        enabled: usbRateBox.enabled && usbRateBox.currentIndex >= 0
                        onClicked: window.backend.set_usb_rate(usbRateBox.currentIndex, modeBox.currentIndex)
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 1
                Label { text: "灯效"; font.weight: Font.DemiBold }
                Label {
                    text: "选择灯效后，可调整该模式支持的参数。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "模式"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: ledEffectBox
                                readonly property int effect: window.backend.editor.ledEffects[currentIndex] ?? -1
                                objectName: "ledEffect"
                                Layout.fillWidth: true
                                model: window.backend.editor.ledEffectLabels
                                currentIndex: -1
                                enabled: window.editable
                                Accessible.name: "灯效模式"
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: ledEffectBox.effect !== 1
                            Label { text: "亮度"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: ledBrightnessBox
                                objectName: "ledBrightness"
                                Layout.fillWidth: true
                                model: ["最暗", "较暗", "较亮", "最亮"]
                                currentIndex: -1
                                enabled: window.editable
                                Accessible.name: "亮度"
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: ledEffectBox.effect !== 1 && ledEffectBox.effect !== 5
                            Label { text: "速度"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: ledSpeedBox
                                objectName: "ledSpeed"
                                Layout.fillWidth: true
                                model: ["最慢", "较慢", "较快", "最快"]
                                currentIndex: -1
                                enabled: window.editable
                                Accessible.name: "速度"
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "方向"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: ledDirection
                                objectName: "ledDirection"
                                Layout.fillWidth: true
                                model: ["反向", "正向"]
                                enabled: window.editable
                                Accessible.name: "灯效方向"
                            }
                        }
                    }

                    Button {
                        objectName: "applyLed"
                        text: "保存灯效"
                        Layout.minimumWidth: 88
                        Layout.alignment: Qt.AlignVCenter
                        enabled: window.editable && ledEffectBox.currentIndex >= 0
                        onClicked: window.backend.apply_led(
                            ledEffectBox.currentIndex,
                            ledBrightnessBox.visible ? ledBrightnessBox.currentIndex : window.backend.device.ledBrightness,
                            ledSpeedBox.visible ? ledSpeedBox.currentIndex : 3 - window.backend.device.ledSpeed,
                            ledDirection.currentIndex
                        )
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 1
                Label { text: "休眠"; font.weight: Font.DemiBold }
                Label {
                    text: sleepConnection.currentIndex === 1
                        ? "蓝牙休眠使用设备代码，实际时长尚未确认。"
                        : "鼠标静止后先进入一级休眠，继续静止后进入深度休眠。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                ComboBox {
                    id: sleepConnection
                    objectName: "sleepConnection"
                    Layout.fillWidth: true
                    model: ["2.4G 休眠", "蓝牙休眠"]
                    enabled: window.editable
                    Accessible.name: "休眠设置的连接方式"
                    onActivated: window.syncSleep()
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "一级"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: sleepBox
                                objectName: "sleepTime"
                                Layout.fillWidth: true
                                model: sleepConnection.currentIndex === 1
                                    ? ["代码 0", "代码 1", "代码 2", "代码 3", "代码 4", "代码 5", "代码 6", "代码 7"]
                                    : window.backend.editor.sleepLabels
                                currentIndex: -1
                                enabled: window.editable
                                Accessible.name: "一级休眠时间"
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "深度"; Layout.preferredWidth: 52 }
                            ComboBox {
                                id: deepSleepBox
                                objectName: "deepSleepTime"
                                Layout.fillWidth: true
                                model: sleepConnection.currentIndex === 1
                                    ? sleepBox.model : window.backend.editor.deepSleepLabels
                                currentIndex: -1
                                enabled: window.editable
                                Accessible.name: "深度休眠时间"
                            }
                        }
                    }

                    Button {
                        objectName: "applySleep"
                        text: "保存休眠"
                        Layout.minimumWidth: 88
                        Layout.alignment: Qt.AlignVCenter
                        enabled: window.editable && sleepBox.currentIndex >= 0 && deepSleepBox.currentIndex >= 0
                        onClicked: window.backend.set_sleep(sleepBox.currentIndex, deepSleepBox.currentIndex,
                                                            sleepConnection.currentIndex === 1)
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 2
                Label { text: "高级功能"; font.weight: Font.DemiBold }
                Label {
                    text: "此页调整立即写入鼠标。部分功能的实际效果取决于固件。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "鼠标抬起高度" }
                        Label {
                            text: "鼠标抬离桌面达到此高度时，指针停止移动。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    ComboBox {
                        id: liftBox
                        objectName: "liftHeight"
                        Layout.preferredWidth: 130
                        Layout.alignment: Qt.AlignVCenter
                        model: window.backend.editor.liftLabels
                        currentIndex: -1
                        enabled: window.editable
                        Accessible.name: "鼠标抬起高度"
                        onActivated: window.backend.set_lift(index)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "超低延迟" }
                        Label {
                            text: "减少移动鼠标到指针响应之间的延迟。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    Switch {
                        id: flagUltraLowDelay
                        objectName: "flag_ultra_low_delay"
                        Layout.alignment: Qt.AlignVCenter
                        checked: window.backend.device.flags.ultra_low_delay
                        enabled: window.editable
                        onToggled: {
                            if (checked !== window.backend.device.flags.ultra_low_delay)
                                window.backend.set_flag("ultra_low_delay", checked)
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "超低功耗" }
                        Label {
                            text: "将回报率固定为 125 Hz 以节省电量。调整回报率前请先关闭此项。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    Switch {
                        id: flagUltraLowPower
                        objectName: "flag_ultra_low_power"
                        Layout.alignment: Qt.AlignVCenter
                        checked: window.backend.device.flags.ultra_low_power
                        enabled: window.editable
                        onToggled: {
                            if (checked !== window.backend.device.flags.ultra_low_power)
                                window.backend.set_flag("ultra_low_power", checked)
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "波纹控制" }
                        Label {
                            text: "减轻快速移动时指针轨迹的抖动。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    Switch {
                        id: flagRippleControl
                        objectName: "flag_ripple_control"
                        Layout.alignment: Qt.AlignVCenter
                        checked: window.backend.device.flags.ripple_control
                        enabled: window.editable
                        onToggled: {
                            if (checked !== window.backend.device.flags.ripple_control)
                                window.backend.set_flag("ripple_control", checked)
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "移动唤醒" }
                        Label {
                            text: "深度休眠后，移动鼠标即可唤醒。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    Switch {
                        id: flagMoveWakeUp
                        objectName: "flag_move_wake_up"
                        Layout.alignment: Qt.AlignVCenter
                        checked: window.backend.device.flags.move_wake_up
                        enabled: window.editable
                        onToggled: {
                            if (checked !== window.backend.device.flags.move_wake_up)
                                window.backend.set_flag("move_wake_up", checked)
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Label { text: "直线修正" }
                        Label {
                            text: "自动修正细微偏移，方便画直线。"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }

                    Switch {
                        id: flagLineCorrect
                        objectName: "flag_line_correct"
                        Layout.alignment: Qt.AlignVCenter
                        checked: window.backend.device.flags.line_correct
                        enabled: window.editable
                        onToggled: {
                            if (checked !== window.backend.device.flags.line_correct)
                                window.backend.set_flag("line_correct", checked)
                        }
                    }
                }
            }

            Panel {
                visible: tabs.currentIndex === 3
                Label { text: "固件升级"; font.weight: Font.DemiBold }
                Label {
                    text: "固件升级需要把鼠标切换到 USB 有线模式并用数据线连接。升级开始前会自动备份原 Flash，过程中请勿断开 USB。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Label {
                    Layout.fillWidth: true
                    text: "当前鼠标固件 " + window.backend.device.firmware
                        + " · 接收器固件 " + window.backend.device.receiverFirmware
                    wrapMode: Text.WordWrap
                }

                Label {
                    Layout.fillWidth: true
                    text: window.backend.firmwareFileInfo.length > 0
                        ? window.backend.firmwareFileInfo : "未选择固件文件"
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }

                CheckBox {
                    objectName: "forceUpgrade"
                    text: "强制重刷相同版本 / 降级"
                    visible: window.backend.firmwareReady
                    checked: window.backend.forceUpgrade
                    enabled: !window.backend.busy
                    onToggled: window.backend.setForceUpgrade(checked)
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Button {
                        objectName: "chooseFirmware"
                        text: "选择固件…"
                        enabled: !window.backend.busy
                        onClicked: window.backend.choose_firmware()
                    }

                    Button {
                        objectName: "downloadFirmware"
                        text: "在线获取固件"
                        enabled: !window.backend.busy
                        onClicked: window.fetchFirmware("online")
                    }

                    Button {
                        objectName: "applyFirmware"
                        text: "开始升级"
                        enabled: !window.backend.busy && window.backend.firmwareReady
                            && (!window.backend.firmwareNeedsForce
                                || window.backend.forceUpgrade)
                        onClicked: upgradeDialog.open()
                    }
                }

                RowLayout {
                    enabled: !window.backend.busy
                    Button {
                        objectName: "chooseInstaller"
                        text: "从安装包提取…"
                        onClicked: window.fetchFirmware("installer")
                    }
                    Button {
                        objectName: "previewFirmware"
                        text: "仅预演"
                        enabled: window.backend.firmwareReady
                        onClicked: window.backend.upgrade_firmware(true, firmwareModel.currentIndex, "", "")
                    }
                }

                CheckBox {
                    id: advancedFirmware
                    text: "型号与高级选项"
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: advancedFirmware.checked
                    enabled: !window.backend.busy
                    ComboBox {
                        id: firmwareModel
                        objectName: "firmwareModel"
                        Layout.fillWidth: true
                        model: window.backend.firmwareModels
                        Accessible.name: "固件目标型号"
                    }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: "支持的接收器：" + window.backend.receiverModels.join("、")
                    }
                    Button {
                        text: "从已解包的英云主程序提取…"
                        onClicked: window.fetchFirmware("app_exe")
                    }
                    CheckBox { id: noHelper; text: "禁止下载解包辅助工具" }
                    CheckBox { id: saveFirmware; text: "提取时另选固件保存路径" }
                    TextField {
                        id: installerUrl
                        Layout.fillWidth: true
                        placeholderText: "自定义安装包 URL（留空使用官方地址）"
                    }
                    TextField {
                        id: bootNode
                        Layout.fillWidth: true
                        placeholderText: "USB / Bootloader 节点（留空自动查找）"
                    }
                    TextField {
                        id: backupPath
                        Layout.fillWidth: true
                        placeholderText: "原 Flash 备份文件路径（留空自动生成）"
                    }
                }

                ProgressBar {
                    objectName: "upgradeProgress"
                    Layout.fillWidth: true
                    visible: window.backend.upgrading
                    from: 0
                    to: 100
                    value: window.backend.upgradeProgress
                }
            }

            Panel {
                id: files
                visible: tabs.currentIndex === 4
                enabled: !window.backend.busy
                readonly property bool selected: profilesBox.currentIndex >= 0
                readonly property bool named: profileName.text.trim().length > 0

                function run(action) {
                    window.backend.profile_action(action, profilesBox.currentText,
                        profileName.text.trim(), destination.currentIndex - 1)
                }

                Label { text: "本地配置文件"; font.weight: Font.DemiBold }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: "新建会读取鼠标的四个模式、DPI 档位、灯效和高级设置。导入只保存到本机。"
                }
                TextField {
                    id: profileName
                    objectName: "profileName"
                    Layout.fillWidth: true
                    maximumLength: 48
                    placeholderText: "新建、导入、复制或重命名时填写新名称"
                }
                RowLayout {
                    Button {
                        objectName: "newProfile"
                        text: "新建快照"
                        enabled: files.named && window.editable
                        onClicked: files.run("new")
                    }
                    Button { text: "导入…"; enabled: files.named; onClicked: files.run("import") }
                }
                ComboBox {
                    id: profilesBox
                    objectName: "profilesBox"
                    Layout.fillWidth: true
                    model: window.backend.profileNames
                    displayText: currentIndex < 0 ? "暂无配置" : currentText
                    Accessible.name: "本地配置文件"
                }
                GridLayout {
                    columns: 3
                    enabled: files.selected
                    Button { text: "复制"; enabled: files.named; onClicked: files.run("copy") }
                    Button { text: "重命名"; enabled: files.named; onClicked: files.run("rename") }
                    Button { text: "导出…"; onClicked: files.run("export") }
                    Button { text: "覆盖保存"; enabled: window.editable; onClicked: confirm.ask("update", text) }
                    Button { text: "删除"; onClicked: confirm.ask("delete", text) }
                }
                Label { text: "应用到鼠标"; font.weight: Font.DemiBold }
                ComboBox {
                    id: destination
                    objectName: "profileTarget"
                    Layout.fillWidth: true
                    model: ["完整恢复", "仅模式 1", "仅模式 2", "仅模式 3", "仅模式 4"]
                    Accessible.name: "应用范围"
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: destination.currentIndex === 0
                        ? "将覆盖四个模式和共享设置，并切换到保存时的模式。建议先新建快照备份。"
                        : "只复制保存时活动模式的 DPI 和两种回报率，保留共享设置。对应 DPI 须已启用。"
                }
                Button {
                    objectName: "applyProfile"
                    text: "应用配置"
                    enabled: window.editable && files.selected
                    onClicked: confirm.ask("apply", destination.currentText)
                }
            }
        }
    }

    Dialog {
        id: confirm
        objectName: "profileConfirm"
        property string action
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.width - 32, 380)
        standardButtons: Dialog.Ok | Dialog.Cancel
        function ask(key, label) {
            action = key
            title = "确认" + label
            open()
        }
        Label { text: profilesBox.currentText; wrapMode: Text.WrapAnywhere }
        onAccepted: files.run(action)
    }

    Dialog {
        id: upgradeDialog
        objectName: "upgradeDialog"
        title: "确认升级鼠标固件"
        modal: true
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.Ok | Dialog.Cancel
        width: Math.min(window.width - 48, 480)

        contentItem: ColumnLayout {
            width: Math.min(window.width - 96, 432)
            spacing: 10

            Label { text: "即将写入以下固件：" }
            Label {
                text: window.backend.firmwareFileInfo
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Label {
                text: "请确认鼠标已通过 USB 数据线连接。升级过程中不要断开 USB 或退出应用。升级前自动备份原 Flash。"
                    + "\n目标：" + firmwareModel.currentText + " · " + (bootNode.text.trim() || "自动查找 USB")
                    + "\n备份：" + (backupPath.text.trim() || "用户主目录")
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        onAccepted: window.backend.upgrade_firmware(false, firmwareModel.currentIndex,
            bootNode.text.trim(), backupPath.text.trim())
    }

    component Panel: Frame {
        default property alias items: body.data
        Layout.fillWidth: true
        contentItem: ColumnLayout {
            id: body
            spacing: 10
        }
    }

    component Metric: ColumnLayout {
        required property string title
        required property string value
        Layout.fillWidth: true
        spacing: 5

        Label { text: parent.title }
        Label {
            text: parent.value
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }
}
