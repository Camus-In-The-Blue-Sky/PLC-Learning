# -*- coding: utf-8 -*-
u'地铁车站环控通风系统节能控制 闭环仿真'
# 本脚本用 Python 复现 src/ 中 ST 控制逻辑, 并接入被控对象模型, 生成趋势图与 CSV
# 运行: python run_simulation.py   (结果输出到 results/)

import csv, math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'results')
os.makedirs(OUT, exist_ok=True)

FREQ_MIN = 20.0
FREQ_MAX = 50.0
Q_MAX = 0.02        # 50Hz 时换气次数 1/s
Q_BASE = 0.008      # 20Hz 最低频时仍有的换气次数 1/s
C_OUT = 420.0       # 室外 CO2 ppm
KPP = 0.02          # 每人产 CO2 速率贡献 ppm/s
G_BASE = 0.12       # 本底 CO2 生成 ppm/s
TAU_T = 600.0       # 温度时间常数 s
TAU_F = 25.0        # 变频响应时间常数 s
COOL_COEF = 16.0    # 全频通风降温能力 (摄氏度)
SETPT = 800.0
KP = 2.0
TI = 300.0
TEMP_HIGH = 27.0
TEMP_HYST = 1.0

# ---------------- 控制器 (镜像 ST) ----------------
class DiscretePI(object):
    def __init__(self, out_min=FREQ_MIN, out_max=FREQ_MAX):
        self.out_min = out_min
        self.out_max = out_max
        self.integral = 0.0
        self.out = out_min
        self.error = 0.0
        self.p = 0.0
        self.i = 0.0
    def step(self, setpoint, feedback, kp, ti, ts, enable, manual, manual_out):
        if not enable:
            self.out = self.out_min
            self.integral = 0.0
            self.p = 0.0
            self.i = 0.0
            self.error = 0.0
            return self.out
        self.error = feedback - setpoint
        self.p = kp * self.error
        if ti > 0.0:
            self.integral += (kp / ti) * self.error * ts
        if manual:
            self.out = manual_out
            self.integral = self.out - self.p
        else:
            self.out = self.p + self.integral
        if self.out > self.out_max:
            self.out = self.out_max
            self.integral = self.out_max - self.p
        elif self.out < self.out_min:
            self.out = self.out_min
            self.integral = self.out_min - self.p
        self.i = self.integral
        return self.out

class FanUnit(object):
    def __init__(self):
        self.run_fail_t = 0.0
        self.stop_t = 0.0
        self.run_hours = 0.0
        self.acc = 0.0
    def step(self, start_cmd, run_fb, fault, dt, on_delay=3.0, off_delay=3.0):
        start = start_cmd and (not fault)
        running = run_fb and (not fault)
        if start and not run_fb:
            self.run_fail_t += dt
        else:
            self.run_fail_t = 0.0
        run_fail = self.run_fail_t >= on_delay
        if (not start) and run_fb:
            self.stop_t += dt
        else:
            self.stop_t = 0.0
        stop_fail = self.stop_t >= off_delay
        if running:
            self.acc += dt
            if self.acc >= 3600.0:
                self.run_hours += 1.0
                self.acc -= 3600.0
        return start, running, run_fail, stop_fail, self.run_hours

class Damper(object):
    def __init__(self, travel=15.0):
        self.travel = travel
        self.pos = 0.0
        self.open_t = 0.0
        self.close_t = 0.0
    def step(self, open_cmd, close_cmd, dt):
        if open_cmd:
            self.pos = min(1.0, self.pos + dt / self.travel)
            self.open_t = 0.0
        elif close_cmd:
            self.pos = max(0.0, self.pos - dt / self.travel)
            self.close_t = 0.0
        open_fb = self.pos >= 0.99
        close_fb = self.pos <= 0.01
        if open_cmd and not open_fb:
            self.open_t += dt
        if close_cmd and not close_fb:
            self.close_t += dt
        return open_cmd, (close_cmd and not open_cmd), open_fb, close_fb, (self.open_t >= self.travel), (self.close_t >= self.travel)

# ---------------- 排程 ----------------
def occupancy(t_h):
    if t_h < 6.0 or t_h >= 23.0:
        return 20.0
    if 7.0 <= t_h < 9.0:
        return 320.0
    if 17.0 <= t_h < 19.0:
        return 300.0
    return 90.0

def ambient(t_h, midday_peak=6.0):
    base = 26.0
    if 12.0 <= t_h < 15.0:
        return base + midday_peak
    return base

class Engine(object):
    def __init__(self):
        self.pi = DiscretePI()
        self.damper = Damper(15.0)
        self.fan1 = FanUnit()
        self.fan2 = FanUnit()
        self.exh = FanUnit()
        self.co2 = 520.0
        self.temp = 26.0
        self.f_cur = 0.0
        self.fb1 = 0.0
        self.fb2 = 0.0
        self.fb_exh = 0.0
        self.use_fan1 = True
        self.override = False
        self.prev_fan1_fault = False
        self.prev_fire = False
        self.alarm = False
        self.co2_alarm = False
        self.temp_alarm = False
        self.fan_alarm = False
        self.damper_alarm = False
    def step(self, t, dt, fire, fan1_fault, fan2_fault, exh_fault, t_h, midday_peak):
        occ = occupancy(t_h)
        g = KPP * occ + G_BASE
        # ---- 模式 ----
        mode = 2 if fire else 1
        # ---- CO2 PI ----
        freq_cmd = self.pi.step(SETPT, self.co2, KP, TI, dt, (mode == 1), False, 0.0)
        # ---- 温度超限 ----
        if self.temp > TEMP_HIGH:
            self.override = True
        elif self.temp < (TEMP_HIGH - TEMP_HYST):
            self.override = False
        if self.override:
            freq_cmd = FREQ_MAX
        # ---- 风阀 ----
        if mode == 2:
            open_cmd = False; close_cmd = True
        else:
            open_cmd = True; close_cmd = False
        dc = self.damper.step(open_cmd, close_cmd, dt)
        damper_ok = dc[2]
        self.damper_alarm = dc[4] or dc[5]
        # ---- 一用一备 ----
        if fan1_fault and not self.prev_fan1_fault:
            self.use_fan1 = False
        if not fan1_fault:
            self.use_fan1 = True
        self.prev_fan1_fault = fan1_fault
        # ---- 风机命令 ----
        fan1_cmd = False; fan2_cmd = False; exh_cmd = False
        if mode == 2:
            exh_cmd = not exh_fault
        elif damper_ok:
            fan1_cmd = self.use_fan1
            fan2_cmd = not self.use_fan1
            exh_cmd = not exh_fault
        # ---- 反馈一阶延迟 ----
        s1 = (fan1_cmd and (not fan1_fault)).__bool__()
        s2 = (fan2_cmd and (not fan2_fault)).__bool__()
        se = (exh_cmd and (not exh_fault)).__bool__()
        self.fb1 += (float(s1) - self.fb1) * dt / 2.0
        self.fb2 += (float(s2) - self.fb2) * dt / 2.0
        self.fb_exh += (float(se) - self.fb_exh) * dt / 2.0
        r1 = self.fb1 > 0.5; r2 = self.fb2 > 0.5; re_ = self.fb_exh > 0.5
        u1 = self.fan1.step(fan1_cmd, r1, fan1_fault, dt)
        u2 = self.fan2.step(fan2_cmd, r2, fan2_fault, dt)
        ue = self.exh.step(exh_cmd, re_, exh_fault, dt)
        fan_running = r1 or r2
        self.fan_alarm = fan1_fault or fan2_fault or exh_fault or u1[2] or u1[3] or u2[2] or u2[3] or ue[2] or ue[3]
        # ---- 变频响应 ----
        target_f = freq_cmd if fan_running else 0.0
        self.f_cur += (target_f - self.f_cur) * dt / TAU_F
        # ---- 被控对象 ----
        q = Q_BASE + (Q_MAX - Q_BASE) * max(0.0, min(1.0, (self.f_cur - FREQ_MIN) / (FREQ_MAX - FREQ_MIN)))
        self.co2 += (g - q * (self.co2 - C_OUT)) * dt
        qq = q / Q_MAX
        t_eq = ambient(t_h, midday_peak) + 0.02 * occ - COOL_COEF * qq
        self.temp += (t_eq - self.temp) * dt / TAU_T
        self.co2_alarm = self.co2 > 1000.0
        self.temp_alarm = self.temp > (TEMP_HIGH + 2.0)
        self.alarm = self.fan_alarm or self.damper_alarm or self.co2_alarm or self.temp_alarm
        return {
            't': t, 't_h': t_h, 'occ': occ, 'co2': self.co2, 'temp': self.temp,
            'freq_cmd': freq_cmd, 'f_cur': self.f_cur, 'q': q,
            'fan1': float(u1[0]), 'fan2': float(u2[0]), 'exh': float(ue[0]),
            'fan_running': fan_running, 'override': self.override, 'alarm': self.alarm,
            'run_hours': u1[4] + u2[4]
        }

# ---------------- 运行器 ----------------
def run(duration_h, log_every, events, midday_peak=6.0, init_engine=None):
    eng = init_engine or Engine()
    dt = 1.0
    total = int(duration_h * 3600)
    rows = []
    ev = {k: False for k in ['fire', 'fan1_fault', 'fan2_fault', 'exh_fault']}
    def event_at(h):
        for (eh, key, val) in events:
            if abs(h - eh) < 1e-6:
                ev[key] = val
    log_n = 0
    for step in range(total + 1):
        t = step * dt
        t_h = (t / 3600.0) % 24.0
        event_at(t / 3600.0)
        r = eng.step(t, dt, ev['fire'], ev['fan1_fault'], ev['fan2_fault'], ev['exh_fault'], t_h, midday_peak)
        log_n += 1
        if log_n >= log_every or step == total:
            rows.append(r)
            log_n = 0
    return rows

# ---------------- 图表 ----------------
COLORS = ['#d62728', '#1f77b4', '#2ca02c', '#ff7f0e', '#9467bd', '#8c564b']
def font(sz):
    for fp in ['C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/simsun.ttc', 'C:/Windows/Fonts/arial.ttf']:
        if os.path.exists(fp):
            return ImageFont.truetype(fp, sz)
    return ImageFont.load_default()

def downsample(xs, n):
    if len(xs) <= n:
        return xs
    step = len(xs) / float(n)
    return [xs[int(i * step)] for i in range(n)]

def draw_chart(panels, filename, title, width=1500, panel_h=330):
    n = len(panels)
    top = 80
    bottom = 46
    height = top + panel_h * n + bottom
    img = Image.new('RGB', (width, height), 'white')
    dr = ImageDraw.Draw(img)
    f_title = font(24)
    f_lab = font(16)
    f_small = font(12)
    dr.text((24, 16), title, fill='#111111', font=f_title)
    margin_l = 78
    margin_r = 30
    plot_w = width - margin_l - margin_r
    tmin = min(panels[0][0]); tmax = max(panels[0][0])
    for pi, (tt, series, hlines, ylab) in enumerate(panels):
        y0 = top + pi * panel_h
        y1 = y0 + panel_h - 30
        dr.text((8, y0 + 6), ylab, fill='#333333', font=f_lab)
        # y 范围
        vmin = None; vmax = None
        for (name, xs, ys, c) in series:
            if not ys: continue
            vmin = min(vmin, min(ys)) if vmin is not None else min(ys)
            vmax = max(vmax, max(ys)) if vmax is not None else max(ys)
        for (lv, lc) in hlines:
            vmin = min(vmin, lv) if vmin is not None else lv
            vmax = max(vmax, lv) if vmax is not None else lv
        if vmax == vmin: vmax = vmin + 1.0
        pad = (vmax - vmin) * 0.12
        vmin -= pad; vmax += pad
        def ymap(v): return y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
        def xmap(t): return margin_l + (t - tmin) / (tmax - tmin) * plot_w if tmax > tmin else margin_l
        # 网格 + y 刻度
        for i in range(5):
            v = vmin + (vmax - vmin) * i / 4.0
            yy = ymap(v)
            dr.line([(margin_l, yy), (width - margin_r, yy)], fill='#e6e6e6', width=1)
            dr.text((margin_l - 60, yy - 8), '{:.1f}'.format(v), fill='#555555', font=f_small)
        # x 刻度 (小时)
        for i in range(9):
            t = tmin + (tmax - tmin) * i / 8.0
            xx = xmap(t)
            dr.text((xx - 22, y1 + 6), '{:.1f}h'.format(t / 3600.0), fill='#555555', font=f_small)
        dr.line([(margin_l, y0), (margin_l, y1), (width - margin_r, y1), (width - margin_r, y0)], fill='#bbbbbb', width=1)
        # 阈值虚线
        for (lv, lc) in hlines:
            yy = ymap(lv)
            dr.line([(margin_l, yy), (width - margin_r, yy)], fill=lc, width=1)
        # 曲线
        si = 0
        for (name, xs, ys, c) in series:
            if not xs: continue
            xd = downsample(xs, 1200); yd = downsample(ys, 1200)
            pts = [(xmap(xd[j]), ymap(yd[j])) for j in range(len(xd))]
            if len(pts) > 1:
                dr.line(pts, fill=(c if isinstance(c, tuple) else to_rgb(c)), width=2)
            si += 1
        # 图例
        lx = margin_l + 8; ly = y0 + 10
        for (name, xs, ys, c) in series:
            dr.rectangle([lx, ly, lx + 14, ly + 14], fill=(c if isinstance(c, tuple) else to_rgb(c)))
            dr.text((lx + 20, ly - 2), name, fill='#111111', font=f_small)
            lx += 20 + dr.textlength(name, font=f_small) + 16
    img.save(filename)
    return filename

def to_rgb(h):
    h = h.lstrip('#');
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

# ---------------- 写 CSV ----------------
def write_csv(rows, name, cols):
    fp = os.path.join(OUT, name)
    with open(fp, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])
    return fp

# ---------------- 场景 ----------------
def scenario_normal():
    rows = run(24.0, 10, [], midday_peak=6.0)
    write_csv(rows, 'scenario_normal.csv', ['t', 't_h', 'occ', 'co2', 'temp', 'freq_cmd', 'fan_running', 'override', 'alarm'])
    tt = [r['t'] for r in rows]
    draw_chart([
        (tt, [('CO2', tt, [r['co2'] for r in rows], '#d62728')], [(800.0, '#bbbbbb'), (1000.0, '#ff9999')], 'CO2 (ppm)'),
        (tt, [('频率给定', tt, [r['freq_cmd'] for r in rows], '#1f77b4'), ('实际频率', tt, [r['f_cur'] for r in rows], '#2ca02c')], [(FREQ_MIN, '#eeeeee'), (FREQ_MAX, '#eeeeee')], '频率 (Hz)'),
        (tt, [('温度', tt, [r['temp'] for r in rows], '#ff7f0e'), ('客流', tt, [r['occ'] for r in rows], '#9467bd')], [(27.0, '#ff9999')], '温度 / 客流'),
    ], os.path.join(OUT, 'scenario_normal.png'), '场景 1：一个完整运营日的按需通风 (CO2 跟踪 800 ppm)')
    return rows

def scenario_step():
    ev = [(1.0, 'none', 0), (1.0, 'none', 0)]
    rows = run(4.0, 2, [(1.0, 'none', False)], midday_peak=0.0, init_engine=None)
    # 用固定高客流持续 1h 后再观察阶跃: 直接在 run 中无法改变排程, 这里用自定义客流重跑
    return scenario_step_custom()

def scenario_step_custom():
    eng = Engine()
    dt = 1.0
    total = int(4.0 * 3600)
    rows = []
    n = 0
    for step in range(total + 1):
        t = step * dt; t_h = (t / 3600.0) % 24.0
        occ = 320.0 if 1.0 <= (t / 3600.0) else 20.0
        g = KPP * occ + G_BASE
        freq_cmd = eng.pi.step(SETPT, eng.co2, KP, TI, dt, True, False, 0.0)
        if eng.temp > TEMP_HIGH: eng.override = True
        elif eng.temp < TEMP_HIGH - TEMP_HYST: eng.override = False
        if eng.override: freq_cmd = FREQ_MAX
        eng.damper.pos = 1.0
        fan1_cmd = True; fan2_cmd = False; exh_cmd = True
        eng.fb1 += (float(fan1_cmd) - eng.fb1) * dt / 2.0
        eng.fb_exh += (1.0 - eng.fb_exh) * dt / 2.0
        fan_running = eng.fb1 > 0.5
        eng.f_cur += (freq_cmd - eng.f_cur) * dt / TAU_F if fan_running else -eng.f_cur * dt / 5.0
        q = Q_BASE + (Q_MAX - Q_BASE) * max(0.0, min(1.0, (eng.f_cur - FREQ_MIN) / (FREQ_MAX - FREQ_MIN)))
        eng.co2 += (g - q * (eng.co2 - C_OUT)) * dt
        t_eq = ambient(t_h, 0.0) + 0.02 * occ - COOL_COEF * (q / Q_MAX)
        eng.temp += (t_eq - eng.temp) * dt / TAU_T
        n += 1
        if n >= 2 or step == total:
            rows.append({'t': t, 'occ': occ, 'co2': eng.co2, 'temp': eng.temp, 'freq_cmd': freq_cmd, 'f_cur': eng.f_cur})
            n = 0
    write_csv(rows, 'scenario_step.csv', ['t', 'occ', 'co2', 'temp', 'freq_cmd', 'f_cur'])
    tt = [r['t'] for r in rows]
    draw_chart([
        (tt, [('CO2', tt, [r['co2'] for r in rows], '#d62728')], [(800.0, '#bbbbbb')], 'CO2 (ppm)'),
        (tt, [('频率给定', tt, [r['freq_cmd'] for r in rows], '#1f77b4'), ('客流', tt, [r['occ'] for r in rows], '#9467bd')], [], '频率 (Hz) / 客流'),
    ], os.path.join(OUT, 'scenario_step.png'), '场景 2：客流阶跃 (CO2 扰动) 的 PI 响应')
    return rows

def scenario_fault():
    rows = run(2.0, 2, [(0.5, 'fan1_fault', True), (1.0, 'fan1_fault', False)], midday_peak=0.0)
    write_csv(rows, 'scenario_fault.csv', ['t', 'fan1', 'fan2', 'freq_cmd', 'fan_running', 'alarm'])
    tt = [r['t'] for r in rows]
    draw_chart([
        (tt, [('1号风机', tt, [r['fan1'] for r in rows], '#1f77b4'), ('2号风机', tt, [r['fan2'] for r in rows], '#2ca02c')], [], '送风机状态'),
        (tt, [('频率给定', tt, [r['freq_cmd'] for r in rows], '#d62728')], [], '频率 (Hz)'),
    ], os.path.join(OUT, 'scenario_fault.png'), '场景 3：1 号送风机故障 -> 自动切到 2 号 (一用一备)')
    return rows

def scenario_fire():
    rows = run(1.0, 1, [(0.3, 'fire', True), (0.6, 'fire', False)], midday_peak=0.0)
    write_csv(rows, 'scenario_fire.csv', ['t', 'fan1', 'fan2', 'exh', 'fan_running', 'alarm'])
    tt = [r['t'] for r in rows]
    draw_chart([
        (tt, [('送风机', tt, [r['fan1'] for r in rows], '#1f77b4'), ('排烟机', tt, [r['exh'] for r in rows], '#d62728')], [], '风机状态'),
        (tt, [('频率给定', tt, [r['freq_cmd'] for r in rows], '#2ca02c')], [], '频率 (Hz)'),
    ], os.path.join(OUT, 'scenario_fire.png'), '场景 4：火灾联锁 (停送风 / 排烟机投入 / 恢复)')
    return rows

def scenario_energy():
    rows = run(24.0, 10, [], midday_peak=6.0)
    # 变频实际能耗 (风机功率正比频率三次方) 相对 50Hz 定频基线
    f_cube_var = [min(FREQ_MAX, max(0.0, r['f_cur'])) ** 3 for r in rows if r['fan_running']]
    base = FREQ_MAX ** 3
    if f_cube_var:
        mean_var = sum(f_cube_var) / len(f_cube_var)
        saving = (1.0 - mean_var / base) * 100.0
    else:
        saving = 0.0
    tt = [r['t'] for r in rows]
    draw_chart([
        (tt, [('变频频率', tt, [r['f_cur'] for r in rows], '#1f77b4'), ('定频基线', tt, [FREQ_MAX] * len(rows), '#bbbbbb')], [], '频率 (Hz)'),
        (tt, [('变频功率 (归一化)', tt, [min(FREQ_MAX, r['f_cur']) ** 3 / base for r in rows], '#d62728'), ('定频基线', tt, [1.0] * len(rows), '#bbbbbb')], [], '功率 (归一化, P∝f^3)'),
    ], os.path.join(OUT, 'scenario_energy.png'), '场景 5：按需通风节能量化 (相对 50Hz 定频, 节能约 {:.1f}%)'.format(saving))
    write_csv(rows, 'scenario_energy.csv', ['t', 't_h', 'occ', 'co2', 'freq_cmd', 'f_cur', 'fan_running'])
    return saving

if __name__ == '__main__':
    print('场景 1 正常运营日 ...', flush=True)
    r1 = scenario_normal()
    print('  最终 CO2={:.1f}ppm  峰值CO2={:.1f}ppm  频率范围 {:.1f}~{:.1f}Hz'.format(r1[-1]['co2'], max(x['co2'] for x in r1), min(x['freq_cmd'] for x in r1), max(x['freq_cmd'] for x in r1)))
    print('场景 2 客流阶跃 ...', flush=True)
    r2 = scenario_step()
    print('  阶跃后频率={:.1f}Hz'.format(r2[-1]['freq_cmd']))
    print('场景 3 故障切换 ...', flush=True)
    scenario_fault()
    print('场景 4 火灾联锁 ...', flush=True)
    scenario_fire()
    print('场景 5 节能对比 ...', flush=True)
    s = scenario_energy()
    print('  节能率 ≈ {:.1f}%'.format(s))
    print('全部结果输出到 ', OUT, flush=True)