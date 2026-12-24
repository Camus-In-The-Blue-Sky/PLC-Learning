# CODESYS 3.5 第一次上手：从安装到跑通仿真（30 分钟）

> 目标：① 确认软PLC可用 ② 建工程 ③ 点亮第一个变量 ④ 贴入环控通风项目并跑起来

---

## 第 0 步：确认「软 PLC」也装上了（关键）

CODESYS 分两块，缺一不可：
1. **CODESYS Development System（IDE，编辑器）** —— 你已下载。
2. **CODESYS Control Win V3（软 PLC，Windows 上的虚拟 CPU）** —— 没它无法仿真运行。

检查/补装方法：
- 如果桌面/开始菜单看到 **CODESYS Installer**，打开它，勾选安装 CODESYS Control Win V3（和 CODESYS Gateway，一般自动带）。
- 或到 CODESYS Store 搜 CODESYS Control Win V3 单独下载安装。
- 装完后系统托盘（右下角）应出现 Gateway 图标；没有的话，在开始菜单启动 CODESYS Gateway V3。

---

## 第 1 步：新建工程（选对设备）

1. 打开 CODESYS IDE。
2. File → New Project...，左侧模板选 **Standard project**，点 Next。
3. 命名（如 Metro_Ventilation），选好保存路径，点 Next。
4. 两个下拉框：
   - **Device（设备）** 选 CODESYS Control Win V3 (3S - Smart Software Solutions GmbH)。
   - **PLC_PRG language** 选 Structured Text (ST)。
5. Finish。

> 如果设备列表里**没有** CODESYS Control Win V3，说明软 PLC 没装成功，回到第 0 步补装，或 Tools → Device Repository 里 Install... 选中它。

左边项目树会看到：Device (CODESYS Control Win V3) → Application → PLC_PRG。

---

## 第 2 步：先写一个 3 行的测试程序（验证能跑）

双击 PLC_PRG，把默认内容替换成下面这段（一个延时 1 秒的点动延时）：

```
PROGRAM PLC_PRG
VAR
    xIn   : BOOL;    // 手动当输入用
    xOut  : BOOL;    // 输出
    ton1  : TON;     // 延时定时器
END_VAR

ton1(IN := xIn, PT := T#1000ms);
xOut := ton1.Q;
```

---

## 第 3 步：编译 → 登录 → 下载 → 运行

1. **编译**：Build → Generate Code（快捷键 F11）。看下方 Messages 区没有红色 Error 即可。
2. **登录**：Online → Login（快捷键 Alt+F8）。弹窗问是否 Download 时选 Yes。
   - 第一次可能弹「Update device / 设备固件更新」之类，选 Yes / 确定 让它自动更新即可。
3. **运行**：Debug → Start（快捷键 F5）或点工具栏绿色三角。此时程序进入在线运行，变量显示为绿色。

---

## 第 4 步：点亮第一个变量（模拟输入）

仿真时没有真实按钮，所以要手动给输入变量赋值：

1. 让 PLC_PRG 编辑器处于打开、在线状态。
2. 在变量声明区，点 xIn 那行的 **Prepared value（准备值）** 单元格，输入 TRUE，按回车，再按 Ctrl+F7（Debug → Write Values）。
3. 观察：**1 秒后 xOut 变绿（TRUE）**。把 xIn 改回 FALSE 再 Ctrl+F7，xOut 再过 1 秒熄灭。

> 能点亮 xOut，就说明你的 CODESYS 全链路（IDE → 软PLC → 在线读写）已经通了。后面所有仿真输入都靠设值或 HMI 来完成。

---

## 第 5 步：把任务周期改成 1 秒

环控项目里 PI 控制器用 rTs = 1.0 s 当采样周期，所以要把主任务设成 1s：

1. 双击项目树里的 **Task Configuration**（没有就右键 Application → Add Object → Task Configuration）。
2. 双击 **MainTask**，右侧 Type 选 **Cyclic**，Interval 填 **T#1s**。
3. 确认下方 POU 调用里挂着 PLC_PRG（一般默认就有）。

---

## 第 6 步：贴入环控通风项目代码

1. 打开上一份文件 metro_ventilation_control.st，**全选复制**。
2. 回 CODESYS，双击 PLC_PRG，**全选删除**原内容，**粘贴**。
3. 项目代码第一行是 PROGRAM PRG_Ventilation，和 POU 名字 PLC_PRG 不一致会报错，二选一：
   - 右键项目树里的 PLC_PRG → Rename 改成 PRG_Ventilation；或
   - 把代码第一行改成 PROGRAM PLC_PRG。
4. F11 编译，无 Error。
5. Alt+F8 登录下载 → F5 运行。

---

## 第 7 步：手动设一组值，看它跑起来

仿真时这些现场输入都要你手动给（右键变量 → Write Values，或改 Prepared value + Ctrl+F7）：

| 变量 | 设成 | 想看到的效果 |
|---|---|---|
| xManualMode | TRUE | 切手动模式 |
| xDamperOpenFb | TRUE | 风阀开到位（联锁条件满足） |
| rCO2 | 1200 | CO2 偏高 → rFreqSet 升高 |
| rCO2 | 500 | CO2 偏低 → rFreqSet 下降 |
| rTemp | 30 | 超温 → rFreqSet 满频 50Hz |
| xFan1Fault | TRUE | 触发上升沿，自动切 2# 风机 |
| xFireSignal | TRUE | 停送风、开排烟 |

观察重点：rFreqSet（频率）、xFan1Start/xFan2Start（主备切换）、xExhStart、xAlarm。

---

## 常见问题速查

- Login 提示 No gateway / no connection：启动 CODESYS Gateway（开始菜单或托盘图标右键 Start）。
- 设备列表没有 Control Win V3：用 CODESYS Installer 补装软 PLC。
- 下载时一直弹 Update device：统一点 Yes，是正常的首次固件/设备匹配。
- 变量设不了值：确认已 F5 运行、且点的是 Prepared value 而不是 Value（Value 是只读当前值，Prepared 才是你要写进去的）。
- 中文注释乱码：新建工程时把工程/编辑器编码设为 UTF-8，或注释用英文。
- **C0006：应为 【,】【AT】【:】而不是 【(】（报错带 (Decl)）**：程序体被当成变量声明解析了。多半是粘贴位置不对，或声明区/实现区被拆成两块。删掉 PLC_PRG 重建（Add Object → POU，选 ST），把整段代码粘进同一个编辑器，确保 END_VAR 单独占一行、程序体在它之后。
- **登录提示「没有定义活动路径 / No active path」**：CODESYS 没连上可运行的 PLC 目标。先确认软 PLC（CODESYS Control Win V3）已通过 CODESYS Installer 安装并作为 Windows 服务运行，且 CODESYS Gateway 已启动；再在项目树里单击 Device 节点选中它，然后 在线(菜单) → 登录。中文版编辑器默认上下分块（上程序下变量）属正常。

---

## 下一步（跑通后按顺序做）

1. 做 HMI 可视化画面（CODESYS 自带 Visualization），把输入/输出绑成按钮和数值框。
2. 把 rCO2 设成正弦/阶跃，看 rFreqSet 的 PI 响应（这就是性能测试）。
3. 加 Modbus 通信，读写变频器寄存器。
4. 用 Python 导出趋势、算节能率。