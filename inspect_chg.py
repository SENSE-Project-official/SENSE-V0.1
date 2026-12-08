import pcbnew
from pcbnew import ToMM as M

b = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")

def pads_of(ref):
    for fp in b.GetFootprints():
        if fp.GetReference() == ref:
            print(f"{ref} @ ({M(fp.GetPosition().x):.3f},{M(fp.GetPosition().y):.3f}) rot {fp.GetOrientationDegrees()}")
            for p in fp.Pads():
                print(f"   pad {p.GetNumber()} net={p.GetNetname()!r} @ ({M(p.GetPosition().x):.3f},{M(p.GetPosition().y):.3f})")
            return fp
    print(f"{ref} NOT FOUND")
    return None

for ref in ("U_CHG", "R_CHG", "R_FULL", "R_PROG", "D_CHG", "D_FULL", "C_VDD"):
    pads_of(ref)

print("\n=== CHRG_STAT tracks ===")
for t in b.GetTracks():
    if t.GetNetname() == "CHRG_STAT":
        cls = t.GetClass()
        if cls == "PCB_VIA":
            print(f"VIA @ ({M(t.GetPosition().x):.3f},{M(t.GetPosition().y):.3f}) d={M(t.GetWidth()):.2f}")
        else:
            s, e = t.GetStart(), t.GetEnd()
            print(f"TRK {b.GetLayerName(t.GetLayer())} ({M(s.x):.3f},{M(s.y):.3f})->({M(e.x):.3f},{M(e.y):.3f}) w={M(t.GetWidth()):.2f}")

print("\n=== +5V tracks/vias ===")
for t in b.GetTracks():
    if t.GetNetname() == "+5V":
        cls = t.GetClass()
        if cls == "PCB_VIA":
            print(f"VIA @ ({M(t.GetPosition().x):.3f},{M(t.GetPosition().y):.3f})")
        else:
            s, e = t.GetStart(), t.GetEnd()
            print(f"TRK {b.GetLayerName(t.GetLayer())} ({M(s.x):.3f},{M(s.y):.3f})->({M(e.x):.3f},{M(e.y):.3f}) w={M(t.GetWidth()):.2f}")

print("\n=== zones ===")
for z in b.Zones():
    lays = [b.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    print(f"zone net={z.GetNetname()!r} layers={lays} prio={z.GetAssignedPriority()} bbox=({M(z.GetBoundingBox().GetLeft()):.1f},{M(z.GetBoundingBox().GetTop()):.1f})-({M(z.GetBoundingBox().GetRight()):.1f},{M(z.GetBoundingBox().GetBottom()):.1f})")

print("\n=== GND tracks near charger cluster (x<20,y 42..52) ===")
for t in b.GetTracks():
    if t.GetNetname() == "GND" and t.GetClass() != "PCB_VIA":
        s, e = t.GetStart(), t.GetEnd()
        if min(M(s.x), M(e.x)) < 20 and 42 < (M(s.y) + M(e.y)) / 2 < 52:
            print(f"TRK {b.GetLayerName(t.GetLayer())} ({M(s.x):.3f},{M(s.y):.3f})->({M(e.x):.3f},{M(e.y):.3f}) w={M(t.GetWidth()):.2f}")
