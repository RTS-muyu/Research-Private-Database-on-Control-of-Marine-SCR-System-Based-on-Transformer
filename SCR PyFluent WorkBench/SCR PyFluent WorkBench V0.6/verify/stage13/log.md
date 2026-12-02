# 阶段五验证（打包与部署 8.2~8.7）

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| S0 中文 + 空格目录可写（8.7-2） | 通过 | C:\Users\14793\AppData\Local\Temp\pfwb_pack_l31fcn3c\可写 目录 |
| S0 不可写路径被拒绝（8.4） | 通过 |  |
| S0 不可写时阻止启动（8.4） | 通过 | 安装目录不可写，请更换安装位置：FileExistsError: [WinError 183] 当文件已存在时，无法创建该文件。: 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\bad_root\\runtime' |
| S2 接受 3.11 64 位（4.1.2） | 通过 | 3.11.9 64bit |
| S2 拒绝非 3.11（4.1.2） | 通过 |  |
| S2 拒绝 32 位（4.1.2） | 通过 |  |
| S1 无清单时执行首次初始化（4.1.4） | 通过 |  |
| S4 使用内置解释器建 venv（4.1.7） | 通过 | bundled |
| S5 离线安装全部内置 wheel（4.1.4） | 通过 |  |
| S5a user_wheel 缺失包补装（4.1.4） | 通过 | {'installed': ['my_pkg'], 'skipped': [], 'failed': []} |
| S6 写入 env-manifest（4.1.5） | 通过 | ['ansys-fluent-core', 'base_python_path', 'base_python_source', 'created_at', 'dependencies', 'python_version', 'venv_path', 'verified_at'] |
| manifest 记录 PyFluent 版本（4.1.5 / 7.7.7） | 通过 |  |
| 中文路径写入 manifest 可原样回读（8.7-8） | 通过 | C:\Users\14793\AppData\Local\Temp\pfwb_pack_l31fcn3c\安装 目录\runtime\venv |
| S1~S3 快速校验不重建（4.1.5） | 通过 | False |
| 设置页登记重建请求（7.7.4） | 通过 |  |
| 重建请求在下次启动执行（7.7.4） | 通过 |  |
| venv 校验失败自动重建（4.1.4 S2→S4） | 通过 |  |
| S5 失败展示 pip 原因（4.1.4） | 通过 | pip 安装内置依赖失败（常见原因：杀软拦截 / 磁盘空间 / 路径过长） ERROR: no matching distribution |
| 排除 Store 版 Python（4.1.6） | 通过 |  |
| 系统 Python 作为兜底（4.1.7） | 通过 |  |
| settings.json 中文路径原样回读（8.7-8） | 通过 | D:\工程 文件\中文 目录 |
| 引导器在开发态定位仓库根目录 | 通过 | C:\Users\14793\Desktop\PyFluent\SCR PyFluent WorkBench V0.6 |
| 引导器只调用内置 pythonw + boot.py（8.2.1） | 通过 |  |
| 缺少内置运行时时提示重装（8.2.3） | 通过 | ['安装不完整，缺少以下文件：\nC:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\empty_app\\runtime_bundle\\python-3.11\\pythonw.exe\nC:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\empty_app\\boot.py\n\n请重新安装软件。'] |
| 引导器拉起 boot.py（8.2.4） | 通过 | {'args': ['C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\fake_app\\runtime_bundle\\python-3.11\\pythonw.exe', 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\fake_app\\boot.py'], 'cwd': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_pack_l31fcn3c\\fake_app'} |
| boot 拉起 venv pythonw 并跳过重复启动动画（8.2.4） | 通过 |  |
| 主程序支持 --skip-splash（8.2.4） | 通过 |  |
| 默认安装到用户目录（8.4） | 通过 |  |
| 免管理员安装（8.4） | 通过 |  |
| 安装目录可写性探测（8.4） | 通过 |  |
| 卸载默认保留配置与插件（8.5） | 通过 |  |
| 卸载删除 runtime 与程序文件（8.5） | 通过 |  |
| 安装包包含瘦启动器与 boot.py（8.2.3） | 通过 |  |
| 不签名（8.6） | 通过 |  |
| PyInstaller onedir + 禁用 UPX（8.2.2 / 8.6） | 通过 |  |
| 应用图标含 16~256 多尺寸（8.2.2） | 通过 | [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)] |
| 构建链路接入应用图标（8.2.2 / 8.3） | 通过 |  |
| 安装包输出 SHA256（8.6） | 通过 |  |
| runtime_bundle 含解释器与 wheel（8.2.3） | 通过 |  |
| boot.py 渲染启动动画（5.7.1） | 通过 |  |
| 启动动画可截图（5.7.1） | 通过 | 20942 |
| S5 按 wheel 回报安装进度（5.7.1） | 通过 | [0.5, 0.99, 1.0] |
| S5 安装时显示进度条与百分比（5.7.1） | 通过 | #00A6E0/#F4F7FA |
| 进度条在 S5 结束后隐藏（5.7.1） | 通过 | 0 |
| 启动动画已移除虚线轨道（5.7.1） | 通过 |  |
| 启动动画在任务栏显示应用图标（5.11） | 通过 | 1/SCR PyFluent WorkBench |
| boot.py 设置应用图标（5.11） | 通过 |  |

结论：全部通过

环境说明：本机未安装 PyInstaller 与 Inno Setup，因此引导器 / 安装包仅完成脚本与逻辑验证，未产出 exe 与安装程序。
体积预估（8.8）：内置 Python+PySide6 最小集 ≈40MB，PyFluent 依赖 wheel ≈60–80MB，PySide6 完整 wheel ≈50MB，安装包合计 ≈150–180MB。
中文路径实测（8.7）：
- #2 自定义路径含中文与空格、#3 venv 建在中文路径、#8 settings.json 存中文路径：本脚本已覆盖；
- #1 用户名含中文：默认 %LOCALAPPDATA% 路径由安装器保证，需在中文用户名机器上复测；
- #4 工作目录、#5 FLU 工程、#6 插件目录、#7 用户脚本：需接 Fluent 后按清单人工实测。

截图：boot_a.png / boot_b.png / icon_sizes_dark.png