# -*- coding: utf-8 -*-
"""运行中 Fluent 实例发现（设计文档 4.4.3 / 4.4.5）。

发现方式：扫描 %TEMP%\\serverinfo-*.txt，解析其中的 ip:port 与 password；
再用 netstat 反查监听该端口的 PID，最后取进程启动时间与可执行路径（用于版本识别）。

serverinfo 文件格式（PyFluent `_parse_server_info_file`）：
    第 1 行：ip:port（或 unix:...）
    第 2 行：password
"""
import re
import socket
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app import fluent_detect

# GUI 进程内调用 netstat / powershell 时不得弹出控制台窗口
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _local_addresses() -> set:
    """本机地址集合。

    Fluent 写 serverinfo 时用的是**本机局域网 IP**（如 192.168.x.x），
    不是 127.0.0.1。只认回环地址会导致本机实例被判为「远程」，
    从而拿不到 PID / 版本。
    """
    addrs = {"127.0.0.1", "localhost", "::1"}
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            addrs.add(info[4][0])
    except OSError:
        pass
    return addrs


LOCAL_HOSTS = _local_addresses()


@dataclass
class FluentInstance:
    path: Path
    ip: str
    port: int
    password: str
    pid: int | None = None
    start_time: str | None = None
    exe_path: str | None = None
    version_name: str | None = None

    @property
    def is_local(self) -> bool:
        return self.ip in LOCAL_HOSTS

    @property
    def display_version(self) -> str:
        return self.version_name or "未知"

    @property
    def display_pid(self) -> str:
        return str(self.pid) if self.pid else "未知"

    @property
    def display_start(self) -> str:
        return self.start_time or "未知"


def parse_server_info(path: Path):
    """解析 serverinfo 文件，返回 (ip, port, password)；格式不符返回 None。"""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return None
    if len(lines) < 2:
        return None
    address = lines[0].strip()
    password = lines[1].strip()
    if address.startswith("unix:"):
        return None            # Windows 平台不处理 unix socket
    if ":" not in address:
        return None
    ip, _, port_text = address.rpartition(":")
    try:
        port = int(port_text)
    except ValueError:
        return None
    return ip or "127.0.0.1", port, password


def _port_pid_map() -> dict[int, int]:
    """用 netstat 取本机 LISTENING 端口 → PID。"""
    mapping: dict[int, int] = {}
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="ignore",
            creationflags=_NO_WINDOW,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return mapping
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[3].upper() != "LISTENING":
            continue
        local, pid_text = parts[1], parts[4]
        if ":" not in local:
            continue
        _, _, port_text = local.rpartition(":")
        try:
            mapping[int(port_text)] = int(pid_text)
        except ValueError:
            continue
    return mapping


def _process_info(pids: list[int]) -> dict[int, tuple[str | None, str | None]]:
    """取进程启动时间与可执行路径：{pid: (start_time, exe_path)}。"""
    if not pids:
        return {}
    id_list = ",".join(str(p) for p in pids)
    script = (
        f"Get-Process -Id {id_list} -ErrorAction SilentlyContinue | "
        'ForEach-Object { "{0}|{1:yyyy-MM-dd HH:mm:ss}|{2}" -f $_.Id, $_.StartTime, $_.Path }'
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="ignore",
            creationflags=_NO_WINDOW,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    result = {}
    for line in out.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        result[pid] = (parts[1] or None, parts[2] or None)
    return result


def _version_from_exe(exe_path: str | None):
    if not exe_path:
        return None
    m = re.search(r"[\\/]v(2\d\d)[\\/]", exe_path, re.IGNORECASE)
    return fluent_detect.version_name(int(m.group(1))) if m else None


def scan_fluent_processes() -> list[dict]:
    """扫描本机 fluent.exe 进程。

    用途：Fluent 从开始菜单正常启动时**不会**开启 gRPC 服务、也不写 serverinfo，
    因此无法接管。检测到这类进程时界面需要说明原因，而不是静默按「新建」处理。
    """
    script = (
        "Get-Process fluent -ErrorAction SilentlyContinue | "
        'ForEach-Object { "{0}|{1:yyyy-MM-dd HH:mm:ss}|{2}" -f '
        "$_.Id, $_.StartTime, $_.Path }"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="ignore",
            creationflags=_NO_WINDOW,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []

    result = []
    seen = set()
    for line in out.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        version = _version_from_exe(parts[2])
        key = (version, parts[1][:16])      # 同一会话会有多个 fluent.exe，按分钟去重
        if key in seen:
            continue
        seen.add(key)
        result.append({
            "pid": pid,
            "start_time": parts[1],
            "exe_path": parts[2],
            "version_name": version,
        })
    return result


def scan_instances(directories: list[Path] | None = None) -> list[FluentInstance]:
    """扫描 serverinfo 文件并补全 PID / 启动时间 / 版本。

    directories 仅供自检注入；默认使用系统 %TEMP%。
    仅返回「存活」实例：本机地址要求端口处于 LISTENING。
    """
    dirs = directories or [Path(tempfile.gettempdir())]
    candidates = []
    for d in dirs:
        try:
            candidates.extend(sorted(d.glob("serverinfo-*.txt")))
        except OSError:
            continue

    parsed = []
    for path in candidates:
        info = parse_server_info(path)
        if info is None:
            continue
        ip, port, password = info
        parsed.append(FluentInstance(path=path, ip=ip, port=port, password=password))
    if not parsed:
        return []

    port_map = _port_pid_map()
    for inst in parsed:
        if inst.is_local:
            inst.pid = port_map.get(inst.port)

    alive = [i for i in parsed if (not i.is_local) or i.pid is not None]
    info_map = _process_info([i.pid for i in alive if i.pid])
    for inst in alive:
        if inst.pid and inst.pid in info_map:
            inst.start_time, inst.exe_path = info_map[inst.pid]
            inst.version_name = _version_from_exe(inst.exe_path)
    return alive
