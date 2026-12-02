# 阶段五实构建验证（8.2 / 8.3 / 8.5 / 8.6 / 8.8）

日期：2026-11-14
结论：**21/21 PASS**。全量包（含构建机全部已安装包与 CUDA torch）可安装、可卸载，
首次启动可离线创建 runtime（含 torch）并拉起主程序。

## 1. 构建工具

| 工具 | 版本 | 说明 |
| --- | --- | --- |
| PyInstaller | 6.22.3 | 装入 `.venv`，仅用于构建瘦启动器 |
| Inno Setup | 6.7.3 | winget 安装，`ISCC.exe` 位于 `%LOCALAPPDATA%\Programs\Inno Setup 6` |

## 2. 产物

| 产物 | 路径 | 体积 |
| --- | --- | --- |
| 瘦启动器 | `build\dist\SCR PyFluent WorkBench\SCR PyFluent WorkBench.exe` | 1.9 MB |
| 启动器运行时 | `build\dist\SCR PyFluent WorkBench\_internal\` | — |
| 内置运行时 | `runtime_bundle\` | 3224.1 MB |
| 安装包 | `installer\output\SCR-PyFluent-WorkBench-Setup-0.1.exe` | 3076.2 MB |
| 校验文件 | `installer\output\SCR-PyFluent-WorkBench-Setup-0.1.exe.sha256` | SHA256 `1abceaeebc2468067639b9016bbab1be5ad9c470ad0d3774a92987a0d06f5bcb` |

> V0.1 最终重编译（2026-11-14）：软件名统一为 **SCR PyFluent WorkBench**，产物
> `SCR-PyFluent-WorkBench-Setup-0.1.exe`（编译 619.3 s，3076.2 MB）。
> 本轮启动体验修复：S5 安装内置包显示进度条与百分比；移除启动动画虚线轨道；
> `netstat` / `powershell` / `pip` 子进程统一 `CREATE_NO_WINDOW`（不再闪黑/蓝控制台）；
> 启动动画改为普通窗口，任务栏从双击起显示应用图标；主窗口 show 后立即
> `processEvents`，避免连接检测期间任务栏图标延迟出现。
> 复验：stage14 21/21、stage13 47/47、stage12 46/46。

> V0.1 修订重编译（2026-11-16）：随包源码包含本轮 5 项修复（导航首次点击、
> 框2 全参数模板、`velocity_magnitude` 写入兜底、安装包覆盖升级、质量流量按面自动监测）。
> 安装包 `SCR-PyFluent-WorkBench-Setup-0.1.exe` 3076.2 MB，
> SHA256 `57b5c87aa29d1289f2a37096f682b38e066e5554fb2232d21d49a8bc7d4b055f`。
> 复验：stage14 **22/22 PASS**（requirements 精简为 56 pins，torch 移入
> `runtime_bundle\optional\torch`，校验项由 21 增至 22）。

> V0.2 构建（2026-11-16）：面读取模板完整参数手册（133 场变量 / 1330 参数名）与
> 字段别名修正（`turb-kinetic-energy` 等）已随包。产物
> `SCR-PyFluent-WorkBench-Setup-0.2.exe` 3076.2 MB，
> SHA256 `f07dbfb12a320bf9cb35e26f76124698a0e35eaae7e3bc39c6256085062bd840`。
> 复验：stage14 **22/22 PASS**。

> V0.3 构建（2026-11-23）：自检完成后新增透明品牌浮层（白矮星科技，
> 旋转组合入场/收拢退场，约 3.4 秒），设置页备注移除阶段编号，版本号 0.3。
> 产物 `SCR-PyFluent-WorkBench-Setup-0.3.exe` 3076.2 MB，
> SHA256 `d91b667f22e36421071c390ccf08389a15a5ad0ed253fdfed8a611ccc6323315`。
> 复验：stage14 **22/22 PASS**、stage13 47/47、stage12 46/46。

> V0.4 构建（2026-12-01）：脚本优先级（priority）与运行时参数
> （flow_time / time_step / iteration）；安装包拆分为 8.8 MB 程序本体 +
> `runtime_base.zip` 740.8 MB + `runtime_cuda.zip` 2483.9 MB，
> 安装器解压到 runtime_bundle。setup SHA256
> `fc2162e71240b09517959e22c6609556ab7fa9d159ee08bbb7d41110a6ecb651`。
> 复验：stage14 **29/29 PASS**、stage10 worker 18/18。

> V0.5 构建（2026-12-01）：脚本单次调用超时改为设置项
> （设置 → 求解 → 脚本单次调用超时，1~600 秒，默认 10 秒），
> 修改后立即作用于运行中的脚本进程。setup 8.8 MB，SHA256
> `2349d1a039973a5da3144769c45f3994c853da19904308e43893d30eb6c45be4`。
> 复验：stage14 **29/29 PASS**、stage13 47/47、stage10 74/74 + 18/18。

> V0.5 热修（2026-12-01）：瞬态推进改为 `session.tui.solve.dual_time_iterate`
> 两参数命令，不再逐错下发 `total_time` / `total_time_step_count` /
> `incremental_time` 等终止边界参数（现场第 3 步报
> `Value is not in range (2 #f)`）；新增 `app/logs.py` 诊断日志
> `%LOCALAPPDATA%\SCR PyFluent WorkBench\logs\solver-trace.log`，
> 记录每轮推进与每个边界字段写入。真实 Fluent 2025 R1 实测 0.1 s 步长
> 连续 5 步成功。SHA256
> `784da5080d4a4422ad021d167dd5fd91265a0f00afbea1bff71e40ddd8db3630`。
> 复验：stage14 **29/29 PASS**、stage13 47/47、stage10 74/74。

> V0.6 构建（2026-12-01）：工程路径记忆改为 FLU 文件夹、瞬态进度只按物理
> 时间步显示、求解期间 Fluent 查询移到后台线程、无边框窗口按可用区域最大化、
> 瞬态新增每步最大迭代输入。SHA256
> `3d453ce4975e3a9e448e14f5e81f22918426cbad83825974cb7c67a0c0525821`。
> 复验：stage14 **29/29 PASS**、stage13 47/47、stage17 20/20、
> stage9 41/41、stage10 74/74 + 18/18、stage11 44/44、stage12 46/46。

> V0.6 重打包（2026-12-02）：修复「每步最大迭代」标签截断，独立显示残差迭代号。
> SHA256：`8cfa454b6ed7b2ff9bef9a883e283f069f95accaf6affb3391a122e8e7f32e33`。
> 复验：stage14 **29/29 PASS**、stage17 **22/22 PASS**。

- 启动器：onedir、`--noupx`、内嵌 `assets\app.ico`（7 档尺寸）。
- 内置运行时：CPython 3.11.9（64 位，214.6 MB）+ PySide6 6.12.0（仅 Core/Gui/Widgets）
  + **101 个离线 wheel（3009.5 MB）**，`requirements.txt` 固定 **100 个包**（4.1.10）。
- 内置 CUDA 栈：`torch==2.13.0+cu126`（2.42 GB wheel）、`torchvision==0.28.0+cu126`、
  `torchaudio==2.11.0+cu126`，来自 PyTorch cu126 源（构建机经 SJTU 镜像下载）。
- 安装包压缩改为 `lzma2/fast`，编译耗时 600.5 s；成品 3076.2 MB，低于 Inno 6.5.2+
  单文件约 4 GB 上限。
- 体积不设上限（4.1.10 / 8.8），以完整可用为优先。

## 3. 端到端验证

| 步骤 | 结果 |
| --- | --- |
| 静默安装到 `%TEMP%\PFSTest2` | PASS，exit 0，112.2 s，安装后 3247.7 MB，文件齐全 |
| 安装向导（中文） | PASS，默认目录 `%LOCALAPPDATA%\Programs\SCR PyFluent WorkBench`（界面未变，截图沿用 8.3 构建） |
| 首次启动 `boot.py --check-only` | PASS，S0→S6 全流程，477.9 s，离线安装 100 个包，venv 约 5.8 GB |
| `runtime\env-manifest.json` | PASS，记录来源、路径、Python 3.11.9、PyFluent 0.43.0、numpy 2.4.6 / pandas 2.3.3 / grpcio 1.85.1 / protobuf 7.36.2 / ansys-units 0.15.0 |
| venv 包完整性 | PASS，`pip list` 102 项（含 pip/setuptools），requirements 100 个 pin 缺失 0 |
| CUDA torch 可用 | PASS，`torch 2.13.0+cu126`、`torchvision 0.28.0+cu126`、`torchaudio 2.11.0+cu126`，`torch.cuda.is_available() == True` |
| PyFluent 可导入 | PASS，`ansys.fluent.core 0.43.0` |
| 启动已安装程序 | PASS，主程序运行在 `runtime\venv\pythonw.exe`，自动识别本机 2025 R1（`D:\SOFTWARE\ANSYS Inc\v251`） |
| 静默卸载 | PASS，exit 0，38.3 s，程序文件 / `runtime` / `runtime_bundle` / `_internal` 全部删除，仅保留 `plugins\`、`user_wheel\` |

截图：

- `screenshots/installer_wizard.png`：安装向导「选择目标位置」页（中文）
- `screenshots/installed_app.png`：已安装程序启动后的「选择 Fluent 版本」弹框（全量 runtime）

## 4. 本轮修复的问题

| 问题 | 处理 |
| --- | --- |
| 构建脚本默认解释器路径少一级 | `..\..\.venv\Scripts\python.exe` |
| 精简 PySide6 时路径写成解释器根目录 | 改为 `Lib\site-packages\PySide6` |
| PowerShell 5.1 读取无 BOM 的 UTF-8 中文注释导致语法错误 | `.ps1` 注释改为 ASCII |
| `ISCC.exe` 无版本资源，版本检测读到 0.0.0.0 | 改读注册表 `DisplayVersion`，回退目录名 |
| `TFileStream.WriteBuffer(Ord('x'), 1)` 类型不匹配 | 改用 `SaveStringToFile` 做可写性探测 |
| 安装器找不到 `ChineseSimplified.isl` | 语言文件随仓库提供（`installer\languages\`，UTF-8 BOM） |
| 安装包 64 位断言错误 | Inno 安装器本体为 32 位引导，改为校验 `ArchitecturesInstallIn64BitMode` |
| 清单 `dependencies` 为空 | `smoke_test` 输出依赖版本字典，清单记录 5 个关键依赖 |
| `pip list --format=json` 混入升级提示导致解析失败 | 改用 `--format=freeze --disable-pip-version-check` |
| torchaudio 2.11.0 依赖 torch==2.11.0，与 torch 2.13.0 冲突 | S5 安装加 `--no-deps`，按构建机 `requirements.txt` 精确复刻 |
| PyTorch 官方源 pip 下载卡死 | 改用 SJTU cu126 镜像；wheel 缓存保留，支持断点续传 |

## 5. 与文档的差异

- 8.5 原文为卸载页「同时删除配置文件与插件」勾选框。Inno Setup 6 不提供卸载自定义页 API
  （无 `CreateUninstallPage` / `TUninstallPage`），改为卸载完成后的确认框：
  默认「否」保留配置与插件；静默卸载直接按默认值保留。
- 8.8 全量包预估「安装包 3–4 GB」，实测 3076.2 MB（3.0 GB），在预估区间内。
- 4.1.10 说明的「系统 Python 与 venv 并集、同名包以 venv 为准」已落实：
  requirements 100 个 pin，wheel 目录含 2 个历史版本（`ansys-tools-common` 0.5.3/0.5.4），
  S5 按 pin 精确安装 0.5.3。

## 6. 重建命令

```powershell
.\.venv\Scripts\python.exe build\make_icon.py
powershell -ExecutionPolicy Bypass -File build\build_launcher.ps1
powershell -ExecutionPolicy Bypass -File build\assemble_runtime_bundle.ps1
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
python verify\stage14\check.py
```
