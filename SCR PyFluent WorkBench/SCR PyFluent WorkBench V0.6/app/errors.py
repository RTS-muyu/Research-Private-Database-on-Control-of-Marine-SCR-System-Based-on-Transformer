# -*- coding: utf-8 -*-
"""失败归类（设计文档 4.5.3 / 4.5.4 / 4.5.6）。

把原始异常翻译成「结论 + 建议动作 + 严重性 + 是否自动重试」，
默认视图不暴露异常类名，类名与 traceback 只进详情区与日志。
"""
import traceback
from dataclasses import dataclass

SEV_RETRY = "retry"     # 可重试 #00A6E0
SEV_WARN = "warn"       # 需用户干预 #E8A33D
SEV_FATAL = "fatal"     # 不可恢复 #D9534F

SEVERITY_COLORS = {
    SEV_RETRY: "#00A6E0",
    SEV_WARN: "#E8A33D",
    SEV_FATAL: "#D9534F",
}

# (关键字, 标题, 建议动作, 严重性, 是否自动重试)
_RULES = [
    (
        ("license", "licence", "licensing"),
        "license 不足，无法启动 Fluent",
        "请释放一个求解器 license，或返回上一步更换版本",
        SEV_WARN, False,
    ),
    (
        ("address already in use", "port is in use", "10048"),
        "启动端口被占用",
        "重试将自动更换端口后再次启动",
        SEV_RETRY, True,
    ),
    (
        ("timeout", "timed out", "超时"),
        "Fluent 启动超时（3 分钟）",
        "license 服务器响应慢或机器负载过高，可重试或延长超时",
        SEV_RETRY, True,
    ),
    (
        ("connection refused", "connectionrefused", "10061",
         "failed to connect", "connect failed", "unavailable",
         "connection reset"),
        "无法连接该 Fluent 实例",
        "端口或密码可能已失效，重试将重新扫描实例列表",
        SEV_RETRY, True,
    ),
    (
        ("modulenotfound", "importerror", "no module named"),
        "运行环境不完整",
        "ansys-fluent-core 关键依赖缺失，请返回环境扫描重建",
        SEV_FATAL, False,
    ),
    (
        ("filenotfound", "no such file", "cannot find", "not found"),
        "找不到 Fluent 可执行文件",
        "路径可能已被移动或删除，请返回上一步重新指定",
        SEV_WARN, False,
    ),
    (
        ("not supported", "unsupported version", "version mismatch"),
        "所选版本与实例不匹配",
        "请返回上一步改选版本，或改接管目标",
        SEV_WARN, False,
    ),
]

# 无法归类时按阶段兜底，至少让用户知道失败发生在哪一步（4.5.4）
PHASE_FALLBACK = {
    "扫描": ("环境扫描未通过", "可重试一次，若仍失败请打开日志查看详情"),
    "连通性": ("连通性测试失败", "可返回修改版本或路径后重试"),
    "启动": ("正式启动失败", "可重试一次，或返回修改启动参数"),
    "接管": ("连接已有实例失败", "可重试一次，或改为新建实例"),
}


@dataclass
class Failure:
    severity: str
    title: str
    suggestion: str
    auto_retry: bool
    phase: str
    detail: str
    traceback_text: str

    @property
    def color(self) -> str:
        return SEVERITY_COLORS[self.severity]

    @property
    def retryable(self) -> bool:
        return self.severity != SEV_FATAL

    def summary_for_copy(self) -> str:
        """「复制错误详情」内容：结论 + 建议 + 原始异常，不含完整 traceback（4.5.8）。"""
        return (
            f"阶段：{self.phase}\n"
            f"结论：{self.title}\n"
            f"建议：{self.suggestion}\n"
            f"异常：{self.detail}"
        )


def classify(exc: BaseException | str, phase: str) -> Failure:
    """按 4.5.6 归类。phase 取值见 PHASE_FALLBACK。"""
    if isinstance(exc, BaseException):
        detail = f"{type(exc).__name__}: {exc}"
        tb = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
    else:
        detail = str(exc)
        tb = detail

    haystack = detail.lower()
    for keys, title, suggestion, severity, auto in _RULES:
        if any(k in haystack for k in keys):
            return Failure(severity, title, suggestion, auto, phase, detail, tb)

    title, suggestion = PHASE_FALLBACK.get(
        phase, ("连接流程失败", "可重试一次，若仍失败请打开日志查看详情")
    )
    return Failure(SEV_RETRY, title, suggestion, False, phase, detail, tb)
