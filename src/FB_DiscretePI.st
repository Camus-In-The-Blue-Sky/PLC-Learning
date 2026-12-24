(* =====================================================================
   FB_DiscretePI - 离散 PI 控制器 (反作用调节)
   位置式算法 + 抗积分饱和 + 手动无扰切换
   反作用: 输出增大使被测量下降 (通风/冷却), 误差 = 测量值 - 设定值
   - rTi = 0 时退化为纯比例控制
   - rTs 必须等于本功能块的调用周期 (本项目为 1s)
   - xManual = TRUE 时输出跟随 rManualOut, 并回算积分项实现无扰切换
===================================================================== *)
FUNCTION_BLOCK FB_DiscretePI
VAR_INPUT
    rSetpoint  : REAL;    // 设定值 (如 CO2 目标 ppm)
    rFeedback  : REAL;    // 反馈值 (测量值)
    rKp        : REAL;    // 比例增益
    rTi        : REAL;    // 积分时间 (s), 0 = 关闭积分
    rTs        : REAL;    // 采样周期 (s) = 调用周期
    rOutMin    : REAL;    // 输出下限
    rOutMax    : REAL;    // 输出上限
    xEnable    : BOOL;    // 使能
    xManual    : BOOL;    // 手动模式
    rManualOut : REAL;    // 手动输出值
END_VAR
VAR_OUTPUT
    rOut    : REAL;    // 控制器输出
    rError  : REAL;    // 当前误差
    rP      : REAL;    // 比例项
    rI      : REAL;    // 积分项
    xLimit  : BOOL;    // 输出处于限幅
END_VAR
VAR
    rIntegral : REAL;  // 积分累计值
END_VAR

IF NOT xEnable THEN
    rOut := rOutMin;
    rIntegral := 0.0;
    rP := 0.0;
    rI := 0.0;
    rError := 0.0;
    xLimit := FALSE;
    RETURN;
END_IF;

// 反作用调节: 输出(风量)增大使被测量(CO2/温度)下降, 故误差 = 测量值 - 设定值
rError := rFeedback - rSetpoint;
rP := rKp * rError;

IF rTi > 0.0 THEN
    rIntegral := rIntegral + (rKp / rTi) * rError * rTs;
END_IF;

IF xManual THEN
    rOut := rManualOut;
    rIntegral := rOut - rP;    // 无扰回算
ELSE
    rOut := rP + rIntegral;
END_IF;

// 输出限幅 + 反向钳位积分 (抗积分饱和)
IF rOut > rOutMax THEN
    rOut := rOutMax;
    rIntegral := rOutMax - rP;
ELSIF rOut < rOutMin THEN
    rOut := rOutMin;
    rIntegral := rOutMin - rP;
END_IF;

rI := rIntegral;
xLimit := (rOut <= rOutMin) OR (rOut >= rOutMax);