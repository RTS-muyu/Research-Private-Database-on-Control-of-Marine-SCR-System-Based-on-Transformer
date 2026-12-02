# 阶段三 7.3-A 面活动配置验证

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| 面活动配置页已接入导航 | 通过 |  |
| 默认空状态（5.13） | 通过 |  |
| 未连接时 + 置灰（7.3.1） | 通过 |  |
| 截图 face_empty.png | 通过 |  |
| 未加载算例时 + 置灰（7.3.1） | 通过 | 加载算例后才能配置面 |
| 截图 face_no_case.png | 通过 |  |
| 加载算例后 + 可用（7.3.1） | 通过 |  |
| 取消新建不创建配置（7.3.1） | 通过 |  |
| 不存在的面 ID 留在弹框（7.3.2） | 通过 | Fluent 中不存在边界面 zone ID 99 |
| 截图 face_dialog_error.png | 通过 |  |
| 存在的面 ID 可确认（7.3.2） | 通过 |  |
| 新建面配置（7.3.1） | 通过 | [(5, 'velocity-inlet-5')] |
| 按整数 zone ID 稳定寻址 | 通过 |  |
| 卡片显示整数 zone ID | 通过 |  |
| 全角数字也能识别为 zone ID（7.3.2） | 通过 |  |
| 面类型来自 Fluent（7.3.3） | 通过 | velocity_inlet |
| 返回值契约来自 Fluent（7.3.3） | 通过 | 入口速度、表压、温度、各物种质量分数 |
| 列表项显示类型与契约（7.3.3） | 通过 |  |
| 新建后生成整宽卡片 | 通过 | 936 / 936 |
| 重复面配置被拒绝（7.3.2） | 通过 |  |
| 每面一张卡片，无独立详情框（7.3.4） | 通过 |  |
| 卡片显示面 ID 与类型（7.3.3） | 通过 |  |
| 卡片含参数写入 / 数据获取两行（7.3.4） | 通过 |  |
| 参数写入行显示返回值契约（7.3.3 / 7.3.5） | 通过 | 返回值契约：入口速度、表压、温度、各物种质量分数 |
| 数据获取行显示函数参数契约（7.3.5） | 通过 | 函数参数契约：def read_face_values(velocity, pressure, temperature, species) |
| 每面一个总开关（7.3.5） | 通过 |  |
| 截图 face_cards.png | 通过 |  |
| 读取该面全部数据 | 通过 | {'velocity': 5.0, 'pressure': 0.0, 'temperature': 300.0, 'species': {'o2': 0.23, 'n2': 0.77}} |
| 框1 参数写入 Fluent | 通过 | {'velocity': 7.5, 'pressure': 0.0, 'temperature': 320.0, 'species': {'o2': 0.23, 'n2': 0.77}} |
| 契约外键名被拒绝（7.3.7） | 通过 | 返回值包含契约外的键：unknown；该面允许：velocity、pressure、temperature、species |
| 未知物种被拒绝 | 通过 | 未知物种：co2；可用物种：o2、n2 |
| 重命名后按 zone ID 同步名称（7.3.2） | 通过 | velocity-inlet-main |
| 按 zone ID 读写不依赖面名称（7.3.2） | 通过 | {'velocity': 7.5, 'pressure': 0.0, 'temperature': 320.0, 'species': {'o2': 0.23, 'n2': 0.77}} |
| 未启用物种时契约不含 species（7.3.3） | 通过 | ['velocity', 'pressure', 'temperature'] |
| 未启用物种时卡片不显示物种契约（7.3.3） | 通过 |  |
| 未启用物种时读取不含 species | 通过 | {'velocity': 5.0, 'pressure': 0.0, 'temperature': 300.0} |
| 未启用物种时写入 species 给出明确错误 | 通过 | 该算例未启用物种，不能写入 species |
| 恢复物种后契约包含 species | 通过 |  |
| 模板可识别（7.3.6） | 通过 |  |
| 多个主函数报错（7.3.6） | 通过 | 脚本必须包含一个顶层主函数（可额外包含 priority()，当前主函数 2 个） |
| 禁止 launch_fluent（7.3.7） | 通过 | 脚本不得调用 launch_fluent() |
| 未选脚本时不能启用 | 通过 | [('无法启用', '请先为该面选择 Python 脚本')] |
| 总开关同时启用两行（7.3.5） | 通过 |  |
| 脚本路径保留（5.12） | 通过 |  |
| 截图 face_scripts.png | 通过 |  |
| 总开关关闭同时停用两行（7.3.5） | 通过 |  |
| 每行提供重置入口（7.3.6） | 通过 |  |
| 有脚本时重置可用 | 通过 |  |
| 重置脚本置空并停用该行 | 通过 | {'face_id': 'velocity-inlet-5', 'zone_id': 5, 'type_key': 'velocity_inlet', 'write_script': '', 'read_script': 'C:\\Users\\14793\\AppData\\Local\\Temp\\pfwb_face_30z_w0gh\\my_read.py', 'write_enabled': False, 'read_enabled': True} |
| 重置后通知脚本管理器刷新快照 | 通过 | 0 -> 1 |
| 未选脚本时重置置灰 | 通过 |  |
| 两行都重置后总开关关闭 | 通过 |  |
| 只读查看脚本内容（5.9） | 通过 |  |
| 截图 face_script_view.png | 通过 |  |
| 求解中锁定新增（5.9） | 通过 |  |
| 求解中锁定删除 / 改 ID / 脚本 / 开关（5.9） | 通过 |  |
| 截图 face_locked.png | 通过 |  |
| 求解结束恢复操作（5.9） | 通过 |  |
| 新建第二个面 | 通过 |  |
| 修改面 ID 被重复校验拦截（7.3.2） | 通过 |  |
| 删除面配置 | 通过 |  |
| 切页后配置保持（5.12） | 通过 |  |
| 切页后脚本路径保持（5.12） | 通过 |  |
| 模板可复制（7.3.6） | 通过 |  |
| 启用面配置后逐迭代运行（7.3.8） | 通过 | [{'iter_count': 1}, {'iter_count': 1}, {'iter_count': 1}, {'iter_count': 1}, {'iter_count': 1}] / cycles=5 |
| 逐迭代运行后完成并解锁 | 通过 | 已完成 · 5 / 5 |
| 截图 solver_face_run.png | 通过 |  |
| 脚本异常中断求解（7.3.9） | 通过 | cycles=3 / calls=3 |
| 脚本异常弹出错误 | 通过 | [('脚本调用失败', '本次运行第 3 轮：面脚本周期\nFaceScriptError: ValueError: boom\n诊断日志：C:\\Users\\14793\\AppData\\Local\\SCR PyFluent WorkBench\\logs\\solver-trace.log\n\nTraceback (most recent call last)')] |
| 脚本修改中断求解并提示（7.3.10） | 通过 | prompt=1 / warnings=[] |
| 默认单次调用超时 10 秒（7.3.9） | 通过 | 10.0 |
| 单次调用超时可调整（7.3.9） | 通过 | 25.5 |
| 脚本修改提示确认后重启（7.3.10） | 通过 | 3 -> 4 |
| 截图 face_modified.png | 通过 |  |

结论：全部通过

截图：face_cards.png / face_dialog_error.png / face_empty.png / face_locked.png / face_modified.png / face_no_case.png / face_script_view.png / face_scripts.png / solver_face_run.png