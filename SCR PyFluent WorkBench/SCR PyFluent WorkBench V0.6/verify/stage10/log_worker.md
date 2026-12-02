# 阶段三 7.3-B 面脚本执行验证

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| 首次启用启动 worker | 通过 |  |
| 先读取阶段后写入阶段（7.3.8） | 通过 | [('velocity-inlet-5', 'read'), ('velocity-inlet-6', 'read'), ('velocity-inlet-5', 'write'), ('velocity-inlet-6', 'write')] |
| 框1 返回字典写入 Fluent（7.3.7） | 通过 | {'velocity-inlet-5': {'velocity': 4.2}, 'velocity-inlet-6': {'velocity': 9.9}} |
| worker 常驻复用同一进程 | 通过 |  |
| 框2 由 SDK 在 worker 内读取（7.3.7） | 通过 | 2.0 / 1.0 |
| 写入结果进入下一迭代读取（7.3.8） | 通过 | 4.2 / 9.9 |
| 脚本目录加入 sys.path（7.3.7） | 通过 | [{'velocity': 6.6}] |
| worker 拒绝 launch_fluent（7.3.7） | 通过 | FaceScriptError: 脚本不得调用 launch_fluent() |
| 脚本异常中断并回传 traceback（7.3.9） | 通过 | FaceScriptError: ValueError: boom |
| 超时杀 worker 并重启（7.3.9） | 通过 | 脚本调用超时（1 秒），已重启脚本进程 |
| 检测到脚本修改（7.3.10） | 通过 | ['velocity-inlet-5'] |
| 脚本修改后拒绝继续执行（7.3.10） | 通过 | 脚本已修改，需重启脚本进程 |
| 重启脚本进程后恢复执行（7.3.10） | 通过 | {'velocity': 4.5, 'pressure': 1.0, 'temperature': 280.0, 'species': {'o2': 0.23, 'n2': 0.77}} |
| 重连后 worker 重建会话（7.3.7） | 通过 | 2.0 / 1.0 |
| 换脚本不需要重启进程（7.3.10） | 通过 | ['velocity-inlet-5'] / [] / {'velocity': 7.7, 'pressure': 1.0, 'temperature': 280.0, 'species': {'o2': 0.23, 'n2': 0.77}} |
| 读取脚本按优先级从高到低执行（7.3.8） | 通过 | ['b', 'a'] |
| 运行时参数注入读写脚本（7.3.8） | 通过 | ['b:(0.0123, 42, 7)', 'a:(0.0123, 42, 7)'] |
| 关闭时终止 worker（7.3.7） | 通过 |  |

结论：全部通过