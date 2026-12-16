import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: editor
    objectName: "buttonEditor"
    SystemPalette { id: colors }
    required property var backend
    readonly property var options: backend.buttonOptions
    readonly property var names: ["左键", "右键", "滚轮按下", "侧键 1", "侧键 2", "DPI 键", "滚轮向上", "滚轮向下"]
    property var draft: []
    property int selected: 0
    readonly property bool ready: backend.device.supportsButtons && !backend.busy
    readonly property bool changed: draft.some((code, i) => code !== backend.mapping[i])
    spacing: 10

    function assign(code) {
        let next = draft.slice()
        next[selected] = code
        draft = next
    }

    Connections {
        target: editor.backend
        function onMappingChanged() { editor.draft = editor.backend.mapping.slice() }
    }

    RowLayout {
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: editor.backend.device.supportsButtons
                ? "当前模式 " + editor.backend.device.mode
                  + (editor.draft.length ? " · 点击按键修改映射" : " · 请先读取按键")
                : "请通过 USB 或 2.4G 连接 X9 PRO"
        }
        Button {
            objectName: "readButtons"
            text: editor.changed ? "放弃修改并重读" : "读取按键"
            enabled: editor.ready
            onClicked: editor.backend.readButtons()
        }
    }

    Item {
        Layout.fillWidth: true
        implicitHeight: 270
        enabled: editor.ready && editor.draft.length === 8

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(208, parent.width * 0.5)
            height: 264
            radius: 76
            color: colors.alternateBase
            border.color: colors.mid
            Repeater {
                model: 2
                Rectangle {
                    required property int index
                    x: -4
                    y: 113 + index * 52
                    width: 8
                    height: 43
                    radius: 4
                    color: editor.selected === 4 - index ? colors.highlight : colors.mid
                }
            }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 1
                height: 146
                color: colors.mid
            }
            Rectangle {
                y: 526
                width: parent.width
                height: 1
                color: colors.mid
            }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 52
                width: 30
                height: 78
                radius: 15
                color: colors.midlight
            }
        }

        Repeater {
            model: editor.names
            ToolButton {
                required property int index
                required property string modelData
                objectName: "mouseButton" + index
                width: Math.min(136, parent.width / 3)
                height: 60
                x: (parent.width - width) / 2 + [ -1, 1, 0, -1, -1, 0, 0, 0 ][index] * width
                y: [22, 22, 68, 172, 106, 201, 4, 132][index]
                checked: editor.selected === index
                background: Rectangle {
                    radius: 9
                    color: colors.highlight
                    opacity: parent.checked ? 0.22 : parent.hovered ? 0.1 : 0
                    border.color: colors.highlight
                }
                text: modelData + "\n" + (editor.draft.length ? editor.backend.buttonLabel(editor.draft[index]) : "—")
                contentItem: Text {
                    text: parent.text
                    color: colors.text
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                onClicked: editor.selected = index
                ToolTip.visible: hovered
                ToolTip.text: text
            }
        }
    }

    RowLayout {
        enabled: editor.ready && editor.draft.length === 8
        Label { text: editor.names[editor.selected]; font.bold: true }
        ComboBox {
            id: category
            objectName: "buttonCategory"
            model: ["鼠标及其他", "键盘 / 快捷键"]
        }
        ComboBox {
            id: action
            objectName: "buttonAction"
            Layout.fillWidth: true
            model: category.currentIndex ? editor.options.keys : editor.options.actions
        }
        Button {
            text: "指定"
            objectName: "assignButton"
            onClicked: {
                let mask = 0
                for (let i = 0; i < modifiers.count; ++i)
                    if (modifiers.itemAt(i).checked) mask |= 1 << i
                editor.assign(category.currentIndex
                    ? ((mask ? 0x3000 : 0x2000) | (mask << 8) | editor.options.usages[action.currentIndex])
                    : editor.options.codes[action.currentIndex])
            }
        }
    }

    RowLayout {
        visible: category.currentIndex === 1
        Repeater {
            id: modifiers
            model: editor.options.modifiers
            CheckBox { required property string modelData; text: modelData }
        }
    }

    Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: editor.draft.length && !editor.draft.includes(0x4181)
            ? "请至少保留一个左键单击。"
            : "实验功能 · 应用前自动备份。写入 Flash 时请勿断开设备或切换模式。"
    }
    RowLayout {
        Button {
            text: "恢复默认映射"
            objectName: "defaultButtons"
            enabled: editor.ready && editor.draft.length === 8
            onClicked: editor.draft = editor.options.defaults.slice()
        }
        Item { Layout.fillWidth: true }
        Button {
            objectName: "applyButtons"
            text: editor.changed ? "备份并应用" : "重新载入配置"
            highlighted: true
            enabled: editor.ready && editor.draft.length === 8 && editor.draft.includes(0x4181)
            onClicked: editor.backend.applyButtons(editor.draft)
        }
    }
}
