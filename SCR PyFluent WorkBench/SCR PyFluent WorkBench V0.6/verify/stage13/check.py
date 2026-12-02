# -*- coding: utf-8 -*-
"""阶段五验证（设计文档 4.1.3 / 4.1.4 / 4.1.5 / 8.2 / 8.3~8.7）。

覆盖：S0~S6 环境引导、env-manifest、user_wheel 补装、
瘦启动器路径解析、安装 / 卸载脚本约束、中文路径、启动动画截图。
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import env_boot  # noqa: E402
import launcher  # noqa: E402

STAGE = ROOT / "verify" / "stage13"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


class Result:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class FakeRunner:
    """模拟内置解释器 / venv / pip 的调用，不真正创建环境。"""

    def __init__(self, arch="64bit", version="3.11.9", fail_install=False):
        self.arch = arch
        self.version = version
        self.fail_install = fail_install
        self.calls = []
        self.installed = set()

    def __call__(self, cmd, capture_output=False, text=False, encoding=None,
                 errors=None, timeout=None, cwd=None, creationflags=None):
        cmd = [str(part) for part in cmd]
        self.calls.append(cmd)
        if "-c" in cmd:
            code = cmd[cmd.index("-c") + 1]
            if "platform.architecture" in code:
                return Result(0, f"{self.version}|{self.arch}\n")
            if "ansys.fluent.core" in code:
                return Result(0, json.dumps({
                    "pyfluent": "0.43.0",
                    "dependencies": {
                        "numpy": "2.1.0", "pandas": "2.2.0",
                        "grpcio": "1.60.0", "protobuf": "5.0.0",
                        "ansys-units": "0.15.0",
                    },
                }) + "\n")
            if "sys.prefix == sys.base_prefix" in code:
                return Result(0, "True\n")
            return Result(0, "\n")
        if "-m" in cmd and "venv" in cmd:
            target = Path(cmd[cmd.index("venv") + 1])
            (target / "Scripts").mkdir(parents=True, exist_ok=True)
            (target / "Scripts" / "python.exe").write_bytes(b"fake")
            return Result(0, "")
        if "-m" in cmd and "pip" in cmd:
            if "show" in cmd:
                name = cmd[-1]
                return Result(0 if name in self.installed else 1, "")
            if "install" in cmd:
                if self.fail_install:
                    return Result(1, "", "ERROR: no matching distribution")
                for part in cmd:
                    if part.endswith(".whl"):
                        self.installed.add(Path(part).name.split("-")[0])
                return Result(0, "", "Successfully installed")
        return Result(0, "")


def make_root(tmp: Path, name: str = "安装 目录") -> Path:
    root = tmp / name
    (root / "runtime_bundle" / "python-3.11").mkdir(parents=True)
    (root / "runtime_bundle" / "python-3.11" / "python.exe").write_bytes(b"fake")
    wheels = root / "runtime_bundle" / "wheels"
    wheels.mkdir(parents=True)
    (wheels / "ansys_fluent_core-0.43.0-py3-none-any.whl").write_bytes(b"")
    (wheels / "PySide6-6.12.0-cp39-abi3-win_amd64.whl").write_bytes(b"")
    user = root / "user_wheel"
    user.mkdir(parents=True)
    (user / "my_pkg-1.0-py3-none-any.whl").write_bytes(b"")
    return root


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pfwb_pack_"))
    original_runner = env_boot.RUNNER

    # ---- S0：可写性探测 ----
    ok, detail = env_boot.probe_writable(tmp / "可写 目录")
    check("S0 中文 + 空格目录可写（8.7-2）", ok, detail)
    blocker = tmp / "blocked"
    blocker.write_text("x", encoding="utf-8")
    ok, _ = env_boot.probe_writable(blocker)
    check("S0 不可写路径被拒绝（8.4）", not ok)

    bad_root = tmp / "bad_root"
    bad_root.mkdir()
    (bad_root / "runtime").write_text("x", encoding="utf-8")
    try:
        env_boot.ensure_environment(bad_root)
        raised = False
        message = ""
    except env_boot.BootError as exc:
        raised = True
        message = str(exc)
    check("S0 不可写时阻止启动（8.4）", raised and "不可写" in message, message)

    # ---- 解释器校验 ----
    root = make_root(tmp)
    fake_ok = FakeRunner()
    env_boot.RUNNER = fake_ok
    exe = root / "runtime_bundle" / "python-3.11" / "python.exe"
    ok, detail = env_boot.check_python(exe)
    check("S2 接受 3.11 64 位（4.1.2）", ok and "64bit" in detail, detail)
    env_boot.RUNNER = FakeRunner(version="3.10.9")
    check("S2 拒绝非 3.11（4.1.2）", not env_boot.check_python(exe)[0])
    env_boot.RUNNER = FakeRunner(arch="32bit")
    check("S2 拒绝 32 位（4.1.2）", not env_boot.check_python(exe)[0])

    # ---- 首次初始化 S1~S6 ----
    fake = FakeRunner()
    env_boot.RUNNER = fake
    progress = []
    result = env_boot.ensure_environment(
        root, progress=lambda step, text: progress.append((step, text))
    )
    manifest = json.loads(
        (root / "runtime" / "env-manifest.json").read_text(encoding="utf-8")
    )
    check("S1 无清单时执行首次初始化（4.1.4）",
          result["rebuilt"] and ("S4", "重建 venv") in progress)
    check("S4 使用内置解释器建 venv（4.1.7）",
          manifest["base_python_source"] == "bundled"
          and "python-3.11" in manifest["base_python_path"],
          manifest["base_python_source"])
    check("S5 离线安装全部内置 wheel（4.1.4）",
          any("--no-index" in call and "--find-links" in call
              and any(str(w).endswith(".whl") for w in call)
              for call in fake.calls))
    check("S5a user_wheel 缺失包补装（4.1.4）",
          result["user_wheel"]["installed"] == ["my_pkg"]
          and result["user_wheel"]["skipped"] == [],
          str(result["user_wheel"]))
    check("S6 写入 env-manifest（4.1.5）",
          all(key in manifest for key in (
              "base_python_source", "base_python_path", "venv_path",
              "python_version", "ansys-fluent-core", "dependencies",
              "created_at", "verified_at",
          )) and manifest["python_version"] == "3.11.9",
          str(sorted(manifest)))
    check("manifest 记录 PyFluent 版本（4.1.5 / 7.7.7）",
          manifest["ansys-fluent-core"] == "0.43.0")
    check("中文路径写入 manifest 可原样回读（8.7-8）",
          "安装 目录" in manifest["venv_path"], manifest["venv_path"])

    # ---- 二次启动走快速校验 ----
    fake.calls.clear()
    result = env_boot.ensure_environment(root)
    check("S1~S3 快速校验不重建（4.1.5）",
          not result["rebuilt"]
          and not any("venv" in call for call in fake.calls),
          str(result["rebuilt"]))

    # ---- 重建请求（7.7.4）----
    flag = env_boot.request_rebuild(root)
    check("设置页登记重建请求（7.7.4）", flag.is_file())
    result = env_boot.ensure_environment(root)
    check("重建请求在下次启动执行（7.7.4）",
          result["rebuilt"] and not flag.exists())

    # ---- venv 损坏触发重建 ----
    (root / "runtime" / "venv" / "Scripts" / "python.exe").unlink()
    result = env_boot.ensure_environment(root)
    check("venv 校验失败自动重建（4.1.4 S2→S4）", result["rebuilt"])

    # ---- pip 失败提示 ----
    failing = FakeRunner(fail_install=True)
    env_boot.RUNNER = failing
    broken = make_root(tmp, "失败 目录")
    try:
        env_boot.ensure_environment(broken)
        failed = False
        message = ""
    except env_boot.BootError as exc:
        failed = True
        message = str(exc)
    check("S5 失败展示 pip 原因（4.1.4）",
          failed and "杀软拦截" in message, message[:80])

    # ---- 系统 Python 兜底规则（4.1.6）----
    env_boot.RUNNER = FakeRunner()
    original_which = env_boot.shutil.which
    system_python = tmp / "Python311" / "python.exe"
    system_python.parent.mkdir(parents=True, exist_ok=True)
    system_python.write_bytes(b"fake")
    env_boot.shutil.which = lambda name: (
        "C:\\Users\\x\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe"
    )
    check("排除 Store 版 Python（4.1.6）",
          env_boot.find_system_python() is None)
    env_boot.shutil.which = lambda name: (
        str(system_python) if name == "python" else None
    )
    check("系统 Python 作为兜底（4.1.7）",
          env_boot.find_system_python() == system_python)
    env_boot.shutil.which = original_which

    # ---- settings.json 中文路径（8.7-8）----
    from app import settings_store
    original_dir = settings_store.SETTINGS_DIR
    original_file = settings_store.SETTINGS_FILE
    settings_store.SETTINGS_DIR = tmp / "张三 的配置"
    settings_store.SETTINGS_FILE = settings_store.SETTINGS_DIR / "settings.json"
    chinese_workdir = "D:\\工程 文件\\中文 目录"
    settings_store.save({"default_workdir": chinese_workdir})
    reloaded = settings_store.load()
    settings_store.SETTINGS_DIR = original_dir
    settings_store.SETTINGS_FILE = original_file
    check("settings.json 中文路径原样回读（8.7-8）",
          reloaded["default_workdir"] == chinese_workdir,
          reloaded["default_workdir"])

    # ---- 瘦启动器（8.2.1 / 8.2.2）----
    check("引导器在开发态定位仓库根目录", launcher.app_dir() == ROOT,
          str(launcher.app_dir()))
    python, boot = launcher.boot_targets(ROOT)
    check("引导器只调用内置 pythonw + boot.py（8.2.1）",
          python.name == "pythonw.exe" and python.parent.name == "python-3.11"
          and boot.name == "boot.py")
    errors = []
    original_error = launcher._error
    launcher._error = errors.append
    original_dir = launcher.app_dir
    empty_app = tmp / "empty_app"
    empty_app.mkdir()
    launcher.app_dir = lambda: empty_app
    check("缺少内置运行时时提示重装（8.2.3）",
          launcher.main() == 2 and bool(errors), str(errors))
    launcher.app_dir = original_dir
    fake_app = tmp / "fake_app"
    (fake_app / "runtime_bundle" / "python-3.11").mkdir(parents=True)
    fake_python = fake_app / "runtime_bundle" / "python-3.11" / "pythonw.exe"
    fake_python.write_bytes(b"fake")
    (fake_app / "boot.py").write_text("", encoding="utf-8")
    original_dir = launcher.app_dir
    original_popen = launcher.subprocess.Popen
    launcher.app_dir = lambda: fake_app
    captured = {}

    def fake_popen(args, **kwargs):
        captured["args"] = args
        captured["cwd"] = kwargs.get("cwd")

    launcher.subprocess.Popen = fake_popen
    code = launcher.main()
    launcher.subprocess.Popen = original_popen
    launcher.app_dir = original_dir
    launcher._error = original_error
    check("引导器拉起 boot.py（8.2.4）",
          code == 0 and captured.get("args") == [str(fake_python),
                                                 str(fake_app / "boot.py")]
          and captured.get("cwd") == str(fake_app),
          str(captured))
    boot_text = (ROOT / "boot.py").read_text(encoding="utf-8")
    check("boot 拉起 venv pythonw 并跳过重复启动动画（8.2.4）",
          "pythonw.exe" in boot_text and "--skip-splash" in boot_text)
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    check("主程序支持 --skip-splash（8.2.4）",
          "--skip-splash" in main_text and "skip_splash" in main_text)

    # ---- 安装 / 卸载脚本（8.3~8.6）----
    iss = (ROOT / "installer" / "SCR-PyFluent-WorkBench.iss").read_text(
        encoding="utf-8"
    )
    check("默认安装到用户目录（8.4）",
          "DefaultDirName={localappdata}\\Programs\\SCR PyFluent WorkBench" in iss)
    check("免管理员安装（8.4）",
          "PrivilegesRequired=lowest" in iss and "DisableDirPage=no" in iss)
    check("安装目录可写性探测（8.4）",
          "ProbeWritable" in iss and "该位置需要管理员权限" in iss)
    check("卸载默认保留配置与插件（8.5）",
          "uninsneveruninstall" in iss and "MB_DEFBUTTON2" in iss
          and "UninstallSilent" in iss)
    check("卸载删除 runtime 与程序文件（8.5）",
          "[UninstallDelete]" in iss and '{app}\\runtime"' in iss
          and '{app}\\runtime_bundle"' in iss)
    check("安装包包含瘦启动器与 boot.py（8.2.3）",
          "SCR PyFluent WorkBench\\*" in iss and "boot.py" in iss
          and "runtime_base.zip" in iss and "runtime_cuda.zip" in iss)
    check("不签名（8.6）", "SignTool" not in iss)

    launcher_ps1 = (ROOT / "build" / "build_launcher.ps1").read_text(
        encoding="utf-8"
    )
    check("PyInstaller onedir + 禁用 UPX（8.2.2 / 8.6）",
          "--onedir" in launcher_ps1 and "--noupx" in launcher_ps1
          and "--windowed" in launcher_ps1)
    icon_path = ROOT / "assets" / "app.ico"
    icon_sizes = []
    if icon_path.is_file():
        icon_data = icon_path.read_bytes()
        _, icon_type, icon_count = struct.unpack_from("<HHH", icon_data, 0)
        if icon_type == 1:
            for index in range(icon_count):
                width, height = struct.unpack_from(
                    "<BB", icon_data, 6 + 16 * index
                )
                icon_sizes.append((width or 256, height or 256))
    check("应用图标含 16~256 多尺寸（8.2.2）",
          icon_sizes == [(16, 16), (24, 24), (32, 32), (48, 48),
                         (64, 64), (128, 128), (256, 256)],
          str(icon_sizes))
    check("构建链路接入应用图标（8.2.2 / 8.3）",
          "--icon" in launcher_ps1 and "SetupIconFile" in iss)
    installer_ps1 = (ROOT / "installer" / "build_installer.ps1").read_text(
        encoding="utf-8"
    )
    check("安装包输出 SHA256（8.6）",
          "Get-FileHash" in installer_ps1 and "SHA256" in installer_ps1
          and "SHA256.txt" in installer_ps1)

    bundle_ps1 = (ROOT / "build" / "assemble_runtime_bundle.ps1").read_text(
        encoding="utf-8"
    )
    check("runtime_bundle 含解释器与 wheel（8.2.3）",
          "python-3.11" in bundle_ps1 and "pip download" in bundle_ps1
          and "PySide6-Essentials" in bundle_ps1)

    # ---- boot.py 启动动画截图（5.7.1）----
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "windows"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "boot.py"), "--selftest"],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=90,
    )
    boot_a = SHOTS / "boot_a.png"
    boot_b = SHOTS / "boot_b.png"
    check("boot.py 渲染启动动画（5.7.1）",
          proc.returncode == 0 and boot_a.is_file() and boot_b.is_file(),
          proc.stderr[-200:])
    check("启动动画可截图（5.7.1）",
          boot_a.stat().st_size > 1000 and boot_b.stat().st_size > 1000,
          f"{boot_a.stat().st_size if boot_a.exists() else 0}")

    # ---- S5 安装进度（5.7.1）----
    from PySide6.QtWidgets import QApplication  # noqa: E402

    from app.ui import theme as ui_theme  # noqa: E402
    from app.ui.splash import SplashScreen  # noqa: E402

    class FakeProc:
        returncode = 0

        def __init__(self):
            self.stdout = iter([
                "Processing ansys_fluent_core-0.43.0-py3-none-any.whl\n",
                "Processing PySide6-6.12.0-cp39-abi3-win_amd64.whl\n",
                "Successfully installed\n",
            ])

        def wait(self):
            return self.returncode

    original_popen = env_boot.POPEN
    env_boot.POPEN = lambda *args, **kwargs: FakeProc()
    ratios = []
    ok, _ = env_boot.install_wheels(
        make_root(tmp, "进度 目录"), on_progress=ratios.append
    )
    env_boot.POPEN = original_popen
    check("S5 按 wheel 回报安装进度（5.7.1）",
          ok and ratios[:2] == [0.5, 0.99] and ratios[-1] == 1.0,
          str(ratios))

    qapp = QApplication.instance() or QApplication([])  # noqa: F841
    splash = SplashScreen()
    splash.push_step("S5 安装内置 wheel")
    splash.push_progress(0.42)
    img = splash.grab().toImage()
    cx, cy = img.width() // 2, img.height() // 2
    bar_y = cy + 98
    filled = img.pixelColor(cx - 50, bar_y).name().upper()
    track = img.pixelColor(cx + 50, bar_y).name().upper()
    check("S5 安装时显示进度条与百分比（5.7.1）",
          filled == ui_theme.BRAND_HEX.upper()
          and track == ui_theme.HOVER.upper(),
          f"{filled}/{track}")
    splash.push_progress(None)
    hidden = splash.grab().toImage().pixelColor(cx - 50, bar_y).alpha()
    check("进度条在 S5 结束后隐藏（5.7.1）", hidden == 0, str(hidden))
    splash.close()
    splash_src = (ROOT / "app" / "ui" / "splash.py").read_text(encoding="utf-8")
    check("启动动画已移除虚线轨道（5.7.1）",
          "CustomDashLine" not in splash_src)

    from PySide6.QtCore import Qt as QtFlags  # noqa: E402

    taskbar_splash = SplashScreen()
    check("启动动画在任务栏显示应用图标（5.11）",
          taskbar_splash.windowType() == QtFlags.Window
          and taskbar_splash.windowTitle() == "SCR PyFluent WorkBench",
          f"{taskbar_splash.windowType()}/{taskbar_splash.windowTitle()}")
    taskbar_splash.close()
    boot_src = (ROOT / "boot.py").read_text(encoding="utf-8")
    check("boot.py 设置应用图标（5.11）",
          "setWindowIcon" in boot_src and "assets" in boot_src)

    env_boot.RUNNER = original_runner

    # ---- 日志 ----
    lines = ["# 阶段五验证（打包与部署 8.2~8.7）", "",
             "| 检查项 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail_text in results:
        lines.append(
            f"| {name} | {'通过' if ok else '**失败**'} | "
            f"{str(detail_text).replace(chr(10), ' ')} |"
        )
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}",
              "",
              "环境说明：本机未安装 PyInstaller 与 Inno Setup，"
              "因此引导器 / 安装包仅完成脚本与逻辑验证，未产出 exe 与安装程序。",
              "体积预估（8.8）：内置 Python+PySide6 最小集 ≈40MB，"
              "PyFluent 依赖 wheel ≈60–80MB，PySide6 完整 wheel ≈50MB，"
              "安装包合计 ≈150–180MB。",
              "中文路径实测（8.7）：",
              "- #2 自定义路径含中文与空格、#3 venv 建在中文路径、#8 settings.json 存中文路径：本脚本已覆盖；",
              "- #1 用户名含中文：默认 %LOCALAPPDATA% 路径由安装器保证，需在中文用户名机器上复测；",
              "- #4 工作目录、#5 FLU 工程、#6 插件目录、#7 用户脚本：需接 Fluent 后按清单人工实测。",
              "", "截图：" + " / ".join(sorted(p.name for p in SHOTS.glob("*.png")))]
    (STAGE / "log.md").write_text("\n".join(lines), encoding="utf-8")

    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
