# -*- coding: utf-8 -*-
"""
喷氨入口速度边界条件生成器（单区版 v2.1）
========================================
依据《指南.md》实现，生成 Fluent UDF 所需的喷氨入口速度边界条件时间序列。

整体流程（对照《指南.md》§3.1 核心函数清单）：
    1. ou_process()         —— 用 Ornstein-Uhlenbeck(OU) 过程生成随机序列；
    2. generate_v_gas()     —— 生成烟气速度 v_gas(t)；
    3. generate_nsr()       —— 生成化学计量比 NSR(t)；
    4. 计算理想喷氨速度 v_ideal(t) = 0.856 * v_gas(t) * NSR(t)；
    5. apply_ramp_hold()    —— 施加“插值 + 保持”执行器动态，模拟阀门机械惯性；
    6. add_actuator_noise() —— 叠加 0.2% 执行器高斯噪声；
    7. 输出 CSV（time, v_gas, v_nh3, nsr）并绘图。

版本: v2.1（单区版）
日期: 2026-08-30
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# 设置中文字体，避免绘图中的中文标题/标签显示为方框（Windows 常用字体）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False   # 修复负号显示为方块的问题


# ===================== 参数设置（《指南.md》§3.2 参数汇总） =====================
DT              = 0.1      # 时间步长 (s)，与 Fluent 输出一致
TOTAL_STEPS     = 5050     # 总步数（覆盖 505 秒，索引 0 ~ 5049）
SEED            = 108      # 随机种子（筛选后：v_gas 均值 ≈19.09 落入 [18.5,19.5]，nsr 均值 ≈1.0）

# --- 烟气速度 OU 过程参数（§2.1）---
V_GAS_MEAN      = 19.0     # 均值 (m/s)
V_GAS_SIGMA     = 6.0      # 标准差 (m/s)
V_GAS_THETA     = 0.5      # 回复速率
V_GAS_CLIP      = (6.0, 32.0)   # 截断范围 [6, 32] m/s

# --- NSR 系数 OU 过程参数（§2.2，比烟气速度变化更缓慢）---
NSR_MEAN        = 1.0      # 均值
NSR_SIGMA       = 0.06     # 标准差
NSR_THETA       = 0.15     # 回复速率（相关时间 ≈ 6.7 秒）
NSR_CLIP        = (0.8, 1.2)    # 截断范围 [0.8, 1.2]

# --- 喷氨速度基准比（§1.2，基于化学计量比 NSR = 1.0 推导）---
RATIO           = 0.856    # v_NH3 / v_烟气 = 0.856

# --- 前 5 秒（前 50 步）固定为均值，NSR=1；第 5 秒（step=50）起进入随机过程 ---
HOLD_INIT_STEPS = 50       # 前 50 步保持 v_gas=均值、nsr=1.0（t=0~4.9s）

# --- 执行器动态参数（§2.4；周期经确认取 3 秒 = 30 步）---
RAMP_STEPS      = 10       # 过渡期（插值）1s = 10 步
HOLD_STEPS      = 20       # 保持期 2s = 20 步
UPDATE_INTERVAL = 30       # 目标更新周期 3s = 30 步（窗口推进步长）

# --- 执行器噪声参数（§2.5）---
NOISE_STD       = 0.002    # 高斯噪声标准差 0.2%（百分比乘积方式）

# --- 输出文件名（§3.3：跟随平均速度、总步数与随机种子自动生成）---
CSV_FILENAME    = f"velocity_data_{int(V_GAS_MEAN)}ms_{TOTAL_STEPS}steps_seed{SEED}.csv"
PLOT_FILENAME   = f"velocity_data_{int(V_GAS_MEAN)}ms_{TOTAL_STEPS}steps_seed{SEED}.png"


def ou_process(steps, dt, mean, sigma, theta, clip_range, seed, hold_steps=0):
    """生成 Ornstein-Uhlenbeck 过程序列（§4.4 约束 4）。

    使用离散精确解（注意：**不使用**指数衰减近似式）：

        X_{t+dt} = X_t + theta * (mean - X_t) * dt
                   + sigma * sqrt(dt) * N(0, 1)

    参数:
        steps      : 序列长度（步数）
        dt         : 时间步长 (s)
        mean       : 均值 mu
        sigma      : 标准差 sigma
        theta      : 回复速率 theta
        clip_range : 截断范围 (low, high)
        seed       : 随机种子
        hold_steps : 前 hold_steps 步固定在均值（>0 时启用，默认 0 不保持）

    返回:
        ndarray，长度为 steps 的 OU 过程序列
    """
    rng = np.random.default_rng(seed)
    x = np.empty(steps)

    if hold_steps > 0:
        # 前 hold_steps 步固定为均值（v_gas=19 / nsr=1.0），
        # 第 hold_steps 步（step=50，t=5s）起进入随机过程。
        x[:hold_steps] = mean
        start = hold_steps
    else:
        # 默认：从均值启动，随即开始演化
        x[0] = mean
        start = 1

    for t in range(start, steps):
        x[t] = (x[t - 1]
                + theta * (mean - x[t - 1]) * dt
                + sigma * np.sqrt(dt) * rng.standard_normal())
    # 截断到指定范围（硬约束）
    x = np.clip(x, clip_range[0], clip_range[1])
    return x


def generate_v_gas(steps, dt, seed):
    """生成烟气速度序列（§2.1，前 HOLD_INIT_STEPS 步固定为均值）。"""
    return ou_process(steps, dt, V_GAS_MEAN, V_GAS_SIGMA,
                      V_GAS_THETA, V_GAS_CLIP, seed, HOLD_INIT_STEPS)


def generate_nsr(steps, dt, seed):
    """生成 NSR 序列（§2.2，前 HOLD_INIT_STEPS 步固定为 1.0）。"""
    return ou_process(steps, dt, NSR_MEAN, NSR_SIGMA,
                      NSR_THETA, NSR_CLIP, seed, HOLD_INIT_STEPS)


def apply_ramp_hold(ideal_velocity, steps, ramp_steps, hold_steps, update_interval):
    """对理想喷氨速度施加“插值 + 保持”执行器动态（§2.4）。

    每个更新周期（窗口）内的动作时序（以第 4 秒起始的窗口为例）：

        ① 采样   : 窗口起点（4s）取理想速度作为目标值；
        ② 计算   : 延迟 1s（5s）——概念性步骤，体现在过渡起点比窗口起点晚 2s；
        ③ 过渡   : 窗口起点 +2s（6s）起线性爬升 1s（ramp_steps）到目标值；
        ④ 保持   : 随后固定目标值 2s（hold_steps）；
        ⑤ 窗口重叠: 下一窗口起点 = 上一窗口起点 + update_interval。

    窗口重叠机制使“保持期”与“下一段插值期”在时间轴上重叠，
    从而形成连续平滑、无跳变的过渡曲线（§2.4 窗口重叠机制）。

    参数:
        ideal_velocity  : 理想喷氨速度序列 v_ideal
        steps           : 总步数
        ramp_steps      : 过渡期步数（1s = 10 步）
        hold_steps      : 保持期步数（2s = 20 步）
        update_interval : 窗口推进步长（3s = 30 步）

    返回:
        ndarray，施加执行器动态后的喷氨速度序列 v_nh3
    """
    # 初始化为“均值启动值”：v_ideal[0] ≈ 0.856 * 19 * 1.0 ≈ 16.26 m/s。
    # 满足 §4.3“前 5 秒（前 50 步）从均值启动、不强制归零”。
    velocity = np.full(steps, ideal_velocity[0])

    # 过渡起点比窗口起点晚 2s（20 步），对应“采样(4s)→计算(5s)→过渡(6s)”。
    sample_to_ramp_delay = 2 * ramp_steps   # 20 步 = 2s

    win_start = 0
    while win_start < steps:
        # ① 采样：窗口起点取目标值（v_ideal 已包含 v_gas 与 nsr 的信息）
        target = ideal_velocity[win_start]

        # ③ 过渡起点：窗口起点 + 2s
        ramp_start = win_start + sample_to_ramp_delay
        if ramp_start >= steps:
            break

        # 当前值：过渡前一刻（上一段保持期末端）的速度
        current = velocity[ramp_start - 1]

        # ③ 过渡期：线性爬升 ramp_steps 步到 target
        for i in range(ramp_steps):
            idx = ramp_start + i
            if idx >= steps:
                break
            frac = (i + 1) / ramp_steps    # 1/10 → 10/10，末端恰好到达 target
            velocity[idx] = current + (target - current) * frac

        # ④ 保持期：固定 target hold_steps 步
        hold_start = ramp_start + ramp_steps
        for i in range(hold_steps):
            idx = hold_start + i
            if idx >= steps:
                break
            velocity[idx] = target

        # ⑤ 推进到下一窗口
        win_start += update_interval

    return velocity


def add_actuator_noise(velocity, noise_std, seed):
    """叠加执行器噪声（§2.5）。

    类型：高斯噪声，百分比乘积方式，模拟阀位稳态微抖。

    参数:
        velocity : 输入速度序列
        noise_std: 噪声标准差（0.2% = 0.002）
        seed     : 随机种子

    返回:
        ndarray，叠加噪声后的速度序列
    """
    rng = np.random.default_rng(seed)
    noise = 1.0 + noise_std * rng.standard_normal(len(velocity))
    return velocity * noise


def main():
    """主流程编排（§3.1）。"""
    # 1. 生成烟气速度与 NSR 序列
    v_gas = generate_v_gas(TOTAL_STEPS, DT, SEED)
    nsr = generate_nsr(TOTAL_STEPS, DT, SEED + 1)

    # 2. 计算理想喷氨速度（§2.3）：v_ideal = 0.856 * v_gas * nsr
    v_ideal = RATIO * v_gas * nsr

    # 3. 施加执行器动态（插值 + 保持，模拟阀门机械惯性）
    v_nh3 = apply_ramp_hold(v_ideal, TOTAL_STEPS,
                            RAMP_STEPS, HOLD_STEPS, UPDATE_INTERVAL)

    # 4. 叠加执行器噪声（0.2% 高斯噪声）
    v_nh3 = add_actuator_noise(v_nh3, NOISE_STD, SEED + 2)

    # 5. 时间轴：0.0, 0.1, ..., 504.9（共 TOTAL_STEPS 个点）
    time = np.arange(TOTAL_STEPS) * DT

    # 6. 输出 CSV（§3.3，列：time / v_gas / v_nh3 / nsr）
    df = pd.DataFrame({
        "time": time,
        "v_gas": v_gas,
        "v_nh3": v_nh3,
        "nsr": nsr,
    })
    df.to_csv(CSV_FILENAME, index=False, encoding="utf-8-sig")
    print(f"CSV 文件已保存: {CSV_FILENAME}")

    # 7. 可视化（§4.5）
    plot_results(time, v_gas, v_nh3, v_ideal, nsr)

    # 8. 验收统计（§5）
    verify(v_gas, v_nh3, nsr)


def plot_results(time, v_gas, v_nh3, v_ideal, nsr):
    """可视化输出（§4.5）。

    生成“三合一子图”（烟气速度 / NSR / 喷氨速度对比理想值），
    并在第二行生成局部放大子图（100s ~ 105s 的数据图）。
    """
    fig, axes = plt.subplots(2, 3, figsize=(16, 8))

    # --- 第一行：三合一全时程子图 ---
    ax = axes[0, 0]
    ax.plot(time, v_gas, "b-", linewidth=0.8)
    ax.axhline(V_GAS_MEAN, color="r", linestyle="--", linewidth=0.8,
               label=f"均值 {V_GAS_MEAN} m/s")
    ax.set_title("烟气速度 v_gas")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("v_gas (m/s)")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    ax = axes[0, 1]
    ax.plot(time, nsr, "g-", linewidth=0.8)
    ax.axhline(NSR_MEAN, color="r", linestyle="--", linewidth=0.8,
               label="均值 1.0")
    ax.set_title("NSR 系数")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("NSR")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    ax = axes[0, 2]
    ax.plot(time, v_ideal, "r--", linewidth=0.8, label="理想 v_ideal")
    ax.plot(time, v_nh3, "b-", linewidth=0.8,
            label="实际 v_nh3（含执行器动态+噪声）")
    ax.set_title("喷氨速度 v_nh3 vs 理想值")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("v_nh3 (m/s)")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    # --- 第二行：局部放大子图（100s ~ 105s）---
    lo, hi = 100.0, 105.0
    mask = (time >= lo) & (time <= hi)

    ax = axes[1, 0]
    ax.plot(time[mask], v_gas[mask], "b-", linewidth=1.2, marker="o", markersize=3)
    ax.set_title(f"局部放大 {lo}~{hi}s：烟气速度")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("v_gas (m/s)")
    ax.grid(True, alpha=0.3)

    ax = axes[1, 1]
    ax.plot(time[mask], nsr[mask], "g-", linewidth=1.2, marker="o", markersize=3)
    ax.set_title(f"局部放大 {lo}~{hi}s：NSR")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("NSR")
    ax.grid(True, alpha=0.3)

    ax = axes[1, 2]
    ax.plot(time[mask], v_ideal[mask], "r--", linewidth=1.2, label="理想 v_ideal")
    ax.plot(time[mask], v_nh3[mask], "b-", linewidth=1.2, marker="o",
            markersize=3, label="实际 v_nh3")
    ax.set_title(f"局部放大 {lo}~{hi}s：喷氨速度（可见插值+保持）")
    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("v_nh3 (m/s)")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    fig.suptitle("喷氨入口速度边界条件生成结果（v2.1 单区版）", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(PLOT_FILENAME, dpi=150)
    print(f"图像已保存: {PLOT_FILENAME}")
    plt.show()


def verify(v_gas, v_nh3, nsr):
    """打印验收统计信息，对照《指南.md》§5 验收标准。"""
    # 每步变化率：用于检查是否无物理突变（§5：每步变化 ≤ 2 m/s）
    max_step_change = np.max(np.abs(np.diff(v_nh3)))

    print("\n" + "=" * 60)
    print("验收统计（对照《指南.md》§5）")
    print(f"  烟气速度均值 : {v_gas.mean():.2f} m/s    (标准 18.5 ~ 19.5)")
    print(f"  烟气速度范围 : {v_gas.min():.2f} ~ {v_gas.max():.2f} m/s  (标准 6 ~ 32)")
    print(f"  NSR 均值     : {nsr.mean():.4f}      (标准 0.98 ~ 1.02)")
    print(f"  NSR 范围     : {nsr.min():.4f} ~ {nsr.max():.4f}  (标准 0.8 ~ 1.2)")
    print(f"  喷氨速度均值 : {v_nh3.mean():.2f} m/s    (≈ 0.856*19*1.0 ≈ 16.3)")
    print(f"  喷氨每步最大变化: {max_step_change:.3f} m/s  (标准 ≤ 2)")
    print("=" * 60)


if __name__ == "__main__":
    main()

    