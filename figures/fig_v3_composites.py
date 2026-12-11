"""Figs 11-12 (Paper 2, v3 revision).
Fig 11: dashboard evidence for the three scenarios on v3: (a) Batch #25 card, (b) sensor replay card, (c) Batch #26 card.
Fig 12: the Role-based Actions card after sign-in as (a) EDA, (b) manufacturer, (c) distributor.
Inputs are crops of full-page screenshots taken on 10 Dec 2026 (index_en.html v3, contract 0x4A11...3FDD).
Usage: python3 fig_v3_composites.py <dir with card_*.png and s2_sensor_replay_cropped.png> out_dir
"""
import sys
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
d, out = sys.argv[1], sys.argv[2]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "savefig.dpi": 600, "savefig.bbox": "tight"})

def frame(ax, img, title):
    ax.imshow(img); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#c9c8c4"); s.set_linewidth(0.6)
    ax.set_xlabel(title, fontsize=7.6, color="#0b0b0b", labelpad=5)

panels = [(Image.open(f"{d}/card_s1.png").convert("RGB"), "(a) Scenario 1: Batch #25, full journey;\nmanufacturer (stages 1–2), distributor (3–4)"),
          (Image.open(f"{d}/s2_sensor_replay_cropped.png").convert("RGB"), "(b) Scenario 2: cold-chain sensor replay\n(dataset labels, no live inference)"),
          (Image.open(f"{d}/card_s3.png").convert("RGB"), "(c) Scenario 3: Batch #26 expired,\ndisposed and recalled")]
w = [p.width / p.height for p, _ in panels]
fig, axes = plt.subplots(1, 3, figsize=(7.4, 3.4), gridspec_kw={"width_ratios": w})
for ax, (img, t) in zip(axes, panels):
    frame(ax, img, t)
fig.tight_layout(w_pad=0.8)
for e in ("png", "pdf"):
    fig.savefig(f"{out}/fig_scenarios_dashboard_v3.{e}")
plt.close(fig)

roles = [("card_role_eda.png", "(a) Signed in as the EDA: approve, declare expiry, quarantine, release, recall"),
         ("card_role_manufacturer.png", "(b) Signed in as the manufacturer: ship, record disposal, attach certificate or disposal evidence"),
         ("card_role_distributor.png", "(c) Signed in as the distributor: receive or deliver")]
imgs = [Image.open(f"{d}/{f}").convert("RGB") for f, _ in roles]
h = [im.height / im.width for im in imgs]
fig, axes = plt.subplots(3, 1, figsize=(6.6, 6.6 * sum(h) + 0.9), gridspec_kw={"height_ratios": h})
for ax, im, (_, t) in zip(axes, imgs, roles):
    frame(ax, im, t)
fig.tight_layout(h_pad=0.6)
for e in ("png", "pdf"):
    fig.savefig(f"{out}/fig_role_views_v3.{e}")
