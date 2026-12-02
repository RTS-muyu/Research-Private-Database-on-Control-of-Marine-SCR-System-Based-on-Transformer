# 阶段三 7.4 工程文件 + 7.7 设置页验证

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| 工程菜单存在（7.4） | 通过 |  |
| 工程菜单含新建/保存/另存为（7.4） | 通过 | ['新建工程', '保存工程', '另存为…'] |
| 截图 project_menu.png | 通过 |  |
| 未加载算例时保存置灰（7.4） | 通过 |  |
| 加载算例后保存可用（7.4） | 通过 |  |
| 保存工程文件（7.4） | 通过 |  |
| 工程文件记录 Fluent 工程路径（7.4） | 通过 | C:/work/FLU |
| 工程文件记录面配置（7.4） | 通过 | [{'face_id': 'velocity-inlet-5', 'zone_id': 5, 'type_key': 'velocity_inlet', 'write_script': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\write.py', 'read_script': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\read.py', 'write_enabled': True, 'read_enabled': False}] |
| 工程文件只存配置不存参数数值（7.4） | 通过 | {'face_id': 'velocity-inlet-5', 'zone_id': 5, 'type_key': 'velocity_inlet', 'write_script': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\write.py', 'read_script': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\read.py', 'write_enabled': True, 'read_enabled': False} |
| 工程文件记录求解设置（7.4） | 通过 | {'iter_count': 321, 'time_step_size': 0.02, 'time_step_count': 44, 'max_iter_per_time_step': 20, 'init_method': 1, 'residual_monitor': True, 'mass_flow_monitor': True} |
| 保存后窗口标题显示工程名（7.4） | 通过 | SCR PyFluent WorkBench — demo |
| 保存后记住上次工程（7.7.2） | 通过 |  |
| 新建工程清空面配置（7.4） | 通过 |  |
| 新建工程恢复求解默认值（7.4） | 通过 |  |
| 新建工程清空工程路径（7.4） | 通过 |  |
| 加载工程成功（7.4） | 通过 |  |
| 工程切换重置折叠面板（5.12） | 通过 |  |
| 加载后面配置恢复（7.4） | 通过 |  |
| 加载后求解设置恢复（7.4） | 通过 |  |
| 加载后工程路径与 FLU 路径恢复（7.4） | 通过 |  |
| 无效工程文件被拒绝（7.4） | 通过 | [('加载工程失败', '工程文件不是有效 JSON：Expecting value: line 1 column 1 (char 0)')] |
| 另存为自动补 .pfwb 后缀（7.4） | 通过 | C:\Users\14793\AppData\Local\Temp\pfwb_project_tf8dmtmq\saved_without_suffix.pfwb |
| 保存工程写回当前路径（7.4） | 通过 |  |
| 求解中新建置灰（5.9） | 通过 |  |
| 求解中新建被拒绝（5.9） | 通过 | [('无法新建工程', '求解进行中，请先停止求解')] |
| 求解中加载被拒绝（5.9） | 通过 |  |
| 启动恢复上次工程（7.7.2） | 通过 |  |
| 设置页已接入导航 | 通过 |  |
| 设置页六组齐全（7.7） | 通过 | ['通用', '求解', '环境', '界面', '日志', '关于'] |
| 设置项数量 3/4/3/1/2/3（7.7） | 通过 | [3, 4, 3, 1, 2, 3] |
| 截图 settings_general.png | 通过 |  |
| 设置即时持久化（7.7.9） | 通过 | {'last_fluent_version': None, 'takeover_config': {}, 'close_behavior': 'direct', 'default_workdir': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\work', 'plugins_enabled': {}, 'reduce_motion': True, 'last_project': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\demo.pfwb', 'restore_last_project': False, 'default_dimension': 2, 'default_precision': 'single', 'default_processor_count': 2, 'mirror_url': 'https://mirror.example/simple', 'log_retention': 5, 'script_call_timeout': 10} |
| 设置预填求解配置（7.7.3） | 通过 | 1/1/2 |
| 镜像地址用于联网安装（7.7.4） | 通过 | ['--index-url', 'https://mirror.example/simple', '--target', 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_project_tf8dmtmq\\plugin\\deps', '--upgrade', 'demo-package'] |
| 截图 settings_environment.png | 通过 |  |
| 求解中重建 runtime 置灰（7.7.4） | 通过 |  |
| 非求解可重建 runtime（7.7.4） | 通过 |  |
| 重建 runtime 需二次确认（7.7.4） | 通过 | [('无法重建 runtime', '当前为开发态（无 runtime_bundle），重建 runtime 仅在打包版可用')] |
| 开发态明确提示无 runtime_bundle（7.7.4） | 通过 |  |
| PyFluent 版本读自 manifest（7.7.7） | 通过 | 9.9.9 |
| 截图 settings_manifest.png | 通过 |  |
| 关于组显示版本与支持范围（7.7.7） | 通过 |  |
| 截图 settings_about.png | 通过 |  |
| 截图 settings_rebuild_confirm.png | 通过 |  |

结论：全部通过

说明：7.4 工程操作入口位于主工作区顶部「工程」菜单，左导航四项保持不变。
说明：7.7.4 重建 runtime 在开发态完成二次确认与提示；实际重建随阶段五 runtime_bundle 落地。

截图：project_menu.png / settings_about.png / settings_environment.png / settings_general.png / settings_manifest.png / settings_rebuild_confirm.png