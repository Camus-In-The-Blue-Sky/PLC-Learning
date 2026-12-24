(* =====================================================================
   FB_Damper - 风阀 (带开/关到位反馈与行程超时故障)
   开阀优先 (开/关互锁), 行程超时判定开/关故障
===================================================================== *)
FUNCTION_BLOCK FB_Damper
VAR_INPUT
    xOpenCmd  : BOOL;            // 开阀命令
    xCloseCmd : BOOL;            // 关阀命令
    xOpenFb   : BOOL;            // 开到位反馈
    xCloseFb  : BOOL;            // 关到位反馈
    tTravel   : TIME := T#30S;   // 行程时间
END_VAR
VAR_OUTPUT
    xOpenOut    : BOOL;   // 开阀输出
    xCloseOut   : BOOL;   // 关阀输出
    xOpened     : BOOL;   // 已开到位
    xClosed     : BOOL;   // 已关到位
    xOpenFault  : BOOL;   // 开阀超时故障
    xCloseFault : BOOL;   // 关阀超时故障
END_VAR
VAR
    tonOpen  : TON;
    tonClose : TON;
END_VAR

// 开/关互锁 (开优先)
xOpenOut  := xOpenCmd;
xCloseOut := xCloseCmd AND NOT xOpenCmd;

xOpened := xOpenFb;
xClosed := xCloseFb;

tonOpen(IN := xOpenCmd AND NOT xOpenFb, PT := tTravel);
xOpenFault := tonOpen.Q;

tonClose(IN := xCloseCmd AND NOT xCloseFb, PT := tTravel);
xCloseFault := tonClose.Q;