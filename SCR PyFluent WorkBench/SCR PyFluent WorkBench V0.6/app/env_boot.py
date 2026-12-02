# -*- coding: utf-8 -*-
"""打包态环境引导（设计文档 4.1.3 / 4.1.4 / 4.1.5 / 8.2.4）。

S0 目录可写 → S1 清单 → S2 venv 校验 → S3 冒烟 → S4 重建 →
S5 离线 wheel → S5a user_wheel 补装 → S6 复校 + 写清单。
只在 boot.py（内置解释器）与设置页「重建 runtime」中使用，不依赖 PySide6。
"""
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from datetime import datetime
from pathlib import Path

REQUIRED_PY = (3, 11)
PYFLUENT_VERSION = "0.43.0"
KEY_DEPS = ["numpy", "pandas", "grpc", "google.protobuf", "ansys.units"]
MANIFEST_NAME = "env-manifest.json"
REBUILD_FLAG = "rebuild.flag"
PYTHON_URL = (
    "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
)

# 便于校验脚本替换
RUNNER = subprocess.run
POPEN = subprocess.Popen
# GUI 进程内不得弹出控制台窗口（pip / python 子进程）
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class BootError(RuntimeError):
    """环境初始化失败，message 直接展示给用户。"""


# ---- 路径 ------------------------------------------------------------
def runtime_dir(root) -> Path:
    return Path(root) / "runtime"


def venv_dir(root) -> Path:
    return runtime_dir(root) / "venv"


def venv_python(root) -> Path:
    return venv_dir(root) / "Scripts" / "python.exe"


def bundle_python(root) -> Path:
    return Path(root) / "runtime_bundle" / "python-3.11" / "python.exe"


def wheels_dir(root) -> Path:
    return Path(root) / "runtime_bundle" / "wheels"


def manifest_path(root) -> Path:
    return runtime_dir(root) / MANIFEST_NAME


def rebuild_flag(root) -> Path:
    return runtime_dir(root) / REBUILD_FLAG


# ---- 基础 ------------------------------------------------------------
def probe_writable(path) -> tuple:
    """4.1.4 S0：写临时文件探测可写性，不用 Program Files 黑名单。"""
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".pfwb_", dir=str(path))
        os.close(fd)
        os.unlink(name)
        return True, str(path)
    except OSError as exc:
        return False, f"{type(exc).__name__}: {exc}"


def read_manifest(root) -> dict:
    try:
        data = json.loads(manifest_path(root).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _run(cmd, timeout: int = 600, cwd=None):
    return RUNNER(
        [str(part) for part in cmd],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, cwd=str(cwd) if cwd else None,
        creationflags=_NO_WINDOW,
    )


def _tail(proc, lines: int = 6) -> str:
    text = (proc.stderr or "") + "\n" + (proc.stdout or "")
    return "\n".join([line for line in text.splitlines() if line][-lines:])


def check_python(exe) -> tuple:
    """校验解释器版本与位数：仅接受 3.11.x 64 位。"""
    if not Path(exe).is_file():
        return False, "解释器不存在"
    code = (
        "import platform,sys;"
        "print('%d.%d.%d|%s' % (sys.version_info[0], sys.version_info[1],"
        " sys.version_info[2], platform.architecture()[0]))"
    )
    try:
        proc = _run([exe, "-c", code], timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return False, _tail(proc)
    detail = (proc.stdout or "").strip().splitlines()[-1]
    version, _, arch = detail.partition("|")
    parts = version.split(".")
    ok = (
        len(parts) >= 2
        and (int(parts[0]), int(parts[1])) == REQUIRED_PY
        and arch == "64bit"
    )
    return ok, f"{version} {arch}"


def smoke_test(root) -> tuple:
    """4.1.4 S3：import PyFluent 与关键依赖。"""
    python = venv_python(root)
    imports = "\n".join(f"import {name}" for name in KEY_DEPS)
    code = (
        "import json\n"
        "import ansys.fluent.core as core\n"
        f"{imports}\n"
        "import numpy, pandas, grpc\n"
        "import ansys.units as units\n"
        "import google.protobuf as pb\n"
        "print(json.dumps({'pyfluent': getattr(core, '__version__', '?'),"
        " 'dependencies': {'numpy': numpy.__version__,"
        " 'pandas': pandas.__version__, 'grpcio': grpc.__version__,"
        " 'protobuf': pb.__version__,"
        " 'ansys-units': getattr(units, '__version__', '?')}},"
        " ensure_ascii=False))\n"
    )
    try:
        proc = _run([python, "-c", code], timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return False, _tail(proc)
    try:
        data = json.loads((proc.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return False, (proc.stdout or "").strip()[-200:]
    if data.get("pyfluent") != PYFLUENT_VERSION:
        return False, f"PyFluent {data.get('pyfluent')} != {PYFLUENT_VERSION}"
    return True, data


def find_system_python() -> Path | None:
    """4.1.6：排除 Store 版与 Conda base，只接受 3.11 64 位。"""
    for name in ("python", "python3"):
        candidate = shutil.which(name)
        if not candidate:
            continue
        if "\\windowsapps\\" in candidate.lower():
            continue
        ok, _ = check_python(candidate)
        if not ok:
            continue
        try:
            proc = _run([
                candidate, "-c",
                "import sys;print(sys.prefix == sys.base_prefix)",
            ], timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if (proc.stdout or "").strip().lower() != "true":
            continue
        return Path(candidate)
    return None


def download_python(root, progress=None) -> Path:
    """4.1.7：内置解释器缺失时的联网兜底（可用环境变量覆盖镜像地址）。"""
    target = Path(root) / "runtime_bundle" / "python-3.11"
    url = os.environ.get("PYFLUENT_STUDIO_PYTHON_URL", PYTHON_URL)
    installer = Path(tempfile.gettempdir()) / Path(url).name
    try:
        if progress:
            progress("S4", "下载内置 Python")
        urllib.request.urlretrieve(url, installer)
        target.parent.mkdir(parents=True, exist_ok=True)
        if progress:
            progress("S4", "安装内置 Python")
        proc = _run([
            installer, "/quiet", "InstallAllUsers=0",
            f"TargetDir={target}", "Include_pip=1", "Include_launcher=0",
            "Shortcuts=0", "AssociateFiles=0", "PrependPath=0",
        ], timeout=900)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise BootError(f"内置 Python 下载 / 安装失败：{exc}") from exc
    if proc.returncode != 0 or not bundle_python(root).is_file():
        raise BootError(f"内置 Python 安装失败：{_tail(proc)}")
    return bundle_python(root)


def resolve_base_python(root, override=None, progress=None) -> tuple:
    """返回 (来源, 解释器路径)：bundled → system → 镜像下载。"""
    if override:
        ok, detail = check_python(override)
        if not ok:
            raise BootError(f"手动指定的解释器不可用：{detail}")
        return "manual", Path(override)
    bundled = bundle_python(root)
    if bundled.is_file():
        ok, _ = check_python(bundled)
        if ok:
            return "bundled", bundled
    system = find_system_python()
    if system is not None:
        return "system", system
    return "download", download_python(root, progress)


def create_venv(root, base_python) -> Path:
    """4.1.4 S4：删除旧 venv 并用基础解释器重建。"""
    target = venv_dir(root)
    if target.exists():
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise BootError(
                f"无法删除旧 runtime\\venv（可能仍被占用）：{exc}"
            ) from exc
    try:
        proc = _run([base_python, "-m", "venv", target], timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BootError(f"创建 venv 失败：{exc}") from exc
    if proc.returncode != 0:
        raise BootError(f"创建 venv 失败：{_tail(proc)}")
    return venv_python(root)


def _stream_pip(cmd, total: int, on_progress) -> tuple:
    """流式执行 pip，按 "Processing" 行推进进度，返回 (退出码, 末尾输出)。"""
    proc = POPEN(
        [str(part) for part in cmd],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        creationflags=_NO_WINDOW,
    )
    tail = []
    done = 0
    for line in proc.stdout:
        text = line.rstrip()
        if text:
            tail.append(text)
            tail = tail[-12:]
        if "Processing " in text:
            done += 1
            on_progress(min(done / max(total, 1), 0.99))
    code = proc.wait()
    if code == 0:
        on_progress(1.0)
    return code, "\n".join(tail[-6:])


def install_wheels(root, on_progress=None) -> tuple:
    """4.1.4 S5：pip install --no-index --find-links 全部内置 wheel。

    on_progress 为空时一次性执行（校验脚本用）；否则流式执行并回报 0~1 进度。
    """
    folder = wheels_dir(root)
    if not folder.is_dir():
        raise BootError(f"缺少 wheel 目录：{folder}")
    requirements = folder / "requirements.txt"
    if requirements.is_file():
        total = sum(
            1 for line in requirements.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
        # requirements.txt 由构建脚本生成，已固定全部依赖；
        # 加 --no-deps 以复刻构建机环境（避免 torchaudio 等历史版本冲突）。
        cmd = [
            venv_python(root), "-m", "pip", "install",
            "--disable-pip-version-check", "--no-index", "--no-deps",
            "--no-compile",
            "--find-links", folder, "-r", requirements,
        ]
    else:
        wheels = sorted(folder.glob("*.whl"))
        if not wheels:
            raise BootError(f"{folder} 中没有 wheel 文件")
        total = len(wheels)
        cmd = [
            venv_python(root), "-m", "pip", "install",
            "--disable-pip-version-check", "--no-index", "--no-compile",
            "--find-links", folder,
        ] + wheels
    if on_progress is None:
        try:
            proc = _run(cmd, timeout=3600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BootError(f"pip 安装失败：{exc}") from exc
        if proc.returncode != 0:
            raise BootError(
                "pip 安装内置依赖失败（常见原因：杀软拦截 / 磁盘空间 / 路径过长）\n"
                + _tail(proc, 10)
            )
        return True, _tail(proc, 3)
    try:
        code, tail = _stream_pip(cmd, total, on_progress)
    except OSError as exc:
        raise BootError(f"pip 安装失败：{exc}") from exc
    if code != 0:
        raise BootError(
            "pip 安装内置依赖失败（常见原因：杀软拦截 / 磁盘空间 / 路径过长）\n"
            + tail
        )
    return True, tail


def supplement_user_wheels(root) -> dict:
    """4.1.4 S5a：user_wheel 中缺失的包补装，单个失败不阻断启动。"""
    folder = Path(root) / "user_wheel"
    result = {"installed": [], "skipped": [], "failed": []}
    if not folder.is_dir():
        return result
    python = venv_python(root)
    for wheel in sorted(folder.glob("*.whl")):
        name = wheel.name.split("-")[0]
        try:
            shown = _run([python, "-m", "pip", "show", name], timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            result["failed"].append((name, str(exc)))
            continue
        if shown.returncode == 0:
            result["skipped"].append(name)
            continue
        try:
            proc = _run([
                python, "-m", "pip", "install", "--disable-pip-version-check",
                "--no-index", "--find-links", folder, wheel,
            ], timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            result["failed"].append((name, str(exc)))
            continue
        if proc.returncode == 0:
            result["installed"].append(name)
        else:
            result["failed"].append((name, _tail(proc, 4)))
    return result


def write_manifest(root, source: str, base_python, versions: dict):
    """4.1.5：记录来源、路径、版本与时间。"""
    previous = read_manifest(root)
    now = datetime.now().isoformat(timespec="seconds")
    data = {
        "base_python_source": source,
        "base_python_path": str(base_python),
        "venv_path": str(venv_dir(root)),
        "python_version": versions.get("python_version", ""),
        "ansys-fluent-core": versions.get("pyfluent", PYFLUENT_VERSION),
        "dependencies": versions.get("dependencies", {}),
        "created_at": previous.get("created_at", now),
        "verified_at": now,
    }
    path = manifest_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return data


def request_rebuild(root) -> Path:
    """7.7.4：设置页只登记请求，真正重建在下次 boot 时进行。"""
    path = rebuild_flag(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        datetime.now().isoformat(timespec="seconds"), encoding="utf-8"
    )
    return path


# ---- 主流程 ----------------------------------------------------------
def ensure_environment(root, progress=None, base_override=None,
                       wheel_progress=None) -> dict:
    """按 4.1.4 执行 S0~S6；返回 venv 路径与是否重建。"""
    root = Path(root)

    def report(step: str, text: str):
        if progress:
            progress(step, text)

    report("S0", "检查运行时目录")
    ok, detail = probe_writable(runtime_dir(root))
    if not ok:
        raise BootError(f"安装目录不可写，请更换安装位置：{detail}")
    report("S0", "运行时目录可写")

    manifest = read_manifest(root)
    forced = rebuild_flag(root).is_file()
    need_rebuild = forced or not manifest
    if not need_rebuild:
        report("S1", "已初始化")
        ok, detail = check_python(venv_python(root))
        if ok:
            report("S2", f"Python {detail}")
            ok, detail = smoke_test(root)
            if ok:
                report("S3", "依赖校验通过")
                return {
                    "venv_python": venv_python(root),
                    "rebuilt": False,
                    "manifest": manifest,
                    "user_wheel": {},
                }
            report("S3", "依赖校验失败，准备重建")
        else:
            report("S2", "venv 校验失败，准备重建")
    else:
        report("S1", "收到重建请求" if forced else "首次初始化")

    report("S4", "重建 venv")
    source, base_python = resolve_base_python(
        root, base_override, progress
    )
    create_venv(root, base_python)

    report("S5", "安装内置 wheel")
    install_wheels(root, on_progress=wheel_progress)
    report("S5", "内置 wheel 安装完成")

    report("S5a", "补充 user_wheel")
    user_wheel = supplement_user_wheels(root)
    report(
        "S5a",
        f"补装 {len(user_wheel['installed'])} / 跳过 "
        f"{len(user_wheel['skipped'])} / 失败 {len(user_wheel['failed'])}",
    )

    report("S6", "复校环境")
    ok, detail = check_python(venv_python(root))
    if not ok:
        raise BootError(f"venv 复校失败：{detail}")
    ok, versions = smoke_test(root)
    if not ok:
        raise BootError(f"依赖复校失败：{versions}")
    versions["python_version"] = detail.split()[0]
    data = write_manifest(root, source, base_python, versions)
    flag = rebuild_flag(root)
    if flag.exists():
        try:
            flag.unlink()
        except OSError:
            pass
    report("S6", "环境就绪")
    return {
        "venv_python": venv_python(root),
        "rebuilt": True,
        "manifest": data,
        "user_wheel": user_wheel,
    }
