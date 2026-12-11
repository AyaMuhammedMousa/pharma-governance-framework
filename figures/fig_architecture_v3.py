"""Fig 1 (Paper 2): five-layer framework as implemented, with the data flow between components.
Replaces the two separate draft figures (architecture, data flow).
Usage: python3 fig_architecture.py out_prefix
"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

out = sys.argv[1]
plt.rcParams.update({"font.family": "DejaVu Sans", "savefig.dpi": 600, "savefig.bbox": "tight"})
INK, INK2, BLUE, BLUE_L, BAND_A, BAND_B, ORANGE, GREEN = "#0b0b0b", "#52514e", "#2a78d6", "#dceafa", "#f4f3f0", "#ebe9e4", "#eb6834", "#1a8a4a"
FS = 6.0      # box text
FS_S = 5.8    # annotations

fig, ax = plt.subplots(figsize=(7.4, 5.0))
ax.set_xlim(0, 100); ax.set_ylim(3, 70); ax.axis("off")

bands = [("Stakeholder\ninteraction", 56, 68), ("Governance\n(EDA model)", 44, 55),
         ("Blockchain", 31, 43), ("AI", 18, 30), ("IoT and\ndata sources", 5, 17)]
for i, (name, y0, y1) in enumerate(bands):
    ax.add_patch(FancyBboxPatch((0.5, y0), 73.5, y1 - y0, boxstyle="round,pad=0,rounding_size=1.2",
                                fc=BAND_A if i % 2 == 0 else BAND_B, ec="none", zorder=0))
    ax.text(8.3, (y0 + y1) / 2, name, ha="center", va="center", fontsize=7.0, fontweight="bold", color=INK)

def box(x0, x1, y0, y1, text, fc="white", ec=BLUE, bold=False):
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle="round,pad=0,rounding_size=0.8",
                                fc=fc, ec=ec, lw=0.9, zorder=2))
    ax.text((x0 + x1) / 2, (y0 + y1) / 2, text, ha="center", va="center", fontsize=FS, color=INK,
            fontweight="bold" if bold else "normal", zorder=3, linespacing=1.25)

def arrow(p, q, style="-|>", ls="-", color=INK2, lw=0.9):
    ax.annotate("", xy=q, xytext=p, zorder=4,
                arrowprops=dict(arrowstyle=style, color=color, lw=lw, ls=ls, shrinkA=0, shrinkB=0, mutation_scale=8))

def note(x, y, text, color=INK2, **kw):
    ax.text(x, y, text, fontsize=FS_S, color=color, **kw)

# Stakeholder interaction
box(17, 26, 58, 66, "EDA\n(regulator)")
box(27.5, 36.5, 58, 66, "Manu-\nfacturer")
box(38, 47, 58, 66, "Distri-\nbutor")
box(48.5, 57.5, 58, 66, "Pharma-\ncist")
box(59, 72, 58, 66, "Web dashboard\n(role-based\nactions)", fc=BLUE_L, bold=True)

# Governance (EDA model)
box(17, 34, 46, 53, "EDA: approve, revoke;\nexpire, recall and\nquarantine batches")
box(35.5, 53, 46, 53, "Batch's manufacturer:\ncreate, ship, certify,\ndispose, add evidence")
box(54.5, 72, 46, 53, "Distributor: receive;\ndeliver (the one\nholding the batch)")

# Blockchain
box(17, 29, 33, 41, "IPFS (Pinata)\nquality\ncertificates")
box(33, 72, 33, 41, "DrugTraceability smart contract v3 (Sepolia)\nstages with actor, waste status,\nrecall and quarantine, document history")

# AI
box(17, 34, 20, 28, "Excursion\ndetection\n(Random Forest)")
box(36.5, 53.5, 20, 28, "Demand\nforecasting\n(Prophet)")
box(56, 72, 20, 28, "Alternative\nselection\n(ingredient-first)")

# IoT and data sources
box(17, 34, 7, 15, "Cold-chain\nsensor replay\n(vaccine dataset)")
box(36.5, 53.5, 7, 15, "Pharmacy sales\n(8 ATC categories,\ndaily)")
box(56, 72, 7, 15, "Product\ncatalogue\n(104,704 items)")

# Backend
box(79, 97, 22, 41, "Backend\n(Express REST API)\n\nread endpoints;\none token and one\nsigning key per role", fc=BLUE_L)

# Data -> AI (offline)
for x in (25.5, 45, 64):
    arrow((x, 15), (x, 20), ls=(0, (2, 1.5)))
note(35.2, 17.5, "offline", ha="center", va="center", style="italic")
# AI -> backend
arrow((72, 24), (79, 24))
note(75.5, 25.0, "JSON", ha="center", va="bottom")
# Contract <-> backend
arrow((72, 37), (79, 37), style="<|-|>")
note(75.5, 38.0, "RPC", ha="center", va="bottom")
# IPFS <-> contract (hash reference)
arrow((29, 37), (33, 37), style="<|-|>")
# Governance -> contract (role checks)
arrow((28, 46), (38, 41), ls=(0, (1, 1.2)), color=ORANGE)
arrow((44, 46), (48, 41), ls=(0, (1, 1.2)), color=ORANGE)
arrow((63, 46), (60, 41), ls=(0, (1, 1.2)), color=ORANGE)
note(64.5, 43.5, "role checks", color=ORANGE, ha="left", va="center", style="italic")
# Backend -> dashboard
ax.plot([88, 88], [41, 62], color=INK2, lw=0.9, zorder=4)
arrow((88, 62), (72.2, 62))
note(89, 52, "HTTP", ha="left", va="center", rotation=90)

# Live loop (Scenario 4): replayed reading -> live scoring -> alert -> backend -> EDA-signed quarantine
ax.plot([25.5, 25.5], [28, 29.4], color=GREEN, lw=1.1, zorder=5)
ax.plot([25.5, 79], [29.4, 29.4], color=GREEN, lw=1.1, zorder=5)
arrow((78.2, 29.4), (79, 29.4), color=GREEN, lw=1.1)
note(52, 29.8, "live alert (Scenario 4)", color=GREEN, ha="center", va="bottom", style="italic")
ax.plot([79, 83], [12.0, 12.0], color=GREEN, lw=1.1); note(84, 12.0, "live loop (Scen. 4)", va="center")
# Legend
ax.plot([79, 83], [9.5, 9.5], color=INK2, lw=0.9); note(84, 9.5, "data flow", va="center")
ax.plot([79, 83], [7.0, 7.0], color=INK2, lw=0.9, ls=(0, (2, 1.5))); note(84, 7.0, "offline step", va="center")
ax.plot([79, 83], [4.5, 4.5], color=ORANGE, lw=0.9, ls=(0, (1, 1.2))); note(84, 4.5, "enforced role", va="center")

for e in ("png", "pdf"):
    fig.savefig(f"{out}.{e}")
