import pcbnew
from pcbnew import ToMM as M

b = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")

print("=== Footprints in region x[0,22] y[41,53] ===")
for fp in b.GetFootprints():
    p = fp.GetPosition()
    x, y = M(p.x), M(p.y)
    if 0 <= x <= 22 and 41 <= y <= 53:
        print(f"{fp.GetReference():8s} @ ({x:7.3f},{y:7.3f}) rot {fp.GetOrientationDegrees():6.1f}  {fp.GetFPIDAsString()}")

print("\n=== ALL tracks/vias in region x[0,22] y[41,53] ===")
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        p = t.GetPosition()
        x, y = M(p.x), M(p.y)
        if 0 <= x <= 22 and 41 <= y <= 53:
            print(f"VIA {t.GetNetname():14s} @ ({x:7.3f},{y:7.3f}) drill={M(t.GetDrill()):.2f}")
    else:
        s, e = t.GetStart(), t.GetEnd()
        sx, sy, ex, ey = M(s.x), M(s.y), M(e.x), M(e.y)
        if (0 <= sx <= 22 and 41 <= sy <= 53) or (0 <= ex <= 22 and 41 <= ey <= 53):
            print(f"TRK {t.GetNetname():14s} {b.GetLayerName(t.GetLayer()):5s} ({sx:7.3f},{sy:7.3f})->({ex:7.3f},{ey:7.3f}) w={M(t.GetWidth()):.2f}")
