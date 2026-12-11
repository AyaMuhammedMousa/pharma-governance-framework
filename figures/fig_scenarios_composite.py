"""Fig 13 (Paper 2): dashboard evidence for the three integrated scenarios, one figure.
(a) Scenario 1, Batch #1 (ibuprofen) full on-chain lifecycle
(b) Scenario 2, sensor replay card (500 readings, 92 labelled anomalies)
(c) Scenario 3, Batch #0 (paracetamol) disposed while still at stage Manufactured
Usage: python3 fig_scenarios_composite.py s1_full_hires.png s2_sensor_replay_cropped.png s3_batch0_disposed.jpg out_prefix
Crop boxes are in pixels of the original screenshots (S1 2550x3300, S3 1600x1088).
"""
import sys
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

s1, s2, s3, out = sys.argv[1:5]
a = Image.open(s1).convert("RGB").crop((533, 545, 1262, 1328))   # Batch Details card, Batch #1
b = Image.open(s2).convert("RGB")                                 # already cropped sensor card
c = Image.open(s3).convert("RGB").crop((0, 258, 782, 1088))       # Batch Details card, Batch #0

panels = [(a, "(a) Scenario 1: normal traceability\n(Batch #1, full on-chain lifecycle)"),
          (b, "(b) Scenario 2: cold-chain sensor replay\n(dataset labels, no live inference)"),
          (c, "(c) Scenario 3: expiry to disposal\n(Batch #0, disposed at stage Manufactured)")]
widths = [p.width / p.height for p, _ in panels]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "savefig.dpi": 300, "savefig.bbox": "tight"})
fig, axes = plt.subplots(1, 3, figsize=(7.4, 3.3), gridspec_kw={"width_ratios": widths})
for ax, (img, title) in zip(axes, panels):
    ax.imshow(img)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#c9c8c4"); s.set_linewidth(0.6)
    ax.set_xlabel(title, fontsize=7.6, color="#0b0b0b", labelpad=5)
fig.tight_layout(w_pad=0.8)
for e in ("png", "pdf"):
    fig.savefig(f"{out}.{e}")
