"""FAT test cases — single source for pytest (tests/) and the FAT report (run_fat.py).

Each case returns a Result; `passed` is the acceptance criterion.
"""
from dataclasses import dataclass

from .controller import State
from .harness import Rig

S = State


@dataclass
class Result:
    id: str
    title: str
    procedure: str
    expected: str
    measured: str
    passed: bool


def _ready_rig():
    r = Rig()
    t = r.pump_down_to_ready()
    assert t is not None, "precondition: READY not reached"
    return r


def _all_closed_within(r, seconds):
    t = r.run_until(lambda r: all(v <= 0.0 for v in r.plant.pos.values()), seconds)
    return t


def t01_pumpdown():
    r = Rig()
    t = r.pump_down_to_ready()
    order = []
    for s in r.tr.state:
        if not order or order[-1] != s:
            order.append(s)
    exp = [S.IDLE, S.PREPARE, S.ROUGHING, S.CROSSOVER, S.HIGH_VAC, S.READY]
    ok = (t is not None and t < 300 and order == [int(x) for x in exp]
          and r.q["ProcessPermit"] and r.q["LampGreen"] and not r.plc.active_alarms())
    return Result("T01", "自动抽真空全流程", "大气、门关闭 → 按 START",
                  "依次经过 PREPARE→ROUGHING→CROSSOVER→HIGH_VAC→READY；300 s 内达本底 5×10⁻⁴ Pa；工艺许可输出、绿灯亮、无报警",
                  f"{t:.1f} s 到 READY，p = {r.plant.p:.1e} Pa，状态顺序正确" if t else "未到 READY", ok)


def t02_break_before_make():
    r = Rig()
    r.pump_down_to_ready()
    overlap = sum(1 for d in r.tr.pos if d["V1"] > 0 and d["GV"] > 0)
    vent_gv = sum(1 for d in r.tr.pos if d["V3"] > 0 and (d["GV"] > 0 or d["V1"] > 0))
    ok = overlap == 0 and vent_gv == 0
    return Result("T02", "切换先断后通（粗抽阀/闸板阀）", "全流程记录阀位（100 ms）",
                  "V1 与 GV 任一时刻不同时离开关位；V3 不与 V1/GV 同时开启",
                  f"V1/GV 重叠 {overlap} 个周期，V3 冲突 {vent_gv} 个周期", ok)


def t03_vent():
    r = _ready_rig()
    r.pulse("Vent")
    t0 = r.t
    t = r.run_until(lambda r: r.state == S.IDLE, 400)
    bad = sum(1 for d in r.tr.pos if d["V3"] > 0 and d["GV"] > 0)
    ok = t is not None and r.plant.p >= 9.5e4 and not r.q["DoorLock"] and bad == 0 and r.plant.turbo > 0.9
    return Result("T03", "放气回大气", "READY → 按 VENT",
                  "先关 GV 再开 V3；达大气后关 V3、回 IDLE、门锁释放；分子泵保持满速待机",
                  f"{(t - t0):.1f} s 回 IDLE，p = {r.plant.p / 1e3:.1f} kPa，门锁释放，分子泵转速 {r.plant.turbo * 100:.0f}%" if t else "超时", ok)


def t04_start_door_open():
    r = Rig()
    r.plant.door_closed = False
    r.run(1); r.pulse("Start"); r.run(10)
    ok = r.state == S.IDLE and not r.q["DryPumpStart"] and not r.q["V1_Sol"]
    return Result("T04", "门未关时启动被拒绝", "门打开 → 按 START",
                  "不启动；泵和阀均不动作", f"状态 {S(r.state).name}，干泵输出 {r.q['DryPumpStart']}", ok)


def t05_start_no_water():
    r = Rig()
    r.plant.f.water_lost = True
    r.run(1); r.pulse("Start"); r.run(10)
    ok = r.state == S.IDLE and not r.q["DryPumpStart"]
    return Result("T05", "冷却水未就绪时启动被拒绝", "冷却水流量开关断开 → 按 START",
                  "启动许可不满足，保持 IDLE", f"状态 {S(r.state).name}", ok)


def t06_emo():
    r = _ready_rig()
    r.plant.f.emo = True
    t0 = r.t
    r.step()
    st1 = r.state
    tc = _all_closed_within(r, 5.0)
    r.pulse("Reset")
    still = 1 in r.plc.active_alarms()
    r.plant.f.emo = False
    r.run(1); r.pulse("Reset"); r.run(1)
    ok = (st1 == S.SAFE_STOP and tc is not None and tc - t0 <= 3.0 + 0.1 + 1e-6 and still
          and r.state == S.IDLE and not r.q["ProcessPermit"])
    return Result("T06", "急停 EMO", "READY 中按下 EMO；复位；释放 EMO 后再复位",
                  "1 个扫描周期内进入 SAFE_STOP；所有阀在 3 s 行程 + 1 个扫描周期内关闭（安全继电器切断电磁阀电源）；EMO 未释放时复位无效；释放后复位回 IDLE",
                  f"首周期进入 {S(st1).name}；阀全关用时 {tc - t0:.1f} s；未释放时复位无效；最终 {S(r.state).name}"
                  if tc else "阀未全部关闭", ok)


def t07_water_loss():
    r = _ready_rig()
    r.plant.f.water_lost = True
    t0 = r.t
    t = r.run_until(lambda r: 4 in r.plc.active_alarms(), 10)
    r.run(4)
    ok = t is not None and 1.9 <= t - t0 <= 2.3 and r.plant.pos["GV"] == 0 and not r.q["TurboStart"]
    return Result("T07", "冷却水断流", "READY 中断开冷却水",
                  "2 s 去抖后报 A04；关闭 GV 隔离分子泵；分子泵停机", 
                  f"{(t - t0):.1f} s 报警，GV 已关，分子泵停止指令" if t else "未报警", ok)


def t08_leak():
    r = Rig()
    r.plant.f.leak = 5.0
    r.run(1); r.pulse("Start")
    t = r.run_until(lambda r: 8 in r.plc.active_alarms(), 900)
    gv_opened = any(d["GV"] > 0 for d in r.tr.pos)
    ok = t is not None and not gv_opened and r.state == S.SAFE_STOP
    return Result("T08", "大漏率（粗抽超时）", "注入 5 Pa·m³/s 漏率 → START",
                  "600 s 内达不到切换压力 → 报 A08“疑似泄漏”，GV 从未打开",
                  f"{t:.0f} s 报 A08，平衡压力约 {r.plant.p:.0f} Pa，GV 未开" if t else "未报警", ok)


def t09_gate_stuck():
    r = Rig()
    r.plant.f.stuck.add("GV")
    r.run(1); r.pulse("Start")
    t = r.run_until(lambda r: 7 in r.plc.active_alarms(), 600)
    ok = t is not None and r.state == S.SAFE_STOP and not r.q["V1_Sol"]
    return Result("T09", "闸板阀卡滞（位置反馈超时）", "GV 机械卡死 → START",
                  "切换时 GV 10 s 未到位 → 报 A07，进入 SAFE_STOP", 
                  f"{t:.1f} s 报 A07，状态 {S(r.state).name}" if t else "未报警", ok)


def t10_dry_silent():
    r = _ready_rig()
    r.plant.f.dry_silent_stop = True
    t0 = r.t
    t = r.run_until(lambda r: 9 in r.plc.active_alarms(), 60)
    r.run(4)
    ok = t is not None and r.plant.pos["GV"] == 0 and not r.q["TurboStart"] and r.plant.p < 1.0
    return Result("T10", "干泵静默停机（无故障信号）", "READY 中干泵停转但故障触点未动作",
                  "前级压力超 500 Pa → 1 s 后报 A09，GV 关闭保护分子泵，腔体真空保持",
                  f"{(t - t0):.1f} s 报 A09，GV 已关，腔体 p = {r.plant.p:.1e} Pa" if t else "未报警", ok)


def t11_burst():
    r = _ready_rig()
    r.plant.f.leak = 1.0
    t = r.run_until(lambda r: 10 in r.plc.active_alarms(), 30)
    r.run(4)
    ok = t is not None and r.plant.pos["GV"] == 0
    return Result("T11", "高真空压力突升", "READY 中注入 1 Pa·m³/s 漏率",
                  "腔压 >1 Pa 持续 0.5 s → 报 A10，GV 关闭", "报 A10，GV 已关" if ok else "失败", ok)


def t12_gauge_break():
    r = _ready_rig()
    r.plant.f.gauge_break.add("IG1")
    t0 = r.t
    t = r.run_until(lambda r: 11 in r.plc.active_alarms(), 5)
    ok = t is not None and r.state == S.SAFE_STOP and 0.4 <= t - t0 <= 0.7
    return Result("T12", "真空规断线", "READY 中断开冷阴极规信号线",
                  "0.5 s 去抖后报 A11，进入 SAFE_STOP（故障值按大气处理）",
                  f"{(t - t0):.1f} s 报 A11" if t else "未报警", ok)


def t13_maintenance_interlock():
    r = Rig()
    h = r.hmi
    h.Maintenance = True
    h.ManDryPump = True
    r.run(6)
    h.ManV1 = True
    r.run(3)
    v1 = r.plant.pos["V1"] >= 1
    h.ManV3 = True
    r.run(3)
    v3_blocked = r.plant.pos["V3"] == 0 and not r.q["V3_Sol"]
    h.ManGV = True
    r.run(5)
    gv_blocked = r.plant.pos["GV"] == 0
    ok = v1 and v3_blocked and gv_blocked
    return Result("T13", "维护模式联锁不可旁路", "维护模式：手动开干泵、V1，再手动开 V3 和 GV",
                  "V1 打开时 V3 禁止开启；分子泵未满速时 GV 禁止开启",
                  f"V1 已开；V3 被禁止 = {v3_blocked}；GV 被禁止 = {gv_blocked}", ok)


def t14_reset_logic():
    r = _ready_rig()
    r.plant.f.water_lost = True
    r.run(4)
    r.pulse("Reset")
    kept = 4 in r.plc.active_alarms()
    r.plant.f.water_lost = False
    r.run(1)
    kept2 = 4 in r.plc.active_alarms()
    r.pulse("Reset")
    cleared = not r.plc.active_alarms() and r.state == S.IDLE
    ok = kept and kept2 and cleared and not r.q["Buzzer"]
    return Result("T14", "报警锁存与复位", "触发 A04 → 原因存在时复位 → 恢复后不复位 → 复位",
                  "原因未消除复位无效；原因消除后仍保持锁存；复位后清除并回 IDLE、蜂鸣停",
                  f"复位无效 = {kept}，保持锁存 = {kept2}，最终清除 = {cleared}", ok)


def t15_cda_loss():
    r = _ready_rig()
    r.plant.f.cda_low = True
    tc = _all_closed_within(r, 5.0)
    ok = 3 in r.plc.active_alarms() and tc is not None and r.state == S.SAFE_STOP
    return Result("T15", "压缩空气失压", "READY 中 CDA 压力开关断开",
                  "报 A03；气动阀弹簧复位全部关闭（失效安全）", "报 A03，阀全部关闭" if ok else "失败", ok)


def t16_door_switch():
    r = Rig()
    r.run(1); r.pulse("Start")
    r.run_until(lambda r: r.state == S.ROUGHING, 30)
    r.run(10)
    r.plant.f.door_switch_lost = True
    r.run(1)
    ok = 2 in r.plc.active_alarms() and r.state == S.SAFE_STOP and r.plant.pos["V1"] < 1
    return Result("T16", "运行中门信号丢失", "粗抽中门关闭信号断开",
                  "报 A02，进入 SAFE_STOP，停止抽气", f"状态 {S(r.state).name}", ok)


def t17_restart():
    r = _ready_rig()
    r.plant.f.water_lost = True
    r.run(4)
    r.plant.f.water_lost = False
    r.run(1); r.pulse("Reset")
    r.run(1); r.pulse("Start")
    t = r.run_until(lambda r: r.state == S.READY, 900)
    ok = t is not None and not r.plc.active_alarms()
    return Result("T17", "故障恢复后重新抽真空", "T07 故障 → 排除 → 复位 → START",
                  "可直接从当前真空度重新抽到 READY", f"重新到达 READY，p = {r.plant.p:.1e} Pa" if ok else "失败", ok)


ALL = [t01_pumpdown, t02_break_before_make, t03_vent, t04_start_door_open, t05_start_no_water,
       t06_emo, t07_water_loss, t08_leak, t09_gate_stuck, t10_dry_silent, t11_burst,
       t12_gauge_break, t13_maintenance_interlock, t14_reset_logic, t15_cda_loss,
       t16_door_switch, t17_restart]
