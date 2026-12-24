# CODESYS 3.5 导入本工程（中文版）

按以下顺序在 CODESYS 里创建 4 个 POU 并粘贴对应代码。全部都使用「结构化文本 ST」。

## 前置条件
- 已安装 CODESYS Development System + CODESYS Control Win V3（软 PLC）
- 新建「标准工程」，设备选 CODESYS Control Win V3，语言选 结构化文本 (ST)
- 中文版编辑器默认上下分块：上方是程序体，下方是变量声明。粘贴时把代码里的声明部分放入下方，程序体放入上方，或用「单块编辑器」整体粘贴

## 顺序（先建功能块，再建主程序）

### 1) FB_DiscretePI.st
- 右键 Application → 添加对象 → POU
- 名称：FB_DiscretePI，类型：函数块 Function Block，语言：结构化文本 ST
- 粘贴 FB_DiscretePI.st 内容

### 2) FB_FanUnit.st
- 同上，名称 FB_FanUnit，类型 Function Block，粘贴内容

### 3) FB_Damper.st
- 同上，名称 FB_Damper，类型 Function Block，粘贴内容

### 4) PRG_Main.st
- 右键 Application → 添加对象 → POU
- 名称：PRG_Main（或复用默认 PLC_PRG 并改名），类型：程序 Program，语言 ST
- 粘贴 PRG_Main.st 内容

## 编译与运行
1. 确认 4 个 POU 都存在于 Application 下（两个功能块和一个程序被主程序实例化）。
2. 按 F11 编译，下方消息窗口无红色错误即可。
3. 在线 → 登录（Alt+F8）下载 → F5 运行。
4. 本程序不需要改任务周期：PI 采样由内部 1 秒脉冲实现，任务周期任意。

## 用「仿真输入」手动测试
把下面变量在监视窗口写入 TRUE / 数值（Prepared value + Ctrl+F7），观察输出：

| 输入 | 用于观察 |
|---|---|
| xManualMode=TRUE, xDamperOpenFb=TRUE | 手动模式 + 风阀开到位，启动送/排风机 |
| rCO2=1200 | CO2 偏高，rFreqSet 上升 |
| rCO2=500 | CO2 偏低，rFreqSet 下降 |
| rTemp=30 | 温度超限，rFreqSet 满频 50 Hz |
| xFan1Fault=TRUE | 触发上升沿，自动切到 2 号送风机 |
| xFireSignal=TRUE | 停送风、关风阀、排烟机启动 |

## 与单文件版的区别
`metro_ventilation_control.st`（仓库根目录）是入门单文件版；`src/` 目录是本项目的工程化模块化版本，
结构更清晰、具备风机反馈故障判定、风阀行程超时、累计运行时间、无扰 PI 与抗积分饱和。
