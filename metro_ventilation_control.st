// =====================================================================
//  项目 : 地铁车站环控通风系统节能控制 (仿真示例)
//  平台 : CODESYS V3.5 (IEC 61131-3 ST) / OpenPLC 基本兼容
//  用途 : 单机调试 + 系统联调 + 节能控制 学习样板；可迁移到
//         西门子 SCL / 施耐德 / 汇川 AutoShop
//
//  控制对象(仿真):
//    - 1#/2# 送风机 (一用一备, 变频调速)
//    - 1 台排风机
//    - 送风阀 (带 开到位/关到位 反馈)
//    - CO2 浓度 / 温度 传感器
//  节能策略: CO2 按需通风 + 变频调速 + 火灾联锁 + 故障互备
//
//  【使用提示】把本 POU 放在 1s 的循环任务里运行 (采样周期 = 任务周期)
// =====================================================================
PROGRAM PRG_Ventilation
VAR
    // ============ 数字量输入 DI (仿真中由 HMI / 可视化给定) ==========
    xFan1RunFb      : BOOL;    // 1#送风机 运行反馈
    xFan1Fault      : BOOL;    // 1#送风机 故障(热继/变频器故障)
    xFan2RunFb      : BOOL;    // 2#送风机 运行反馈
    xFan2Fault      : BOOL;    // 2#送风机 故障
    xExhRunFb       : BOOL;    // 排风机 运行反馈
    xExhFault       : BOOL;    // 排风机 故障
    xDamperOpenFb   : BOOL;    // 送风阀 开到位
    xDamperCloseFb  : BOOL;    // 送风阀 关到位
    xManualMode     : BOOL;    // TRUE=手动 / FALSE=自动
    xStartCmd       : BOOL;    // 手动启动按钮
    xStopCmd        : BOOL;    // 手动停止按钮
    xFireSignal     : BOOL;    // 火灾/排烟信号

    // ============ 模拟量输入 AI ==========
    rCO2            : REAL;    // CO2 浓度 ppm (量程 400~2000)
    rTemp           : REAL;    // 温度 (摄氏度)

    // ============ 数字量输出 DO ==========
    xFan1Start      : BOOL;    // 1#送风机 启动
    xFan2Start      : BOOL;    // 2#送风机 启动
    xExhStart       : BOOL;    // 排风机 启动
    xDamperOpen     : BOOL;    // 风阀开
    xDamperClose    : BOOL;    // 风阀关
    xAlarm          : BOOL;    // 综合报警

    // ============ 模拟量输出 AO ==========
    rFreqSet        : REAL;    // 变频器频率给定 Hz (20~50)

    // ============ 参数 (HMI 可设定) ==========
    rCO2_Setpt      : REAL := 800.0;   // CO2 设定值 ppm
    rTemp_High      : REAL := 27.0;    // 温度上限 (摄氏度)
    rKp             : REAL := 2.0;     // 比例增益
    rKi             : REAL := 0.05;    // 积分增益
    rTs             : REAL := 1.0;     // 采样周期 s (=任务周期)
    rFreqMin        : REAL := 20.0;    // 下限频率 Hz
    rFreqMax        : REAL := 50.0;    // 上限频率 Hz

    // ============ 定时器 / 触发器 ==========
    tonDamperOk     : TON;     // 风阀到位确认
    trFan1Fault     : R_TRIG;  // 1#风机故障上升沿

    // ============ 内部变量 ==========
    xRunReq         : BOOL;    // 运行请求(手/自动)
    bUseFan1        : BOOL;    // 当前使用 1#风机
    rPI_Error       : REAL;
    rPI_Integral    : REAL;
    rPI_Out         : REAL;    // PI 输出 0~100 %
END_VAR

// =====================================================================
// 1. 运行请求 (手/自动)
// =====================================================================
IF xManualMode THEN
    IF xStartCmd THEN
        xRunReq := TRUE;
    END_IF;
    IF xStopCmd THEN
        xRunReq := FALSE;
    END_IF;
ELSE
    xRunReq := TRUE;           // 自动: 按时刻表常运行(此处简化)
END_IF;

// =====================================================================
// 2. CO2 按需通风 PI 控制 -> 频率给定
// =====================================================================
rPI_Error := rCO2 - rCO2_Setpt;   (* 反作用: CO2 越高 -> 风量越大 *)
rPI_Integral := rPI_Integral + rPI_Error * rTs;

// 抗积分饱和: 积分项限幅
IF rPI_Integral > 100.0 THEN
    rPI_Integral := 100.0;
END_IF;
IF rPI_Integral < 0.0 THEN
    rPI_Integral := 0.0;
END_IF;

rPI_Out := rKp * rPI_Error + rKi * rPI_Integral;
IF rPI_Out > 100.0 THEN
    rPI_Out := 100.0;
END_IF;
IF rPI_Out < 0.0 THEN
    rPI_Out := 0.0;
END_IF;

// 频率给定 = 下限 + 输出百分比 x (上限 - 下限)
rFreqSet := rFreqMin + (rPI_Out / 100.0) * (rFreqMax - rFreqMin);

// 温度超限: 直接满频强化通风
IF rTemp > rTemp_High THEN
    rFreqSet := rFreqMax;
END_IF;

// =====================================================================
// 3. 一用一备 + 故障切换
// =====================================================================
trFan1Fault(CLK := xFan1Fault);
IF trFan1Fault.Q THEN
    bUseFan1 := FALSE;          // 1#故障 -> 切 2#
END_IF;
IF NOT xFan1Fault THEN
    bUseFan1 := TRUE;           // 1#恢复优先 (可扩展为累计运行时间轮换)
END_IF;

// =====================================================================
// 4. 联锁: 先开风阀 -> 到位确认 -> 起风机
// =====================================================================
IF xFireSignal THEN
    // 火灾: 关风阀、停送风、排风机投入排烟
    xDamperOpen  := FALSE;
    xDamperClose := TRUE;
    xExhStart    := NOT xExhFault;
ELSE
    // 平时: 跟随运行请求开风阀
    xDamperClose := FALSE;
    xDamperOpen  := xRunReq;
END_IF;

// 风阀开到位 + 延时确认
tonDamperOk(IN := xDamperOpenFb, PT := T#2000ms);

// 风机启停 (唯一赋值点, 避免逻辑冲突)
IF xFireSignal THEN
    xFan1Start := FALSE;
    xFan2Start := FALSE;
ELSIF xRunReq AND tonDamperOk.Q THEN
    IF bUseFan1 THEN
        xFan1Start := TRUE;
        xFan2Start := FALSE;
    ELSE
        xFan2Start := TRUE;
        xFan1Start := FALSE;
    END_IF;
    xExhStart := NOT xExhFault;
ELSE
    xFan1Start := FALSE;
    xFan2Start := FALSE;
    xExhStart  := FALSE;
END_IF;

// =====================================================================
// 5. 报警汇总
// =====================================================================
xAlarm := xFan1Fault OR xFan2Fault OR xExhFault
       OR (rCO2 > 1000.0)
       OR (rTemp > rTemp_High + 2.0)
       OR (NOT tonDamperOk.Q AND xDamperOpen);

// =====================================================================
// 6. 变频器 Modbus 写入示例 (频率按 0.01Hz 缩放, 具体寄存器以品牌手册为准)
//    假设置 40001=运行命令 40002=频率给定, 40101=运行反馈
// =====================================================================
(*
  Modbus 主站伪代码(以 CODESYS Fun/Ex 库为例):
  fbModbus(xExecute := TRUE, uiSlaveAddr := 1, uiWriteReg := 40002, uiData := REAL_TO_DINT(rFreqSet*100));
*)