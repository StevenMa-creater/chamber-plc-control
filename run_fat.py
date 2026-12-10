"""Run all FAT cases, write docs/06_FAT测试验收报告.md and the result figures.

    python run_fat.py
"""
import datetime as dt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sim.controller import State
from sim.harness import Rig
from sim.scenarios import ALL

ROOT = Path(__file__).parent
FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
COLORS = {State.IDLE: "#eeeeee", State.PREPARE: "#fde2b8", State.ROUGHING: "#fbd38d",
          State.CROSSOVER: "#c6f6d5", State.HIGH_VAC: "#bee3f8", State.READY: "#9ae6b4",
          State.VENTING: "#e9d8fd", State.SAFE_STOP: "#feb2b2"}


def _bands(ax, r):
    t, s = r.tr.t, r.tr.state
    start = 0
    for k in range(1, len(s) + 1):
        if k == len(s) or s[k] != s[start]:
            ax.axvspan(t[start], t[k - 1], color=COLORS[State(s[start])], lw=0)
            start = k


def fig_cycle():
    r = Rig()
    r.pump_down_to_ready()
    r.run(120)
    r.pulse("Vent")
    r.run_until(lambda r: r.state == State.IDLE, 400)
    r.run(10)
    fig, (a, b) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    _bands(a, r)
    a.semilogy(r.tr.t, r.tr.p, label="chamber", color="#1a365d", lw=1.8)
    a.semilogy(r.tr.t, r.tr.pf, label="foreline", color="#c05621", lw=1.2, ls="--")
    for y, lab in [(10, "crossover 10 Pa"), (5e-4, "base 5e-4 Pa")]:
        a.axhline(y, color="grey", lw=0.8, ls=":")
        a.text(r.tr.t[0] + 2, y * 1.6, lab, va="bottom", fontsize=8, color="dimgrey")
    a.set_ylabel("pressure [Pa]"); a.set_ylim(1e-5, 3e5); a.legend(loc="upper right", fontsize=8)
    a.set_title("Closed-loop SIL: automatic pump-down -> READY -> vent (state bands = PLC sequence)")
    b.plot(r.tr.t, [x * 100 for x in r.tr.turbo], color="#2f855a")
    b.set_ylabel("turbo speed [%]"); b.set_xlabel("time [s]"); b.set_ylim(-5, 110)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[s]) for s in State if s != State.SAFE_STOP]
    b.legend(handles, [s.name for s in State if s != State.SAFE_STOP], ncol=7, fontsize=6.5,
             loc="lower center", bbox_to_anchor=(0.5, -1.05), frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "cycle.png", dpi=150)
    plt.close(fig)


def fig_fault():
    r = Rig()
    r.pump_down_to_ready()
    r.run(30)
    t_f = r.t
    r.plant.f.dry_silent_stop = True
    r.run(40)
    gv = [d["GV"] for d in r.tr.pos]
    k0 = next(i for i, t in enumerate(r.tr.t) if t >= t_f - 20)
    T = [t - t_f for t in r.tr.t[k0:]]
    fig, a = plt.subplots(figsize=(9, 3.6))
    a.semilogy(T, r.tr.p[k0:], color="#1a365d", lw=1.8, label="chamber")
    a.semilogy(T, r.tr.pf[k0:], color="#c05621", lw=1.2, ls="--", label="foreline")
    a.axhline(500, color="grey", ls=":", lw=0.8); a.text(-19.5, 650, "foreline trip 500 Pa", fontsize=8, va="bottom", color="dimgrey")
    a2 = a.twinx()
    a2.plot(T, [g * 100 for g in gv[k0:]], color="#2f855a", lw=1.2, label="gate valve open %")
    a2.set_ylabel("gate valve [% open]"); a2.set_ylim(-5, 160)
    a.axvline(0, color="red", lw=0.8); a.text(0.6, 2e-2, "dry pump stops\n(no fault signal)", fontsize=8, color="red")
    a.set_xlabel("time from fault [s]"); a.set_ylabel("pressure [Pa]")
    a.set_title("FAT T10: foreline-pressure interlock isolates the turbo, chamber vacuum is kept")
    h1, l1 = a.get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels()
    a.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper right", bbox_to_anchor=(1.0, 0.8))
    fig.tight_layout()
    fig.savefig(FIG / "fault_T10.png", dpi=150)
    plt.close(fig)


def report(results):
    n_ok = sum(r.passed for r in results)
    L = ["# 06 FAT 测试验收报告（软件在环）", "",
         f"- 生成时间：{dt.date.today().isoformat()}（由 `python run_fat.py` 自动生成，勿手改）",
         "- 被测对象：`plc/MAIN.st` 控制逻辑（经 `sim/controller.py` 1:1 镜像执行）",
         "- 测试方法：PLC 扫描周期 100 ms 与腔体真空对象模型（`sim/plant.py`）闭环运行，故障通过对象模型注入",
         f"- **结论：{n_ok}/{len(results)} 项通过**", "",
         "| 编号 | 测试项 | 操作 / 注入 | 验收标准 | 实测结果 | 结论 |",
         "|---|---|---|---|---|---|"]
    for r in results:
        L.append(f"| {r.id} | {r.title} | {r.procedure} | {r.expected} | {r.measured} | {'✅ 通过' if r.passed else '❌ 不通过'} |")
    L += ["", "## 典型曲线", "", "![cycle](figures/cycle.png)", "", "![T10](figures/fault_T10.png)", "",
          "## 说明与局限", "",
          "- 本报告验证的是**控制逻辑**（时序、联锁、报警、失效安全），不是硬件接线；现场 FAT/SAT 还需按 `05_调试作业指导书.md` 做 I/O 点检和实物联调。",
          "- 对象模型为集总参数模型（泵速、放气、阀行程为典型值），用于验证逻辑分支，不用于预测真实抽气时间。",
          "- ST 源码与 Python 镜像的一致性由 `tests/test_st_consistency.py` 自动校验（状态枚举、参数默认值、报警编号、输出点全部赋值）。"]
    (ROOT / "docs" / "06_FAT测试验收报告.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return n_ok


if __name__ == "__main__":
    res = [f() for f in ALL]
    fig_cycle(); fig_fault()
    ok = report(res)
    print(f"FAT: {ok}/{len(res)} passed")
    for r in res:
        print(f"  {r.id} {'PASS' if r.passed else 'FAIL'}  {r.title}: {r.measured}")
