# 阶段四补齐验证（5.8 窗口规范 / 5.9 操作锁 / 5.6 动效）

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| 窗口使用自绘标题栏（5.8） | 通过 | 2049 |
| 最小尺寸 1080x640（5.8） | 通过 | 1080x640 |
| 标题栏高度 36px 且白底（5.8） | 通过 | #ffffff |
| 标题栏文字跟随窗口标题（5.8） | 通过 | SCR PyFluent WorkBench |
| 标题栏含最小化 / 最大化 / 关闭三键（5.8） | 通过 |  |
| 三键默认提示文案（5.8） | 通过 | 最小化/最大化/关闭 |
| 截图 title_normal.png | 通过 |  |
| 最小化 hover 浅蓝底（5.8） | 通过 | #e8f6fd |
| 关闭 hover 红底（5.8） | 通过 | #d9534f |
| 关闭 hover 白色叉（5.8） | 通过 | #fefaf9 |
| 截图 title_close_hover.png | 通过 |  |
| 8 个缩放手柄齐全（5.8） | 通过 | ['bottom', 'bottom_left', 'bottom_right', 'left', 'right', 'top', 'top_left', 'top_right'] |
| 缩放手柄光标随方位变化（5.8） | 通过 | {'bottom': <CursorShape.SizeVerCursor: 5>, 'bottom_left': <CursorShape.SizeBDiagCursor: 7>, 'bottom_right': <CursorShape.SizeFDiagCursor: 8>, 'left': <CursorShape.SizeHorCursor: 6>, 'right': <CursorShape.SizeHorCursor: 6>, 'top': <CursorShape.SizeVerCursor: 5>, 'top_left': <CursorShape.SizeFDiagCursor: 8>, 'top_right': <CursorShape.SizeBDiagCursor: 7>} |
| 四角手柄位于窗口四角（5.8） | 通过 | PySide6.QtCore.QRect(1188, 708, 12, 12) |
| 右下角拖拽改变窗口尺寸（5.8） | 通过 | 1260x760 |
| 缩放不突破最小宽度 1080（5.8） | 通过 | 1080 |
| 标题栏空白区可拖动窗口（5.8） | 通过 | PySide6.QtCore.QPoint(200, 120) -> PySide6.QtCore.QPoint(240, 150) |
| 最大化按钮切换到还原图标（5.8） | 通过 |  |
| 最大化时隐藏缩放手柄（5.8） | 通过 |  |
| 截图 title_maximized.png | 通过 |  |
| 最大化状态下拖动自动还原（5.8） | 通过 |  |
| 拖动还原后缩放手柄恢复（5.8） | 通过 |  |
| 锁定控件登记 hover 提示（5.9） | 通过 | 求解进行中，不可修改 |
| 求解器锁定项也登记提示（5.9） | 通过 |  |
| 插件页刷新按钮登记提示（5.9） | 通过 |  |
| 设置页默认工作目录登记提示（5.9） | 通过 |  |
| hover 已锁定控件显示提示文案（5.9） | 通过 | 求解进行中，不可修改 |
| 离开后提示状态清除（5.9） | 通过 | '' |
| 截图 face_locked_hint.png | 通过 |  |
| 求解结束清除锁定提示（5.9） | 通过 |  |
| 任务栏使用独立 AppUserModelID（8.2） | 通过 | SCR.PyFluent.WorkBench |
| 托盘图标含多尺寸（5.11） | 通过 | [(16, 16), (20, 20), (24, 24), (32, 32), (48, 48)] |
| 托盘图标叠加品牌图（5.11） | 通过 | 297/297 |
| 托盘图标保留状态色（5.11） | 通过 |  |
| 求解完成系统通知（5.11） | 通过 | [('求解完成', '共 120 次迭代'), ('求解完成', '共 30 个时间步')] |
| 求解完成时触发通知信号（5.11） | 通过 | [(50, False)] |
| 托盘三态预览截图（5.11） | 通过 | tray_states.png |
| 导航选中态 120ms 淡入（5.6） | 通过 | mid=0.49 end=1.00 |
| 求解中进度窄带流动（5.6） | 通过 | running=True timer=True |
| 数值刷新高亮动画 120ms（5.6） | 通过 | duration=120 state=State.Running |
| 截图 solver_progress.png | 通过 |  |
| 求解结束后进度流动停止（5.6） | 通过 |  |
| 数值高亮淡出后回到次文字色（5.6） | 通过 | font-size: 12px; color: #5b6b7c; border: none; background: transparent; |
| 减弱动效时导航立即选中（5.6） | 通过 | 1.0 |
| 减弱动效时进度窄带静止（5.6） | 通过 |  |
| 减弱动效时数值不高亮（5.6） | 通过 |  |

结论：全部通过

说明：按钮 / 输入框的 120ms 底色过渡受 Qt QSS 限制（无 transition），保持即时切换；其余 5.6 动效均已实现并遵循减弱动效设置。

截图：face_locked_hint.png / solver_progress.png / title_close_hover.png / title_maximized.png / title_normal.png / tray_states.png