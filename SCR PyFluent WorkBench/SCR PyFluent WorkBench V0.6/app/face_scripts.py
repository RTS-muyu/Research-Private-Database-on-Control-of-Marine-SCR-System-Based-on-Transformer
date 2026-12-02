# -*- coding: utf-8 -*-
"""面配置脚本校验与模板（设计文档 7.3.6 / 7.3.7）。

识别规则：选中的 .py 内必须有一个顶层主函数，可额外包含一个无参
priority() 函数用于声明执行优先级；
脚本不得自行调用 launch_fluent()，检测到即报错。
"""
import ast
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "templates"
WRITE_TEMPLATE = TEMPLATE_DIR / "face_write_template.py"
READ_TEMPLATE = TEMPLATE_DIR / "face_read_template.py"


class ScriptError(Exception):
    """脚本不满足识别规则。"""


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def validate_script(path: str) -> str:
    """校验脚本并返回主函数名；不合法时抛 ScriptError。

    允许一个主函数 + 可选的无参 priority()；priority() 返回数字，
    数值越大越先执行，缺省为 0。
    """
    file = Path(path)
    if not file.is_file():
        raise ScriptError("脚本文件不存在")
    if file.suffix.lower() != ".py":
        raise ScriptError("脚本必须是 .py 文件")
    try:
        source = file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ScriptError("脚本必须是 UTF-8 编码") from None
    try:
        tree = ast.parse(source, filename=str(file))
    except SyntaxError as exc:
        raise ScriptError(f"脚本语法错误：第 {exc.lineno} 行 {exc.msg}") from None

    functions = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    priority_funcs = [node for node in functions if node.name == "priority"]
    main_funcs = [node for node in functions if node.name != "priority"]
    if len(priority_funcs) > 1:
        raise ScriptError("priority() 只能定义一个")
    if len(main_funcs) != 1:
        raise ScriptError(
            "脚本必须包含一个顶层主函数（可额外包含 priority()，"
            f"当前主函数 {len(main_funcs)} 个）"
        )
    if priority_funcs:
        args = priority_funcs[0].args
        if (args.posonlyargs or args.args or args.vararg
                or args.kwonlyargs or args.kwarg):
            raise ScriptError("priority() 不能带参数")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node.func) == "launch_fluent":
            raise ScriptError("脚本不得调用 launch_fluent()")

    return main_funcs[0].name


def copy_template(kind: str, target: str):
    """把模板复制到用户选定路径。kind 取 write / read。"""
    source = WRITE_TEMPLATE if kind == "write" else READ_TEMPLATE
    if not source.is_file():
        raise ScriptError(f"模板文件缺失：{source}")
    shutil.copyfile(source, target)
    return target
