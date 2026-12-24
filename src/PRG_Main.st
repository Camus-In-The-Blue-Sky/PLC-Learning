(* =====================================================================
   项目   : 地铁车站环控通风系统节能控制 (仿真)
   主程序 : PRG_Main
   依赖   : FB_DiscretePI / FB_FanUnit / FB_Damper
   任务   : 任意周期均可 (PI 采样由内部 1s 脉冲保证)

   控制策略:
     1) CO2 按需通风 + PI + 抗积分饱和
     2) 温度超限满频强化通风 (带回差)
     3) 风阀到位联锁后才允许启动风机
     4) 送风机一用一备 + 故障自动切换
     5) 火灾联锁: 停送风 / 关风阀 / 排烟
     6) 报警汇总
===================================================================== *)
PROGRAM PRG_Main
VAR
    (* ---------- 仿真输入 (实机映射到 DI / AI) ---------- *)
    xManualMode   : BOOL;    // 手自动选择
    xStartCmd     : BOOL;    // 手动启动
    xStopCmd      : BOOL;    // 手动停止
    xFireSignal   : BOOL;    // 火灾信号
    rCO2          : REAL;    // CO2 浓度 ppm
    rTemp         : REAL;    // 温度 摄氏度
    xFan1RunFb    : BOOL;  xFan1Fault : BOOL;   // 1# 送风机
    xFan2RunFb    : BOOL;  xFan2Fault : BOOL;   // 2# 送风机
    xExhRunFb     : BOOL;  xExhFault  : BOOL;   // 排风机
    xDamperOpenFb : BOOL;  xDamperCloseFb : BOOL;  // 送风阀到位

    (* ---------- 输出 (实机映射到 DO / AO) ---------- *)
    xFan1Start   : BOOL;    // 1# 送风机启动
    xFan2Start   : BOOL;    // 2# 送风机启动
    xExhStart    : BOOL;    // 排风机启动
    xDamperOpen  : BOOL;    // 风阀开
    xDamperClose : BOOL;    // 风阀关
    rFreqSet     : REAL;    // 变频器频率给定 Hz (20~50)

    (* ---------- 报警 ---------- *)
    xAlarmCommon   : BOOL;
    xAlarmCO2High  : BOOL;
    xAlarmTempHigh : BOOL;
    xAlarmFan      : BOOL;
    xAlarmDamper   : BOOL;

    (* ---------- 参数 (HMI 可设定) ---------- *)
    rCO2_Setpt   : REAL := 800.0;    // CO2 设定值 ppm
    rCO2_Kp      : REAL := 2.0;      // 比例增益
    rCO2_Ti      : REAL := 300.0;    // 积分时间 s
    rTemp_High   : REAL := 27.0;     // 温度上限 摄氏度
    rTemp_Hyst   : REAL := 1.0;      // 温度回差
    rCO2_AlarmHi : REAL := 1000.0;   // CO2 报警上限
    rFreqMin     : REAL := 20.0;     // 下限频率 Hz
    rFreqMax     : REAL := 50.0;     // 上限频率 Hz

    (* ---------- 内部状态 ---------- *)
    iMode        : INT;      // 0=停机 1=正常运行 2=火灾
    xRunRequest  : BOOL;     // 运行请求
    bUseFan1     : BOOL;     // 当前使用第 1 台送风机
    xDamperOk    : BOOL;     // 风阀开到位
    xTempOverride: BOOL;     // 温度超限强制满频
    xFan1Cmd     : BOOL;     // 1# 启动命令
    xFan2Cmd     : BOOL;     // 2# 启动命令
    xExhCmd      : BOOL;     // 排风机启动命令

    (* ---------- 功能块实例 ---------- *)
    piCO2      : FB_DiscretePI;
    fbDamper   : FB_Damper;
    fbFan1     : FB_FanUnit;
    fbFan2     : FB_FanUnit;
    fbExh      : FB_FanUnit;

    (* ---------- 时序 ---------- *)
    tonSample  : TON;     // 1s 采样脉冲
    trFan1Fault: R_TRIG;  // 1# 风机故障上升沿
END_VAR

// ============================ 0. 1s 采样脉冲 ============================
tonSample(IN := NOT tonSample.Q, PT := T#1S);

// ============================ 1. 运行模式判定 ============================
IF xFireSignal THEN
    iMode := 2;
ELSIF xManualMode THEN
    iMode := 1;
    IF xStartCmd THEN xRunRequest := TRUE; END_IF;
    IF xStopCmd  THEN xRunRequest := FALSE; END_IF;
ELSE
    iMode := 1;              // 自动: 按时刻表运行 (此处简化)
    xRunRequest := TRUE;
END_IF;

// ============================ 2. CO2 PI 控制 (每秒) ============================
IF tonSample.Q THEN
    piCO2(
        rSetpoint  := rCO2_Setpt,
        rFeedback  := rCO2,
        rKp        := rCO2_Kp,
        rTi        := rCO2_Ti,
        rTs        := 1.0,
        rOutMin    := rFreqMin,
        rOutMax    := rFreqMax,
        xEnable    := (iMode = 1),
        xManual    := FALSE,
        rManualOut := 0.0
    );
    rFreqSet := piCO2.rOut;
END_IF;

// ============================ 3. 温度超限强制满频 (带回差) ============================
IF rTemp > rTemp_High THEN
    xTempOverride := TRUE;
ELSIF rTemp < (rTemp_High - rTemp_Hyst) THEN
    xTempOverride := FALSE;
END_IF;
IF xTempOverride THEN
    rFreqSet := rFreqMax;
END_IF;

// ============================ 4. 风阀联锁 ============================
IF iMode = 2 THEN
    xDamperOpen  := FALSE;
    xDamperClose := TRUE;
ELSE
    xDamperClose := FALSE;
    xDamperOpen  := xRunRequest;
END_IF;

fbDamper(
    xOpenCmd  := xDamperOpen,
    xCloseCmd := xDamperClose,
    xOpenFb   := xDamperOpenFb,
    xCloseFb  := xDamperCloseFb,
    tTravel   := T#30S
);
xDamperOk := fbDamper.xOpened;

// ============================ 5. 一用一备 + 故障切换 ============================
trFan1Fault(CLK := xFan1Fault);
IF trFan1Fault.Q THEN
    bUseFan1 := FALSE;
END_IF;
IF NOT xFan1Fault THEN
    bUseFan1 := TRUE;
END_IF;

// ============================ 6. 风机启动命令 + 反馈 ============================
xFan1Cmd := FALSE;
xFan2Cmd := FALSE;
xExhCmd  := FALSE;

IF iMode = 2 THEN
    xExhCmd := NOT xExhFault;      // 火灾: 排烟
ELSIF (iMode = 1) AND xRunRequest AND xDamperOk THEN
    xFan1Cmd := bUseFan1;
    xFan2Cmd := NOT bUseFan1;
    xExhCmd  := NOT xExhFault;
END_IF;

fbFan1(
    xStartCmd    := xFan1Cmd,
    xRunFeedback := xFan1RunFb,
    xFault       := xFan1Fault,
    tFbOnDelay   := T#3S,
    tFbOffDelay  := T#3S
);
fbFan2(
    xStartCmd    := xFan2Cmd,
    xRunFeedback := xFan2RunFb,
    xFault       := xFan2Fault,
    tFbOnDelay   := T#3S,
    tFbOffDelay  := T#3S
);
fbExh(
    xStartCmd    := xExhCmd,
    xRunFeedback := xExhRunFb,
    xFault       := xExhFault,
    tFbOnDelay   := T#3S,
    tFbOffDelay  := T#3S
);

xFan1Start := fbFan1.xStart;
xFan2Start := fbFan2.xStart;
xExhStart  := fbExh.xStart;

// ============================ 7. 报警汇总 ============================
xAlarmFan := xFan1Fault OR xFan2Fault OR xExhFault
          OR fbFan1.xRunFail OR fbFan1.xStopFail
          OR fbFan2.xRunFail OR fbFan2.xStopFail
          OR fbExh.xRunFail  OR fbExh.xStopFail;

xAlarmDamper := fbDamper.xOpenFault OR fbDamper.xCloseFault;
xAlarmCO2High := rCO2 > rCO2_AlarmHi;
xAlarmTempHigh := rTemp > (rTemp_High + 2.0);

xAlarmCommon := xAlarmFan OR xAlarmDamper OR xAlarmCO2High OR xAlarmTempHigh;