"""Paper 2 – Governance Enforcement Index (revision, Dec 2026).
The 14-item matrix used to assess v2 (before v3 was designed) is split into single operations: G1 and G14 each held
several, and quarantine and release are separate operations. The split was made after v3 was built, without changing
any intended actor, and is applied to v2 and v3 alike. The two operations open to everyone by design are reported
separately instead of entering the index. Distributor approval and revocation (new in v3) form a sensitivity variant.
  GEI   = enforced restricted operations / all restricted operations
  GEI_w = same, with a partial operation counted as 0.5 (sensitivity check)
  GEG   = 1 - GEI (the enforcement gap)
Status codes: E enforced, P partial, D design only, N not implemented, O open by design (available).
Usage: python3 -I gei.py <out.json>
"""
import sys, json

OPS = [  # id, operation, intended actor, v2, v3, source item in the 14-item matrix
    ("R1", "Approve a manufacturer", "EDA", "E", "E", "G1"),
    ("R2", "Revoke a manufacturer", "EDA", "N", "E", "G1"),
    ("R3", "Create a batch", "Approved manufacturer", "E", "E", "G2"),
    ("R4", "Approve a batch", "EDA", "E", "E", "G3"),
    ("R5", "Ship (Manufactured to Shipped)", "Batch's manufacturer", "D", "E", "G4"),
    ("R6", "Receive (Shipped to Received)", "Approved distributor", "D", "E", "G5"),
    ("R7", "Deliver (Received to Delivered)", "Distributor holding the batch", "D", "E", "G6"),
    ("R8", "Attach a certificate hash", "Batch's manufacturer", "D", "E", "G7"),
    ("R9", "Declare a batch expired", "EDA", "E", "E", "G9"),
    ("R10", "Record disposal", "Licensed operator (batch's manufacturer)", "P", "E", "G10"),
    ("R11", "Role-scoped dashboard views", "Each stakeholder", "D", "P", "G12"),
    ("R12", "Trigger state-changing API calls", "The role that owns the operation", "P", "E", "G13"),
    ("R13", "Recall a batch", "EDA", "N", "E", "G14"),
    ("R14", "Quarantine a batch", "EDA", "N", "E", "G14"),
    ("R15", "Release a batch from quarantine", "EDA", "N", "E", "G14"),
    ("R16", "Attach disposal evidence", "Batch's manufacturer, after disposal, once", "N", "E", "G14"),
]
# Sensitivity list: operations added with the distributor role in v3, outside the original 14-item matrix
EXTRA = [
    ("X1", "Approve a distributor", "EDA", "N", "E", "new in v3"),
    ("X2", "Revoke a distributor", "EDA", "N", "E", "new in v3"),
]
OPEN = [  # open by design: reported as available or not, outside the index
    ("O1", "Verify a document against its hash", "Anyone", "N", "O", "G8"),
    ("O2", "Read batch data, history, waste status and hash", "Anyone", "O", "O", "G11"),
]

def index(col, ops=None):
    s = [op[col] for op in (ops or OPS)]
    n = len(s); e = s.count("E"); p = s.count("P")
    return {"restricted_operations": n, "enforced": e, "partial": p, "design_only": s.count("D"),
            "not_implemented": s.count("N"), "GEI": round(e / n, 3), "GEI_weighted": round((e + 0.5 * p) / n, 3),
            "GEG": round(1 - e / n, 3)}

out = {"definition": __doc__.split("Usage")[0].strip(),
       "operations": [dict(zip(["id", "operation", "intended_actor", "v2", "v3", "matrix_item"], op)) for op in OPS],
       "open_by_design": [dict(zip(["id", "operation", "intended_actor", "v2", "v3", "matrix_item"], op)) for op in OPEN],
       "v2": index(3), "v3": index(4),
       "extended_with_distributor_operations": {"v2": index(3, OPS + EXTRA), "v3": index(4, OPS + EXTRA)},
       "v2_wrong_party_tests": "v2_wrong_party.test.js: R1, R3, R4, R9 reject every wrong party; R5-R8 accept an outsider; R10 accepts another approved manufacturer",
       "open_available": {"v2": sum(op[3] == "O" for op in OPEN), "v3": sum(op[4] == "O" for op in OPEN), "of": len(OPEN)}}
json.dump(out, open(sys.argv[1], "w"), indent=2)
for v in ("v2", "v3"):
    print(v, out[v]); print("  extended", out["extended_with_distributor_operations"][v])
print("open by design available:", out["open_available"])
