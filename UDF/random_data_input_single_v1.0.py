# -*- coding: utf-8 -*-
# 采用OU奥恩斯坦-乌伦贝克过程生成随机数据
'''
该文件会在相对路径下生成一个基于平均速度和浮动区间的随机速度输入文件，文件类型为.csv。
生成的文件包含时间列和速度列，时间列从0开始，速度列从平均速度开始，根据浮动区间随机变化，步长为0.1。
通过输入来调整进入随机部分的时间步长和总时间步长。
随机输入的生成方式为：OU奥恩斯坦-乌伦贝克过程
'''

import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# 脚本所在目录：所有输出文件（CSV/PNG）保存到与代码文件相同的路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ===================== 固定参数设置 =====================
mean_velocity = 19.0            # 平均速度 (m/s)，OU 过程的长期均值 μ
amplitude = 13.0                # 浮动区间 (m/s)，速度大致在 mean ± amplitude 内变化
dt = 0.1                        # 时间步长 (s)，固定 0.1s
theta = 1.0                     # OU 均值回归速率 (越大越快回归均值，越小越接近随机游走)
# 3σ 准则：使 OU 长期标准差 = amplitude/3，从而约 99.7% 的点落在 mean ± amplitude 内
# (长期标准差 = sigma/sqrt(2θ)，令其 = amplitude/3 ⇒ sigma = amplitude/3 · sqrt(2θ))
sigma = amplitude / 3.0 * np.sqrt(2 * theta)
seed = 42                       # 随机种子，便于复现（设为 None 则完全随机）
clip_to_range = True            # 是否将速度裁剪到 [mean-3·amplitude, mean+3·amplitude]（放宽为3倍，仅作兜底）

# ===================== 控制台输入 =====================
# 说明：
#   总时间步长                 = 生成序列的总步数 N（时间列长度 N，覆盖 0 ~ (N-1)*0.1 s）
#   进入随机部分的时间步长     = 初始保持平均速度不变的步数（之后才开始 OU 随机变化）
def input_int(prompt, min_val):
    while True:
        s = input(prompt).strip()
        try:
            v = int(s)
            if v < min_val:
                print(f"  [错误] 请输入 >= {min_val} 的整数，请重新输入。")
                continue
            return v
        except ValueError:
            print("  [错误] 请输入一个整数。")


total_steps = input_int("\n请输入总时间步长 (总步数，>=1): ", 1)
stable_steps = input_int("请输入进入随机部分的时间步长 (初始保持平均速度的步数，>=0): ", 0)

# ===================== 生成数据 =====================
# 随机数生成器
if seed is not None:
    rng = np.random.default_rng(seed)
else:
    rng = np.random.default_rng()

# 时间列：0, 0.1, 0.2, ..., (N-1)*0.1
time_points = np.arange(total_steps) * dt

# 速度列：初始全部置为平均速度（保证从平均速度开始）
velocities = np.full(total_steps, mean_velocity, dtype=float)

# OU 过程离散化递推：
#   X_{t+1} = X_t + θ·(μ - X_t)·dt + σ·√dt·ε,  ε ~ N(0,1)
# 初始 stable_steps 步保持平均速度不变（"进入随机部分"之前的稳定段），
# 从第 start_ou 步开始进入 OU 随机变化（第 0 步永远保持均值）。
start_ou = max(1, stable_steps)
for i in range(start_ou, total_steps):
    prev = velocities[i - 1]
    velocities[i] = prev + theta * (mean_velocity - prev) * dt \
                    + sigma * np.sqrt(dt) * rng.standard_normal()
    if clip_to_range:
        velocities[i] = np.clip(velocities[i],
                                mean_velocity - 3 * amplitude,
                                mean_velocity + 3 * amplitude)

# ===================== 构造 DataFrame =====================
df = pd.DataFrame({
    'Time (s)': time_points,
    'Velocity (m/s)': velocities
})

# ===================== 保存为 CSV =====================
csv_filename = f'velocity_data_ou_{int(mean_velocity)}ms_{total_steps}steps.csv'
csv_path = os.path.join(SCRIPT_DIR, csv_filename)
df.to_csv(csv_path, index=False, encoding='utf-8-sig')
print(f'CSV文件已保存: {csv_path}')

# ===================== 统计信息 =====================
max_delta = np.max(np.abs(np.diff(velocities))) if total_steps > 1 else 0.0
print('\n' + '=' * 58)
print('数据统计信息:')
print(f'  总时间步长:       {total_steps} 步')
print(f'  稳定段步长:       {stable_steps} 步 (保持平均速度)')
print(f'  随机段步长:       {max(0, total_steps - stable_steps)} 步 (OU 过程)')
print(f'  时间步长:         {dt} s')
print(f'  时间范围:         {time_points[0]:.1f} ~ {time_points[-1]:.1f} s')
print(f'  平均速度:         {mean_velocity} m/s')
print(f'  浮动区间:         ±{amplitude} m/s')
print(f'  速度范围:         {velocities.min():.2f} ~ {velocities.max():.2f} m/s')
print(f'  速度均值:         {velocities.mean():.2f} m/s')
print(f'  速度标准差:       {velocities.std():.2f} m/s')
print(f'  相邻0.1s最大变化: {max_delta:.3f} m/s')
print('=' * 58)

# ===================== 绘图展示 =====================
plt.figure(figsize=(12, 5))
plt.plot(time_points, velocities, 'b-', linewidth=0.8, alpha=0.9, label='OU Velocity (0.1s)')
plt.axhline(y=mean_velocity, color='r', linestyle='--',
            label=f'Mean = {mean_velocity} m/s', alpha=0.7)
plt.axhline(y=mean_velocity + amplitude, color='g', linestyle=':',
            label=f'Upper = {mean_velocity + amplitude} m/s', alpha=0.6)
plt.axhline(y=mean_velocity - amplitude, color='g', linestyle=':',
            label=f'Lower = {mean_velocity - amplitude} m/s', alpha=0.6)
if stable_steps > 0:
    plt.axvline(x=stable_steps * dt, color='orange', linestyle='-.',
                label=f'Random start = {stable_steps * dt:.1f} s', alpha=0.7)

plt.xlabel('Time (s)')
plt.ylabel('Velocity (m/s)')
plt.title(f'Ornstein-Uhlenbeck Random Velocity '
          f'(Mean: {mean_velocity} m/s, ±{amplitude} m/s)')
plt.legend(loc='best', fontsize=9)
plt.grid(True, alpha=0.3)
plt.tight_layout()

plot_filename = f'velocity_plot_ou_{int(mean_velocity)}ms_{total_steps}steps.png'
plot_path = os.path.join(SCRIPT_DIR, plot_filename)
plt.savefig(plot_path, dpi=150)
print(f'图像已保存: {plot_path}')
plt.show()

# ===================== 局部图：取中间 2 秒 =====================
# 以时间序列中点为基准，截取前后各 1 秒（共 2 秒）的局部窗口
total_time = time_points[-1]
center = total_time / 2.0
lo = max(0.0, center - 1.0)
hi = min(total_time, center + 1.0)
local_mask = (time_points >= lo) & (time_points <= hi)
time_local = time_points[local_mask]
vel_local = velocities[local_mask]

plt.figure(figsize=(12, 5))
plt.plot(time_local, vel_local, 'b-', linewidth=1.2, alpha=0.9, label='OU Velocity (0.1s)')
plt.axhline(y=mean_velocity, color='r', linestyle='--',
            label=f'Mean = {mean_velocity} m/s', alpha=0.7)
plt.axhline(y=mean_velocity + amplitude, color='g', linestyle=':',
            label=f'Upper = {mean_velocity + amplitude} m/s', alpha=0.6)
plt.axhline(y=mean_velocity - amplitude, color='g', linestyle=':',
            label=f'Lower = {mean_velocity - amplitude} m/s', alpha=0.6)

plt.xlabel('Time (s)')
plt.ylabel('Velocity (m/s)')
plt.title(f'Ornstein-Uhlenbeck Random Velocity (局部 2s 窗口: {lo:.1f} ~ {hi:.1f} s)')
plt.legend(loc='best', fontsize=9)
plt.grid(True, alpha=0.3)
plt.tight_layout()

plot_local_filename = f'velocity_plot_ou_{int(mean_velocity)}ms_{total_steps}steps_local2s.png'
plot_local_path = os.path.join(SCRIPT_DIR, plot_local_filename)
plt.savefig(plot_local_path, dpi=150)
print(f'局部图像已保存: {plot_local_path}')
plt.show()

# ===================== 打印前 20 条数据预览 =====================
print('\n前20条数据预览:')
print(df.head(20).to_string(index=False))
