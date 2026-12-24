# PLC / CODESYS 学习笔记与地铁环控通风节能控制仿真

> 从嵌入式软件 / FPGA / OpenCV / 深度学习背景，转向工业自动化（PLC 调试工程师）的完整学习与项目仓库。
> 全部为个人学习笔记与仿真示例，不代表任何公司官方资料。

---

## 📂 仓库结构

```
PLC-Learning/
├── learning_path_plc.md        # 3 周学习路径 + 面试准备
├── codesys_first_steps.md      # CODESYS 3.5 中文版上手指南
├── metro_ventilation_control.st# 入门单文件版 ST 源码
├── src/                        # 模块化 CODESYS 工程源码
│   ├── FB_DiscretePI.st        #   反作用 PI + 抗积分饱和 + 无扰切换
│   ├── FB_FanUnit.st           #   风机单元 (反馈故障判定 + 运行计时)
│   ├── FB_Damper.st            #   风阀 (开/关互锁 + 行程超时)
│   ├── PRG_Main.st             #   主程序 (模式/联锁/一用一备/报警)
│   └── how_to_import.md        #   导入步骤
├── docs/                       # 设计文档
│   ├── 01_系统设计.md
│   ├── 02_IO点表.md
│   ├── 03_Modbus与HMI.md
│   └── 04_调试验收与面试.md
├── sim/                        # Python 闭环仿真 + 被控对象模型
│   ├── run_simulation.py
│   ├── README.md
│   └── requirements.txt
└── results/                    # 仿真输出 (趋势图 PNG + 数据 CSV)
```

---

## 🎯 仿真项目：地铁车站环控通风系统节能控制

对应「环控/通风空调 + 变频 + PLC + 上位机」场景，控制站内 CO2、温度并节能。

### 控制策略
1. **CO2 按需通风**：PI 控制（反作用，误差=测量−设定），输出 20~50Hz 变频给定
2. **抗积分饱和 + 无扰切换**
3. **温度超限**：>27℃ 满频 50Hz 强化通风（带回差）
4. **联锁**：风阀开到位 + 延时确认后才允许启动风机
5. **一用一备**：1# 风机故障上升沿自动切 2#
6. **火灾联锁**：停送风、关风阀、排烟机投入
7. **报警汇总**：风机/风阀故障、CO2 超标、高温

### 仿真结果（`sim/run_simulation.py`，被控对象模型闭环）

| 场景 | 结果 |
|---|---|
| 正常运营日 | 高峰 CO2 稳定在 800 ppm，频率约 43Hz；低峰降到 20Hz 最低频 |
| 客流阶跃 | PI 把频率从最低提到约 43Hz，CO2 收敛回设定值 |
| 故障切换 | 1# 故障后自动切 2# 送风机 |
| 火灾联锁 | 停送风 + 排烟机投入，恢复后正常 |
| 节能对比 | 相对 50Hz 定频，按需变频能耗约下降 84%（P∝f³） |

![正常运营日](results/scenario_normal.png)
![客流阶跃](results/scenario_step.png)
![故障切换](results/scenario_fault.png)
![火灾联锁](results/scenario_fire.png)
![节能对比](results/scenario_energy.png)

> 注：节能率为演示值，真实值与客流、目标 CO2 门限、风机效率密切相关；被控对象模型为教学用途，非 CFD。

---

## 🚀 快速开始

### CODESYS 运行（ST 源码）
1. 安装 CODESYS Development System + CODESYS Control Win V3（软 PLC）
2. 新建「标准工程」，设备选 CODESYS Control Win V3，语言选 结构化文本 ST
3. 按 `src/how_to_import.md` 创建 4 个 POU 并粘贴代码
4. F11 编译 → 在线登录 → F5 运行；手动写输入变量观察输出

### Python 仿真（无需 CODESYS）
```bash
pip install -r sim/requirements.txt
python sim/run_simulation.py
```
结果输出到 `results/`：5 张趋势图 + CSV 数据。

---

## ⚠️ 说明
- 本仓库代码用于学习与 PC 仿真，未经真机现场调试验证。
- 实际工程中安全联锁、消防逻辑、变频器与 PLC 寄存器地址以官方手册与项目设计文件为准。
- 欢迎交流指正。
