"""Figures 4 and 5: the validity/staleness frontier, and what the governor buys.

Both are single-column so that they set inline without a section break. The tau
values they would otherwise plot are already tabulated in the paper, so each
figure carries only what a table cannot show.

Every value plotted is read from the measured JSON produced by _tau.py and
_governor.py. Nothing is entered by hand.
"""
import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8.5, "legend.fontsize": 6.6,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "grid.linewidth": 0.4,
    "lines.linewidth": 1.2, "savefig.dpi": 400, "savefig.bbox": "tight",
    "axes.grid": True, "grid.color": "#d9d9d6", "axes.edgecolor": "#52514e",
    "axes.facecolor": "white", "figure.facecolor": "white", "legend.frameon": False,
})
C = {"blue": "#2a78d6", "orange": "#eb6834", "aqua": "#1baf7a", "violet": "#4a3aa7",
     "ink": "#0b0b0b", "mute": "#52514e", "red": "#c0392b"}
COL1 = 3.45
HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "figures")

gov = json.load(open(os.path.join(HERE, "governor_results.json")))
R = gov["results"]
ENC = ["sentence", "word", "tone"]
ENC_LABEL = {"sentence": "Sentence", "word": "Word", "tone": "Earcon"}

# ============ Fig. 4 : validity against staleness =========================
fig, ax = plt.subplots(figsize=(COL1, 2.5))
markers = {"sentence": "o", "word": "s", "tone": "^"}
cols = {"sentence": "orange", "word": "violet", "tone": "aqua"}
for e in ENC:
    xs, ys = [], []
    for k, r in R["urgency"]["file"][e]["schedulers"].items():
        if not k.startswith("governor") or r["mean_onset_latency_ms"] is None:
            continue
        xs.append(r["mean_onset_latency_ms"])
        ys.append(r["pct_valid"])
    o = np.argsort(xs)
    ax.plot(np.array(xs)[o], np.array(ys)[o], marker=markers[e], markersize=3.0,
            color=C[cols[e]], label="Governor, " + ENC_LABEL[e].lower())

dep = R["baseline"]["file"]["sentence"]["schedulers"]["fixed"]
ax.plot([dep["mean_onset_latency_ms"]], [dep["pct_valid"]], marker="*",
        markersize=11, color=C["red"], linestyle="none", label="Deployed system")
ax.annotate("deployed: %.1f%%" % dep["pct_valid"],
            xy=(dep["mean_onset_latency_ms"], dep["pct_valid"]),
            xytext=(14, 10), textcoords="offset points", fontsize=6.2, color=C["red"],
            arrowprops=dict(arrowstyle="->", color=C["red"], lw=0.7))

best = R["urgency"]["file"]["tone"]["schedulers"]["governor_alpha_0.00"]
ax.annotate("%.1f%% at %.0f ms" % (best["pct_valid"], best["mean_onset_latency_ms"]),
            xy=(best["mean_onset_latency_ms"], best["pct_valid"]),
            xytext=(16, -14), textcoords="offset points", fontsize=6.2, color=C["aqua"],
            arrowprops=dict(arrowstyle="->", color=C["aqua"], lw=0.7))
ax.set_xlabel("Mean onset latency (ms)")
ax.set_ylabel("Valid utterances (%)")
ax.set_ylim(-5, 105)
ax.legend(loc="upper right", handlelength=1.6, labelspacing=0.3)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "fig4_validity.png"))
plt.close(fig)
print("wrote fig4_validity.png")

# ============ Fig. 5 : encoding x scheduler ===============================
fig, ax = plt.subplots(figsize=(COL1, 2.3))
sch = [("none", "No scheduler"), ("fixed", "Fixed stabiliser"),
       ("governor_alpha_0.00", r"Governor $\alpha$=0"),
       ("governor_alpha_0.75", r"Governor $\alpha$=0.75")]
x = np.arange(len(ENC))
w = 0.2
bcols = [C["mute"], C["orange"], C["blue"], C["aqua"]]
for i, (key, lab) in enumerate(sch):
    vals = [R["urgency"]["file"][e]["schedulers"][key]["pct_valid"] for e in ENC]
    off = (i - 1.5) * w
    ax.bar(x + off, vals, w, color=bcols[i], edgecolor="white", linewidth=0.7, label=lab)
    for xx, v in zip(x + off, vals):
        if v > 2:
            ax.text(xx, v + 1.6, "%.0f" % v, ha="center", fontsize=5.6, color=C["ink"])
ax.set_xticks(x)
ax.set_xticklabels([ENC_LABEL[e] for e in ENC])
ax.set_ylabel("Valid utterances (%)")
ax.set_ylim(0, 112)
ax.legend(loc="upper left", ncol=2, columnspacing=0.7, handlelength=1.1,
          labelspacing=0.25)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "fig5_scheduler.png"))
plt.close(fig)
print("wrote fig5_scheduler.png")
