# 阶段5 验证日志（连接失败处理 4.5）

## 失败归类（4.5.6）

| 异常样例 | 严重性 | 结论 | 自动重试 |
| --- | --- | --- | --- |
| ConnectionRefusedError: [WinError 10061] 目标计算机 | retry | 无法连接该 Fluent 实例 | True |
| TimeoutError: Fluent startup timed out after 1 | retry | Fluent 启动超时（3 分钟） | True |
| licensing error: no license available for flue | warn | license 不足，无法启动 Fluent | False |
| ModuleNotFoundError: No module named 'ansys.fl | fatal | 运行环境不完整 | False |
| FileNotFoundError: fluent.exe not found | warn | 找不到 Fluent 可执行文件 | False |
| OSError: [WinError 10048] address already in u | retry | 启动端口被占用 | True |
| RuntimeError: unsupported version 2027 R1 | warn | 所选版本与实例不匹配 | False |
| RuntimeError: 某个未归类的新异常 | retry | 正式启动失败 | False |

## 卡片行为

| 检查项 | 结果 |
| --- | --- |
| 重试型竖条颜色 | #00A6E0 |
| 重试型主按钮 | 重试 |
| 重试中标题 | 正在重试…（第 1 次） |
| 重试中扫描线 | True |
| 详情已展开 | True |
| 需干预主按钮 | 返回修改 |
| 需干预竖条颜色 | #E8A33D |
| 不可恢复主按钮 | 打开日志 |
| 不可恢复有重试按钮 | False |
| 不可恢复竖条颜色 | #D9534F |
| 日志文件数 | 20 |
| 最近日志 | 20261113-194943.log |
| 日志上限 | 20 |
| 日志首段 | 时间：2026-11-13 19:49:43 / 阶段：接管 / 结论：license 不足，无法启动 Fluent / 建议：请释放一个求解器 license，或返回上一步更换版本 / 严重性：warn /  |

截图：card_retry.png / card_retrying.png / card_details.png / card_warn.png / card_fatal.png