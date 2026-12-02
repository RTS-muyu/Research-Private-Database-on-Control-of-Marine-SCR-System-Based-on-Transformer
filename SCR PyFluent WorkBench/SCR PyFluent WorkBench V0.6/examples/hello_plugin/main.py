# -*- coding: utf-8 -*-
"""示例插件：演示 ctx 的界面扩展点、事件与后台任务。

将整个 hello_plugin 文件夹复制到 <安装目录>\\plugins\\ 后重启软件即可。
"""

_dialog = None


def register(ctx):
    global _dialog
    ctx.log("hello_plugin 已加载")

    panel = ctx.add_panel("网格检查示例", {
        "type": "column",
        "children": [
            {"type": "note", "text": "声明式界面由主程序统一渲染"},
            {"type": "row", "children": [
                {"type": "label", "text": "面 ID", "width": 56},
                {"type": "line_edit", "name": "face_id", "value": "1"},
            ]},
            {"type": "row", "children": [
                {"type": "check_box", "name": "report", "text": "生成报告"},
                {"type": "stretch"},
            ]},
            {"type": "row", "children": [
                {"type": "button", "text": "开始检查", "style": "primary",
                 "on_click": lambda: _check(ctx, panel)},
                {"type": "stretch"},
            ]},
        ],
    })
    _dialog = ctx.add_dialog("网格检查", {
        "type": "column",
        "children": [
            {"type": "label", "text": "检查完成"},
            {"type": "note", "text": "这是插件声明的独立对话框"},
        ],
    })

    ctx.add_button("网格检查", lambda: _check(ctx, panel))
    ctx.add_status("示例插件已就绪")
    ctx.add_menu("插件工具", [
        {"text": "网格检查", "on_click": lambda: _check(ctx, panel)},
    ])
    ctx.on("session_ready", lambda payload: ctx.log("会话已就绪"))
    ctx.settings.set("last_check", "从未运行")


def _check(ctx, panel):
    face_id = panel.value("face_id")
    want_report = panel.value("report")
    session = ctx.get_session()
    if session is None:
        ctx.log("未连接 Fluent，无法检查", "warn")
        _dialog.open()
        return

    def work():
        ctx.log(f"检查面 {face_id}，生成报告={want_report}")
        ctx.settings.set("last_check", f"面 {face_id}")
        ctx.call_ui(_dialog.open)

    ctx.run_async(work)


def on_session_ready():
    pass


def unregister():
    pass
