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

    function syncSleep() {
        const device = window.backend.editor
        const bluetooth = sleepConnection.currentIndex === 1
        sleepBox.currentIndex = bluetooth ? device.bluetoothSleepIndex : device.sleepIndex
        deepSleepBox.currentIndex = bluetooth ? device.bluetoothDeepSleepIndex : device.deepSleepIndex
    }

    Connections {
        target: window.backend
        function onEditorChanged() {
            const device = window.backend.device
            modeBox.currentIndex = device.modeIndex
            slotBox.currentIndex = device.slotIndex
            rateBox.currentIndex = device.rateIndex
            usbRateBox.currentIndex = device.usbRateIndex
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
            dpiField.text = slotBox.currentIndex < 0
                ? "" : String(device.slotValues[slotBox.currentIndex])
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
    }

    footer: Label {
        objectName: "operationStatus"
        padding: 10
        text: window.backend.message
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
                visible: tabs.currentIndex === 0
                Label { text: "配置模式"; font.weight: Font.DemiBold }
                Label {
                    text: "每个配置分别记住当前 DPI 档位和两种连接的回报率。"
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true

                    ComboBox {
                        id: modeBox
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
                    text: "选择档位后，可切换到该档，也可只修改该档的 DPI。数值越大，指针移动越快。"
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "目标档位" }
                    ComboBox {
                        id: slotBox
                        objectName: "dpiSlot"
                        Layout.fillWidth: true
                        model: window.backend.editor.slotLabels
                        currentIndex: -1
                        enabled: window.editable
                        Accessible.name: "DPI 档位"
                        onActivated: index => {
                            dpiField.text = String(window.backend.device.slotValues[index])
                        }
                    }

                    Button {
                        objectName: "applySlot"
                        text: "切换档位"
                        enabled: window.editable && slotBox.currentIndex >= 0
                        onClicked: window.backend.set_slot(window.backend.device.slotNumbers[slotBox.currentIndex])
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
                        text: "保存数值"
                        enabled: dpiField.enabled && dpiField.supported
                        onClicked: window.backend.set_dpi(
                            window.backend.device.slotNumbers[slotBox.currentIndex],
                            Number(dpiField.text)
                        )
                    }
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
                        onClicked: window.backend.set_rate(rateBox.currentIndex)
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
                        onClicked: window.backend.set_usb_rate(usbRateBox.currentIndex)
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
                            ledSpeedBox.visible ? ledSpeedBox.currentIndex : 3 - window.backend.device.ledSpeed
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
                        onClicked: window.backend.download_firmware()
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

                ProgressBar {
                    objectName: "upgradeProgress"
                    Layout.fillWidth: true
                    visible: window.backend.upgrading
                    from: 0
                    to: 100
                    value: window.backend.upgradeProgress
                }
            }

        }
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
                text: "请确认鼠标已通过 USB 数据线连接。升级过程中不要断开 USB 或退出应用。升级前会自动把原 Flash 备份到用户主目录。"
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        onAccepted: window.backend.upgrade_firmware()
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
