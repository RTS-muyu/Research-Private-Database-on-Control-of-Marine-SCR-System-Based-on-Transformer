# SCR PyFluent WorkBench

> 面向 ANSYS Fluent 的桌面工作台：连接 Fluent、配置面活动脚本、逐迭代联动求解。

![Version](https://img.shields.io/badge/version-V0.6-blue)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/PySide6-6.12-41CD52)
![PyFluent](https://img.shields.io/badge/PyFluent-0.43-FFB71B)
![Platform](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4)

## 简介

SCR PyFluent WorkBench 把 PyFluent 的 Fluent 控制能力封装成桌面应用：

- 启动时自动扫描本机 Fluent 安装，选择版本并做连通性检测；
- 支持**新建** Fluent 会话或**接管**已运行实例；
- 在「面活动配置」页为边界面挂载用户 Python 脚本（读取框 / 写入框）；
- 求解时可按「迭代 1 次 → 调用一次脚本」循环执行，实现随迭代变化的边界条件；
- 内置 Python 3.11 与运行时依赖的离线 wheel，安装后无需联网即可运行；开发/构建工具和可选扩展不默认安装，需要时放入 `user_wheel` 补装；CUDA 版 PyTorch 作为选装插件，按需启用。

![主界面](verify/stage12/screenshots/title_normal.png)

## 功能特性

- **环境自检**：内置解释器 + 离线 wheel，首次启动自动创建 venv（S0~S6 流程），安装进度实时显示，失败可一键重建；自检完成后显示「白矮星科技」透明品牌浮层（旋转组合动效，约 3.4 秒）再进入主程序。
- **版本检测**：枚举 `AWP_ROOT###`、注册表与常见安装目录，支持手动指定 `fluent.exe`。
- **连接管理**：新建（可显示/隐藏 Fluent 界面）与接管并行；心跳检测、断线重连提示、托盘状态圆点。
- **面活动配置**：按边界面类型生成参数契约（速度 / 表压 / 温度 / 物种质量分数），支持读取脚本与写入脚本、脚本修改检测、契约校验；读取脚本还可按函数签名取用 14 种面报告（面积、流量、总和、积分、加权平均、极值）。
- **求解联动**：稳态/瞬态切换、残差曲线、按面配置自动显示质量流量、迭代进度、暂停/停止（`interrupt_at="end of iteration"`）、求解完成系统通知。
- **插件体系**：`plugins/` 目录 + `pyfluent_sdk`，支持第三方插件与版本约束。
- **工程化**：中文路径适配、单实例安装包（Inno Setup，同 AppId 覆盖升级、无需先卸载）、静默安装/卸载、完整验证脚本（`verify/stage10`~`stage16`）。

## 环境要求

| 项 | 要求 |
| --- | --- |
| 操作系统 | Windows 10 / 11 x64 |
| Fluent | 2024 R2 ~ 2026 R1（PyFluent 0.43 支持范围） |
| 安装包 | `SCR-PyFluent-WorkBench-Setup-0.6.exe`（8.8 MB）+ `runtime_base.zip`（740.8 MB）；`runtime_cuda.zip`（2483.9 MB）可选，覆盖升级可只带 setup.exe |
| 磁盘 | 安装后约 4 GB（程序 + 内置 wheel + 首次启动生成的 venv）；启用 Torch 选装组件后额外约 5 GB，以实际安装为准 |

## 安装

1. **首次安装**：将 `SCR-PyFluent-WorkBench-Setup-0.6.exe` 和 `runtime_base.zip` 放在同一目录；需要 CUDA 版 PyTorch 时，再放入可选的 `runtime_cuda.zip`（setup SHA256 `1ff59e02423d87908b8b0f46575827daaabd5a9acc8c7ed8d4ae57acc1abc130`）；
2. **覆盖升级**：安装目录已有基础运行环境时，只运行新版安装程序即可；同目录有哪个运行时包，就解压更新哪个，缺少的包不会删除已安装的运行时；
3. 默认安装到 `%LOCALAPPDATA%\Programs\SCR PyFluent WorkBench`，全程免管理员；
4. 安装器将提供的运行时包解压到 `runtime_bundle`；首次启动再创建 venv 并离线安装约 56 个运行时依赖，启动界面显示安装进度；
5. 如需 CUDA 版 PyTorch，在「第三方插件」页打开「Torch 运行时（CUDA）」开关，软件会从 `runtime_bundle\optional\torch` 离线安装；
6. 启动后选择 Fluent 版本并完成连通性检测。

## 源码运行

```powershell
# 准备虚拟环境（Python 3.11）
python -m venv .venv
# 核心依赖（完整固定清单见 runtime_bundle\wheels\requirements.txt；
# CUDA torch 为选装组件，wheel 位于 runtime_bundle\optional\torch）
.venv\Scripts\python.exe -m pip install ansys-fluent-core==0.43.0 PySide6==6.12.0

# 启动主程序
.venv\Scripts\python.exe main.py
```

## 快速开始

1. **连接 Fluent**：选择版本 → 新建或接管 → 等待连接成功；
2. **面活动配置**：选择边界面 → 生成参数契约 → 指定读取/写入脚本；
3. **求解**：设置迭代次数（瞬态为时间步长 / 步数 / 每步最大迭代）→ 开始；启用面脚本时按「迭代 1 次 → 调用脚本」循环，瞬态为「完成 1 个时间步 → 调用脚本」；
4. **查看结果**：残差曲线、质量流量曲线、按时间步（瞬态）或迭代（稳态）显示的进度与求解完成通知。

## 目录结构

```text
SCR PyFluent WorkBench/
├── main.py                 # 主程序入口
├── boot.py                 # 启动动画 + 环境扫描（S0~S6）
├── app/                    # 应用代码（UI、会话、面脚本、插件）
│   ├── ui/                 # 页面与控件
│   ├── face_io.py          # 面参数读写与契约
│   ├── face_worker.py      # 脚本进程（隔离执行用户脚本）
│   ├── face_manager.py     # 逐迭代脚本调度
│   ├── solver_api.py       # 求解/初始化/中断封装
│   └── env_boot.py         # 运行时环境构建
├── plugins/                # 第三方插件（卸载保留）
├── user_wheel/             # 用户补充 wheel（卸载保留）
├── runtime_bundle/         # 内置 Python 与离线 wheel（含选装 optional\torch，随安装包分发）
├── build/                  # 引导器构建与运行时打包脚本
├── installer/              # Inno Setup 安装脚本
├── verify/                 # stage10~stage16 验证脚本与记录
├── templates/              # 脚本模板
└── assets/                 # 图标与资源
```

## 构建与打包

```powershell
# 1) 组装运行时（内置 Python + 全部离线 wheel + 选装 torch wheel）
powershell -File build\assemble_runtime_bundle.ps1

# 2) 构建引导器（PyInstaller onedir，不启用 UPX）
powershell -File build\build_launcher.ps1

# 3) 生成运行环境压缩包并编译安装包
#    输出 setup + runtime_base.zip + runtime_cuda.zip + SHA256
powershell -File installer\build_installer.ps1 -Version 0.6
# 复用上一版本 runtime_bundle：-RuntimeBundle "..\SCR PyFluent WorkBench\runtime_bundle"
# 强制重建压缩包：-RebuildRuntime
```

## 验证

| 阶段 | 内容 | 结果 |
| --- | --- | --- |
| stage9 | 求解器页、进度、曲线、算例信息 | 41/41 PASS |
| stage10 | 面配置 UI + 脚本 worker（优先级 / 运行时参数） | 74/74 + 18/18 PASS |
| stage11 | 求解配置、设置持久化 | 44/44 PASS |
| stage12 | 标题栏、缩放、锁定提示、动效、托盘 | 46/46 PASS |
| stage13 | 启动动画、环境扫描、设置页 | 47/47 PASS |
| stage14 | 打包产物、运行环境压缩包、安装包 | 29/29 PASS |
| stage15 | 实机联调（TESTFLUENT 算例） | 31/31 PASS |
| stage16 | 外部目录 / 只读目录脚本 + 迭代交替 + 中断 | 19/19 PASS |
| stage17 | V0.6 专项：工程路径、瞬态进度、界面响应、最大化、每步最大迭代 | 22/22 PASS |

> V0.6 已重跑 stage9/10（含 worker 18/18）/11/12/13/14/17；stage15/16 需本机 Fluent，结果沿用此前实机联调。

```powershell
.venv\Scripts\python.exe verify\stage12\check.py
.venv\Scripts\python.exe verify\stage15\check.py   # 需要本机 Fluent
```

## 已知限制

- **精度提示**：用双精度求解器读入单精度算例时，Fluent 会弹一次信息框（GUI 模式），点「OK」即可，隐藏模式不弹。
- **实例接管**：PyFluent 隐藏启动会在连接后删除 `serverinfo` 文件，因此只能扫描/接管保留该文件的实例（显示界面或 `cleanup_on_exit=False` 启动）。
- **许可证**：单实例许可证环境下无法并行运行两个 Fluent 会话。
- **模型信息**：「算例信息」中的模型列表在 v251 下可能多列未启用的模型分组（仅展示）。
- **质量流量曲线**：默认按面配置中的面计算，不需要在 Fluent 里手工创建报告定义；面配置为空时回退到算例自带监测集。
- **网格信息**：`mesh.check()` 只输出到 Fluent 控制台，界面显示为加载状态提示。

## 版本记录

### V0.1（2026-11-14）

- 首个打包版本：引导器 + 内置 Python 3.11 + 全量离线 wheel（含 CUDA 版 PyTorch）。
- CUDA 版 PyTorch 改为随包选装插件：默认不安装，在「第三方插件」页打开开关后离线安装到插件目录。
- 完成阶段一~五：连接、插件、脚本执行、GUI 交互、打包部署。
- 实机联调修复：面参数 Group 取值、速度入口表压回退、材料/边界条件枚举、脚本契约错误类型、求解完成通知迭代数、`interrupt` 参数与异步化、废弃 `solution` 路径、移除会阻塞的 `is_iterating()`。
- 启动体验修复：首次安装内置包显示进度条与百分比；移除启动动画的虚线轨道；所有 `netstat` / `powershell` / `pip` 子进程不再弹出黑色或蓝色控制台窗口。

### V0.1 修订（2026-11-15）

- 首次启动精简为约 56 个运行时依赖，并关闭 pip 字节码编译；本机实测离线安装约 33 秒（原约 100 个包）。
- 求解页支持稳态 / 瞬态切换；按当前模式只读写激活的 datamodel 字段，瞬态步数改用 `time_step_count`，字段未激活时显示提示而不是弹「设置失败」。
- 接管配置记住上次的 FLU 文件夹；面配置页切页刷新节流，插件详情改为首次展开时加载，减少从插件页返回时的卡顿。

### V0.2（2026-11-16）

- 面读取脚本支持 14 种 surface-integrals 面报告，按函数签名取参；模板注释完整列出 7 个边界条件参数、14 种报告类型、133 个场变量与 1330 个参数名，不再用示例省略。
- 质量流量曲线改为按面配置强制显示，不再依赖 Fluent 里的报告定义；面配置为空时回退到算例自带监测集。
- 修复 `velocity` 写入只认 `velocity_magnitude` 的问题：按实际面类型探测 `velocity_magnitude` / `velocity` / `velocity_components`，面类型变化时重新解析。
- 修复首次点击只激活窗口不触发导航：主窗口显示和恢复工程后主动抢前台焦点。
- 安装包显式 `UsePreviousAppDir=yes`，同 AppId 直接覆盖升级，不需要先卸载。
- 恢复非阻塞的 `is_iterating()` 查询（`run-calculation/iterating`），供状态轮询与验证使用。
- 修正湍流量等字段别名：v251 实际字段为 `turb-kinetic-energy`、`turb-diss-rate`、`specific-diss-rate`、`heat-flux`。
- V0.2 安装包：`SCR-PyFluent-WorkBench-Setup-0.2.exe`，3076.2 MB，SHA256 `f07dbfb12a320bf9cb35e26f76124698a0e35eaae7e3bc39c6256085062bd840`；stage14 22/22、stage15 31/31 PASS。

### V0.3（2026-11-23）

- 自检完成后新增透明品牌浮层：「白矮星科技」组合标志（刻度环 + 准星 + 吸积环 + 星核），旋转组合入场、收拢退场，约 3.4 秒后拉起主程序；不依赖任何底色。
- 设置页备注移除设计文档阶段编号，只保留功能说明。
- 软件版本号更新为 V0.3。
- V0.3 安装包：`SCR-PyFluent-WorkBench-Setup-0.3.exe`，3076.2 MB，SHA256 `d91b667f22e36421071c390ccf08389a15a5ad0ed253fdfed8a611ccc6323315`；stage14 22/22、stage13 47/47、stage12 46/46 PASS。

### V0.4（2026-12-01）

- 面脚本新增执行优先级：可选无参 `priority()`，返回数字越大越先执行；读取与写入阶段分别按优先级从高到低排序。
- 面脚本新增运行时参数：`flow_time`（秒）、`time_step`、`iteration`，与面参数一样写在函数签名里，不写则不查询。
- 安装包拆分为程序本体 + 基础运行环境包 + CUDA 包：setup.exe 8.8 MB，不再内嵌 3.2 GB 运行时；两个 zip 与安装程序同目录，由安装器解压到 `runtime_bundle`。
- 构建脚本新增 `-RuntimeBundle`（复用上一版本运行时）与 `-RebuildRuntime`（强制重建压缩包）。
- V0.4 产物：setup SHA256 `fc2162e71240b09517959e22c6609556ab7fa9d159ee08bbb7d41110a6ecb651`；`runtime_base.zip` 740.8 MB；`runtime_cuda.zip` 2483.9 MB；stage14 29/29、stage10 worker 18/18 PASS。

### V0.5（2026-12-01）

- 脚本单次调用超时从固定 10 秒改为设置项：设置 → 求解 → 「脚本单次调用超时」，范围 1~600 秒，默认 10 秒。
- 修改后立即作用于运行中的脚本进程；超时仍会杀 worker → 重启 → 中断求解并报错。
- 脚本进程启动时优先使用当前会话的真实连接参数；遇到 gRPC `Stream removed` / 10054 连接重置会自动重试 3 次，仍失败则提示确认 Fluent 是否仍在运行。
- 修正瞬态推进：瞬态改用 `dual_time_iterate` 每次推进 1 个时间步，脚本在每个时间步的所有内迭代结束后调用一次，不再把内迭代当成独立周期。
- 瞬态进度改为按 `time-step` 显示：当前时间步 / 总时间步，不再拿残差迭代数当时间步。
- 瞬态不再查询未激活的 `iter-count`；面读取只取脚本声明过的边界参数，并跳过未激活字段，避免 Fluent 控制台刷 `api-get-var` 错误。
- `dual_time_iterate` 只传时间步数与每步最大迭代数，其余沿用 Fluent 当前设置，避免 `total_time` 等参数越界。
- 覆盖升级支持只运行 setup.exe：安装目录已有完整 `runtime_bundle` 时跳过解压、保留现有运行环境；同目录放入两个 zip 时则重新解压更新。
- 软件版本号更新为 V0.5。
- V0.5 产物：setup SHA256 `784da5080d4a4422ad021d167dd5fd91265a0f00afbea1bff71e40ddd8db3630`；stage10 74/74 + 18/18、stage13 47/47、stage14 29/29 PASS；已实测无压缩包覆盖升级。

### V0.6（2026-12-01）

- 工程路径记忆修正：退出后重开配置界面，回填的是 FLU **文件夹**；历史工程里记录的 `.cas` 文件会自动换成所在目录，不再显示为非法路径。
- 瞬态进度只按物理时间步显示（`第 n / m 步`）；残差迭代号独立显示，不参与进度计算。
- 求解期间界面不再卡死：所有 Fluent 查询（残差、质量流量、时间步）移到后台轮询线程；求解结束的曲线刷新同样异步执行；求解中跳过 3 秒心跳查询；脚本异常时改用异步中断。
- 无边框窗口最大化改为按屏幕可用区域（`availableGeometry`）最大化，不再覆盖任务栏；最大化状态拖动仍会还原到原位置。
- 瞬态新增「每步最大迭代」输入（`transient_controls.max_iter_per_time_step`），随工程文件保存和恢复，推进时直接使用；重打包版本修复该标签显示不全的问题。
- `verify/stage17/check.py`：22 项专项验证，覆盖工程路径、进度、界面响应、最大化、每步最大迭代和标签布局。
- 软件版本号更新为 V0.6。
- V0.6 产物：`SCR-PyFluent-WorkBench-Setup-0.6.exe`（8.8 MB，SHA256 `1ff59e02423d87908b8b0f46575827daaabd5a9acc8c7ed8d4ae57acc1abc130`）+ `runtime_base.zip`（740.8 MB）；`runtime_cuda.zip`（2483.9 MB）可选。已验证仅携带基础包的首次安装。stage17 22/22、stage9 41/41、stage10 74/74 + 18/18、stage11 44/44、stage12 46/46、stage13 47/47、stage14 29/29 PASS；真实 Fluent 2025 R1 验证每步最大迭代读 20 → 写 25 生效、`time-step` 0 → 1。

## 许可证

本项目暂未附带开源许可证文件；如需对外发布，请先补充 `LICENSE`。
