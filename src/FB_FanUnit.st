(* =====================================================================
   FB_FanUnit - 单台风机单元
   - 故障时禁止启动
   - 启动失败 / 停止失败 反馈判定 (延时确认)
   - 累计运行小时数 (用于主备轮换判断)
   按 1s 任务调用, 累计时间按 T#1S 累加
===================================================================== *)
FUNCTION_BLOCK FB_FanUnit
VAR_INPUT
    xStartCmd    : BOOL;            // 启动命令 (来自联锁逻辑)
    xRunFeedback : BOOL;            // 运行反馈 (接触器/变频器运行信号)
    xFault       : BOOL;            // 故障 (热继电器/变频器故障)
    tFbOnDelay   : TIME := T#3S;    // 反馈确认延时
    tFbOffDelay  : TIME := T#3S;    // 停止确认延时
END_VAR
VAR_OUTPUT
    xStart    : BOOL;      // 实际启动输出
    xRunning  : BOOL;      // 已确认运行状态
    xRunFail  : BOOL;      // 启动失败 (发启动但无反馈)
    xStopFail : BOOL;      // 停止失败 (已停机但仍有反馈)
    rRunHours : REAL;      // 累计运行小时
END_VAR
VAR
    tonRunFail : TON;
    tonStop    : TON;
    tAccum     : TIME;
END_VAR

// 故障时禁止启动
xStart := xStartCmd AND NOT xFault;

// 已确认运行状态
xRunning := xRunFeedback AND NOT xFault;

// 启动失败判定
tonRunFail(IN := xStart AND NOT xRunFeedback, PT := tFbOnDelay);
xRunFail := tonRunFail.Q;

// 停止失败判定
tonStop(IN := NOT xStart AND xRunFeedback, PT := tFbOffDelay);
xStopFail := tonStop.Q;

// 累计运行时间
IF xRunning THEN
    tAccum := tAccum + T#1S;
    IF tAccum >= T#1H THEN
        rRunHours := rRunHours + 1.0;
        tAccum := tAccum - T#1H;
    END_IF;
END_IF;