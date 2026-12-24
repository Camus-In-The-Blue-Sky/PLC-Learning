# 仿真说明

本目录用 Python 复现 src/ 中的 ST 控制逻辑，并接入一个被控对象模型（CO2 质量平衡 + 温度模型 + 变频响应），
用于验证闭环性能、生成趋势图和节能对比，无需 CODESYS 即可运行。

## 运行
```
pip install -r requirements.txt
python run_simulation.py
```
结果输出到 `results/`：5 张趋势图 PNG + 对应 CSV（可用 Excel / pandas 继续分析）。

## 与 PLC 代码的对应关系

| ST (src/) | Python (本目录) | 说明 |
|---|---|---|
| FB_DiscretePI | DiscretePI | 位置式 PI + 抗积分饱和 + 无扰切换 |
| FB_FanUnit | FanUnit | 启动/停止失败判定 + 累计运行时间 |
| FB_Damper | Damper | 开/关互锁 + 行程超时 |
| PRG_Main | Engine.step | 模式 / 联锁 / 一用一备 / 报警 |

## 场景
- scenario_normal：完整运营日（CO2 跟踪 800 ppm，按需变频）
- scenario_step：客流阶跃扰动下的 PI 响应
- scenario_fault：1 号送风机故障自动切 2 号
- scenario_fire：火灾联锁（停送风 + 排烟，随后恢复）
- scenario_energy：按需通风相对 50Hz 定频的节能率（风机功率 P∝f^3）

## 模型假设（非 CFD，仅供教学演示）
- CO2：dC/dt = 生成速率 − 换气×（C−室外），换气量与频率线性相关
- 温度：一阶过程趋向平衡温度，平衡温度随客流上升、随通风下降
- 变频：频率给定到实际风量近似一阶惯性
- 风机能耗按相似定律 功率 ∝ 频率三次方
