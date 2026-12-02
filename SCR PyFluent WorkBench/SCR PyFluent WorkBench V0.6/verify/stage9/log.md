# 阶段三 7.2 求解器页验证

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| 导航结构（7.1） | 通过 | ['求解器', '面活动配置', '第三方插件', '设置'] |
| 默认停在求解器页 | 通过 |  |
| 插件宿主嵌入求解器页（6.5） | 通过 |  |
| 未连接空状态（5.13） | 通过 | 未连接 Fluent |
| 未连接时不显示进度条 | 通过 |  |
| 未连接时隐藏 data 操作 | 通过 |  |
| 截图 solver_empty.png | 通过 |  |
| 未加载算例空状态（5.13） | 通过 | 请在配置界面选择 FLU 文件夹后重新连接 |
| 空算例判定 has_case=False | 通过 |  |
| 截图 solver_no_case.png | 通过 |  |
| 加载算例后渲染主体 | 通过 |  |
| 折叠面板四组（7.2.4） | 通过 | ['迭代次数 / 时间步', '初始化', '运行控制', '监测'] |
| 稳态显示迭代次数 | 通过 |  |
| 迭代次数读取自 Fluent | 通过 | 250 |
| 残差曲线有数据 | 通过 | 50 点 / 2 条 |
| 残差用对数纵轴 | 通过 |  |
| 质量流量默认显示 | 通过 |  |
| 截图 solver_steady.png | 通过 |  |
| 迭代次数写回 Fluent | 通过 | 300 |
| 质量流量有数据 | 通过 |  |
| 质量流量用线性纵轴 | 通过 |  |
| 截图 solver_mass.png | 通过 |  |
| 开始求解调用 iterate | 通过 | [{'iter_count': 250}] |
| 求解结束后解锁 | 通过 |  |
| 进度条完成态（7.2.6） | 通过 | 已完成 · 250 / 250 |
| 求解中锁定操作（5.9） | 通过 |  |
| 截图 solver_running.png | 通过 |  |
| 求解结束恢复操作 | 通过 |  |
| 进度条状态与百分比 | 通过 | idle=True mid=True paused=True stopped=True eta=True |
| 折叠面板可收起 | 通过 |  |
| 截图 solver_collapsed.png | 通过 |  |
| 折叠面板可展开 | 通过 |  |
| 瞬态显示时间步与步数 | 通过 |  |
| 时间步长/步数读取自 Fluent | 通过 | 0.005 / 40 |
| 瞬态横轴为时间步 | 通过 |  |
| 截图 solver_transient.png | 通过 |  |
| 算例信息-模型 | 通过 | energy、viscous |
| 算例信息-材料/边界 | 通过 | air / inlet、wall |
| 算例信息-时间类型 | 通过 |  |
| 截图 solver_info.png | 通过 |  |
| 残差曲线可绘制 | 通过 |  |

结论：全部通过

截图：solver_collapsed.png / solver_empty.png / solver_info.png / solver_mass.png / solver_no_case.png / solver_running.png / solver_steady.png / solver_transient.png