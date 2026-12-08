import pcbnew
from pcbnew import ToMM as M

b = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")

rows = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    if ref.startswith("MH"):  # mounting holes: no BOM
        continue
    attr = fp.GetAttributes()
    smd = bool(attr & pcbnew.FP_SMD)
    tht = bool(attr & pcbnew.FP_THROUGH_HOLE)
    kind = "SMD" if smd else ("THT" if tht else "OTHER")
    p = fp.GetPosition()
    rows.append((
        ref,
        fp.GetValue(),
        fp.GetFPIDAsString().split(":")[-1],
        kind,
        b.GetLayerName(fp.GetLayer()),
        M(p.x), M(p.y),
        fp.GetOrientationDegrees(),
    ))

def refkey(r):
    s = r[0]
    i = 0
    while i < len(s) and not s[i].isdigit():
        i += 1
    return (s[:i], int(s[i:]) if s[i:] else 0)

rows.sort(key=refkey)
print(f"{'Ref':10s} {'Value':28s} {'Footprint':38s} {'Kind':5s} {'Layer':5s} {'X':>8s} {'Y':>8s} {'Rot':>6s}")
for r in rows:
    print(f"{r[0]:10s} {r[1]:28s} {r[2]:38s} {r[3]:5s} {r[4]:5s} {r[5]:8.3f} {r[6]:8.3f} {r[7]:6.1f}")
print(f"\nTotal: {len(rows)} componenti")
