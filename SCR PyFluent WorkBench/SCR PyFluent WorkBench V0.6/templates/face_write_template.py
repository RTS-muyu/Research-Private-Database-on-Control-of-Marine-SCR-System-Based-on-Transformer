# -*- coding: utf-8 -*-
"""框1（参数配置：用户 → Fluent）脚本模板（设计文档 7.3.5 / 7.3.6）。

使用方式：
1. 复制本文件并改名；
2. 文件内保持一个顶层主函数，可额外包含一个无参 priority()；
3. 修改函数内部实现，返回值必须是字典，键名取自面的返回值契约。

运行时参数（写在函数签名里即可，不写则不计算）：
    flow_time   当前物理时间（瞬态，秒）；稳态为 0
    time_step   当前时间步序号（瞬态）；稳态为 0
    iteration   当前迭代步数

优先级（可选）：
    def priority():
        return 100      # 数字越大越先执行，缺省 0
    读取阶段与写入阶段分别按各自脚本的优先级从高到低排序。

species 是 {物种名: 质量分数} 字典，物种数量由 Fluent 算例决定；
算例未启用物种时契约里不会有 species，请把该键从返回值中删除。
返回契约外的键会报错。

velocity 的写法：
- 速度入口：返回标量（m/s），软件写入 velocity_magnitude；
- 若该面没有 velocity_magnitude（例如某些入口/出口类型），
  请返回 [vx, vy, vz] 三个分量，软件会写入 velocity 或 velocity_components。

禁止在本脚本中调用 launch_fluent()。
"""


def priority():
    """可选：数值越大越先执行；不需要时返回 0 或删除本函数。"""
    return 0


def write_face_values(flow_time=None, iteration=None, time_step=None):
    # 示例：速度入口的返回值契约 = 入口速度、表压、温度、各物种质量分数
    print("flow_time =", flow_time,
          "time_step =", time_step, "iteration =", iteration)
    return {
        "velocity": 5.0,
        "pressure": 0.0,
        "temperature": 300.0,
        # 算例未启用物种时删除下面这一行
        "species": {"o2": 0.23, "n2": 0.77},
    }
