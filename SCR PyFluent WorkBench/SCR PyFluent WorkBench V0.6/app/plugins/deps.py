# -*- coding: utf-8 -*-
"""插件依赖管理（设计文档 6.4）。

A 使用主 venv 内置包；B 安装插件自带 wheels；C 联网走镜像。
B、C 一律装到 plugins\\<name>\\deps 并挂到 sys.path，不改主虚拟环境。
冲突约束：只检测包名，插件 requires 不得包含内置包。
"""
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from app import settings_store
from app.plugins.manifest import normalize_package

DEFAULT_INDEX_URL = "https://pypi.tuna.tsinghua.edu.cn/simple"
INSTALL_TIMEOUT_S = 300
OPTIONAL_INSTALL_TIMEOUT_S = 3600     # 选装组件（如 CUDA torch）体积大，放宽超时

_builtin_cache: set[str] | None = None


class DependencyError(Exception):
    """依赖安装 / 冲突检查失败。"""


def builtin_packages() -> set[str]:
    """主 venv 中已安装的包名（A 方案可用范围）。"""
    global _builtin_cache
    if _builtin_cache is None:
        names = set()
        for dist in metadata.distributions():
            name = dist.metadata.get("Name")
            if name:
                names.add(normalize_package(name))
        _builtin_cache = names
    return _builtin_cache


def conflicts(requires: list[str], builtin: set[str] | None = None) -> list[str]:
    """返回与内置包重名的依赖（不比较版本）。"""
    pool = builtin if builtin is not None else builtin_packages()
    hit = []
    for spec in requires:
        name = normalize_package(spec.split(";")[0].strip().split(" ")[0])
        for sep in ("==", ">=", "<=", "~=", "!=", ">", "<", "["):
            name = name.split(sep)[0]
        if normalize_package(name) in pool:
            hit.append(name)
    return sorted(set(hit))


def deps_dir(folder: Path) -> Path:
    return Path(folder) / "deps"


def wheels_dir(folder: Path) -> Path:
    return Path(folder) / "wheels"


def has_wheels(folder: Path) -> bool:
    directory = wheels_dir(folder)
    return directory.is_dir() and any(directory.glob("*.whl"))


def ensure_on_path(folder: Path):
    """把插件 deps 目录挂到 sys.path（不存在则跳过）。"""
    target = deps_dir(folder)
    if target.is_dir():
        text = str(target)
        if text not in sys.path:
            sys.path.insert(0, text)


def _run_pip(args: list[str], python: str | None = None,
             timeout: int = INSTALL_TIMEOUT_S) -> str:
    cmd = [python or sys.executable, "-m", "pip", "install",
           "--disable-pip-version-check", "--no-warn-script-location"] + args
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise DependencyError(f"依赖安装超时（{timeout}s）") from None
    except OSError as exc:
        raise DependencyError(f"无法调用 pip：{exc}") from None
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout or "").splitlines()[-8:])
        raise DependencyError(f"pip 安装失败（退出码 {proc.returncode}）：\n{tail}")
    return proc.stdout or ""


def install_offline(folder: Path, python: str | None = None) -> bool:
    """B：插件自带 wheels 离线安装到 deps。无 wheels 时返回 False。"""
    wheels = sorted(wheels_dir(folder).glob("*.whl"))
    if not wheels:
        return False
    target = deps_dir(folder)
    target.mkdir(parents=True, exist_ok=True)
    _run_pip([
        "--no-index",
        "--find-links", str(wheels_dir(folder)),
        "--target", str(target),
        "--upgrade",
    ] + [str(wheel) for wheel in wheels], python)
    return True


def install_from(folder: Path, source: Path,
                 python: str | None = None) -> bool:
    """选装组件：从随包目录 source 离线安装到插件 deps。

    使用 --no-deps 按 wheel 原样安装（torch/torchvision/torchaudio 的
    依赖声明互相牵制，交给主环境的已装包满足）；source 无 wheel 时返回 False。
    """
    source = Path(source)
    wheels = sorted(source.glob("*.whl")) if source.is_dir() else []
    if not wheels:
        return False
    target = deps_dir(folder)
    target.mkdir(parents=True, exist_ok=True)
    _run_pip([
        "--no-index",
        "--no-deps",
        "--find-links", str(source),
        "--target", str(target),
        "--upgrade",
    ] + [str(wheel) for wheel in wheels], python,
        timeout=OPTIONAL_INSTALL_TIMEOUT_S)
    return True


def install_online(folder: Path, package: str,
                   index_url: str | None = None,
                   python: str | None = None) -> Path:
    """C：联网安装到 deps；默认走镜像源（7.7.4 可配置）。"""
    target = deps_dir(folder)
    target.mkdir(parents=True, exist_ok=True)
    configured = settings_store.get("mirror_url", "") or DEFAULT_INDEX_URL
    _run_pip([
        "--index-url", index_url or configured,
        "--target", str(target),
        "--upgrade",
        package,
    ], python)
    return target
