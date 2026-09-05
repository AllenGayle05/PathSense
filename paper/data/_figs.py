import json, csv, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np

plt.rcParams.update({
    "font.family":"serif","font.serif":["Times New Roman","DejaVu Serif"],
    "font.size":8,"axes.labelsize":8,"axes.titlesize":8.5,"legend.fontsize":7,
    "xtick.labelsize":7,"ytick.labelsize":7,"axes.linewidth":0.6,
    "xtick.major.width":0.6,"ytick.major.width":0.6,"grid.linewidth":0.4,
    "lines.linewidth":1.2,"savefig.dpi":400,"savefig.bbox":"tight",
    "axes.grid":True,"grid.color":"#d9d9d6","axes.edgecolor":"#52514e",
    "axes.facecolor":"white","figure.facecolor":"white","legend.frameon":False,
})
C = {"blue":"#2a78d6","orange":"#eb6834","aqua":"#1baf7a","violet":"#4a3aa7",
     "ink":"#0b0b0b","mute":"#52514e"}
COL1, COL2 = 3.5, 7.16   # IEEEtran single / double column width (inches)
FIG = "paper/figures/"

# ---------------- Fig. 2 : training convergence (real 50-epoch history) --------
H = list(csv.DictReader(open("paper/data/training_history.csv")))
ep = [int(r["epoch"]) for r in H]
series = [("mAP@0.5","metrics/mAP50(B)",C["blue"],"-","o"),
          ("Precision","metrics/precision(B)",C["orange"],"--","s"),
          ("Recall","metrics/recall(B)",C["aqua"],"-.","^"),
          ("mAP@0.5:0.95","metrics/mAP50-95(B)",C["violet"],(0,(1,1)),"D")]
fig, ax = plt.subplots(figsize=(COL1, 2.35))
for lab, key, col, ls, mk in series:
    y = [float(r[key]) for r in H]
    ax.plot(ep, y, color=col, ls=ls, marker=mk, markersize=2.4,
            markevery=6, label=lab, clip_on=False)
    dy = {"Recall": 4.6, "mAP@0.5": -4.6}.get(lab, -1.2)
    ax.annotate(f"{y[-1]:.3f}", xy=(ep[-1], y[-1]), xytext=(2.5, dy),
                textcoords="offset points", fontsize=6.2, color=col, va="center")
ax.axvline(40, color=C["mute"], lw=0.5, ls=":")
ax.text(40.4, 0.035, "mosaic off\n(last 10 ep.)", fontsize=5.8, color=C["mute"], va="bottom")
ax.set_xlabel("Training epoch"); ax.set_ylabel("Metric value")
ax.set_xlim(1, 56); ax.set_ylim(0, 0.62)
ax.legend(loc="upper left", ncol=2, columnspacing=1.0, handlelength=2.0)
for s in ("top","right"): ax.spines[s].set_visible(False)
fig.savefig(FIG+"fig2_convergence.png"); plt.close(fig)

# ---------------- Fig. 3 : latency breakdown + resolution sweep ---------------
B = json.load(open("paper/data/benchmark_results.json"))
S = json.load(open("paper/data/resolution_sweep.json"))["sweep"]
R = json.load(open("paper/data/repeatability_640.json"))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL2, 2.25))

st = ["Pre-\nprocess","Inference","Post-\nprocess"]
vals = [B["latency_ms"]["preprocess"]["mean"], B["latency_ms"]["inference"]["mean"],
        B["latency_ms"]["postprocess"]["mean"]]
bars = a1.bar(st, vals, color=[C["aqua"], C["blue"], C["orange"]], width=0.6,
              edgecolor="white", linewidth=1.0)
for b, v in zip(bars, vals):
    a1.text(b.get_x()+b.get_width()/2, v+1.0, f"{v:.2f} ms",
            ha="center", fontsize=6.8, color=C["ink"])
a1.set_ylabel("Mean latency per frame (ms)"); a1.set_ylim(0, 58)
a1.set_title("(a) Stage cost, 1280×720 @ imgsz 640", fontsize=7.6, pad=4)
a1.text(0.02, 0.94, f"end-to-end {B['latency_ms']['end_to_end_per_frame']['mean']:.1f} ms"
        f"  ·  {B['throughput_fps']['every_frame']:.1f} FPS", transform=a1.transAxes,
        fontsize=6.6, color=C["mute"], ha="left")
for s in ("top","right"): a1.spines[s].set_visible(False)

x = [r["imgsz"] for r in S]; y = [r["mean_ms"] for r in S]
a2.plot(x, y, color=C["blue"], marker="o", markersize=3.4, label="Mean latency")
for xi, yi in zip(x, y):
    a2.annotate(f"{yi:.1f}", (xi, yi), xytext=(0, 5), textcoords="offset points",
                ha="center", fontsize=6.2, color=C["blue"])
a2.errorbar([640], [R["across_trial_mean_ms"]],
            yerr=[[R["across_trial_mean_ms"]-R["min_ms"]],[R["max_ms"]-R["across_trial_mean_ms"]]],
            fmt="s", color=C["orange"], markersize=3.4, capsize=2.5, elinewidth=0.9,
            label="Run-to-run range (n=3)")
a2.axhline(110, color=C["mute"], ls="--", lw=0.7)
a2.text(322, 113, "client frame budget 110 ms", fontsize=6.2, color=C["mute"])
a2.set_xlabel("Inference resolution (px)"); a2.set_ylabel("Latency (ms)")
a2.set_xticks(x); a2.set_ylim(0, 128); a2.legend(loc="center right")
a2.set_title("(b) Latency vs. resolution", fontsize=7.6, pad=4)
for s in ("top","right"): a2.spines[s].set_visible(False)
fig.savefig(FIG+"fig3_latency.png"); plt.close(fig)

# ---------------- Fig. 4 : the timescale mismatch (headline finding) ----------
A = json.load(open("paper/data/ablation_results.json"))
ST = json.load(open("paper/data/audio_and_stability.json"))["guidance_stability"]
AS = json.load(open("paper/data/audio_session_forensics.json"))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL2, 2.3),
                             gridspec_kw={"width_ratios":[1.25,1]})

labels = ["Detector inference\n(imgsz 640)","Client frame\ninterval",
          "Guidance command\nlifetime (mean)","Interval between\nspoken alerts (mean)",
          "Spoken utterance\nduration (mean)"]
vv = [B["latency_ms"]["inference"]["mean"], 110.0,
      ST["mean_run_duration_ms_at_25fps"], AS["gap_ms"]["mean"], 1599.9]
cols = [C["blue"], C["blue"], C["aqua"], C["orange"], C["orange"]]
ypos = np.arange(len(vv))[::-1]
a1.barh(ypos, vv, color=cols, height=0.58, edgecolor="white", linewidth=1.0)
for yp, v in zip(ypos, vv):
    a1.text(v*1.10, yp, f"{v:,.0f} ms", va="center", fontsize=6.8, color=C["ink"])
a1.set_yticks(ypos); a1.set_yticklabels(labels, fontsize=6.6)
a1.set_xscale("log"); a1.set_xlim(10, 12000)
a1.set_xlabel("Duration (ms, log scale)")
a1.set_title("(a) Perception is fast; speech is not", fontsize=7.6, pad=4)
a1.grid(axis="y", visible=False)
for s in ("top","right","left"): a1.spines[s].set_visible(False)
# ratio bracket between "command lifetime" (idx 2) and "utterance" (idx 4)
y_lo, y_hi = ypos[2], ypos[4]
a1.annotate("", xy=(2600, y_hi), xytext=(2600, y_lo),
            arrowprops=dict(arrowstyle="<->", color=C["mute"], lw=0.8))
a1.text(3000, (y_lo+y_hi)/2, "9.3× longer", fontsize=6.6,
        color=C["mute"], ha="left", va="center")

names = ["None","+ de-dup.","+ hold"]
ev = [r["events_per_second"] for r in A["ablation"]]
pc = [r["pct_completed"] for r in A["ablation"]]
xb = np.arange(3)
b1 = a2.bar(xb, ev, width=0.55, color=C["orange"], edgecolor="white", linewidth=1.0)
for b, v, p in zip(b1, ev, pc):
    a2.text(b.get_x()+b.get_width()/2, v+0.22, f"{v:.2f}/s",
            ha="center", fontsize=6.8, color=C["ink"])
    a2.text(b.get_x()+b.get_width()/2, 0.22, f"{p:.1f}%\ncomplete",
            ha="center", fontsize=6.2, color="white")
a2.axhline(AS["alerts_per_s"], color=C["violet"], ls="--", lw=0.9)
a2.text(-0.32, AS['alerts_per_s']+0.95, f"logged live session: {AS['alerts_per_s']:.2f} alerts/s",
        fontsize=6.3, color=C["violet"], ha="left")
a2.set_xticks(xb); a2.set_xticklabels(names, fontsize=7)
a2.set_ylabel("Speech events per second"); a2.set_ylim(0, 10.4)
a2.set_xlabel("Stabiliser stage")
a2.set_title("(b) Stabiliser cuts rate 3.5×, not enough", fontsize=7.6, pad=4)
for s in ("top","right"): a2.spines[s].set_visible(False)
fig.savefig(FIG+"fig4_timescale.png"); plt.close(fig)
print("figures written: fig2_convergence.png fig3_latency.png fig4_timescale.png")
