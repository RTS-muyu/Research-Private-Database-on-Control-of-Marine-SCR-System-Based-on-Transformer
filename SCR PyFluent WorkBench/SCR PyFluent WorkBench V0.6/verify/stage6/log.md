# 阶段6 验证日志（会话生命周期 4.6 / 品牌区 4.7）

| 检查项 | 结果 |
| --- | --- |
| attach 后状态 | 活跃 |
| 心跳已启动 | True |
| 品牌区第一行 | 2025 R1 已连接 |
| 品牌区第二行 | 120 / 500 |
| 断连后状态 | 重连中 |
| 重连中状态 | 重连中 |
| 重连尝试次数 | 3 |
| 重连后状态 | 活跃 |
| 失联状态 | 失联 |
| 重连参数 | 间隔 200ms / 上限 50 次 |
| 失联时托盘提示 | 单击恢复（5.11） |

## 状态迁移序列

活跃 → 重连中 → 活跃 → 失联

截图：conn_connected / conn_reconnecting / conn_reconnected / conn_lost · brand_connected / brand_reconnecting / brand_lost