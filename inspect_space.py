import pcbnew, math
B = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")
def mm(v): return round(pcbnew.ToMM(v), 2)

# Board edge bbox
bbox = B.GetBoardEdgesBoundingBox()
print("EDGE bbox: x[%.2f,%.2f] y[%.2f,%.2f]" % (mm(bbox.GetLeft()), mm(bbox.GetRight()), mm(bbox.GetTop()), mm(bbox.GetBottom())))

# Footprint positions + bboxes
print("\n--- FOOTPRINTS ---")
fps = []
for fp in B.GetFootprints():
    bb = fp.GetBoundingBox(False, False)
    fps.append((fp.GetReference(), mm(fp.GetX()), mm(fp.GetY()), mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
for r, x, y, l, rr, t, b in sorted(fps, key=lambda a: (a[2], a[1])):
    print("%-10s pos(%6.2f,%6.2f) bbox x[%6.2f,%6.2f] y[%6.2f,%6.2f]" % (r, x, y, l, rr, t, b))

# Tracks attached near SW_PWR pad3 (20.25, 40.07)
print("\n--- TRACKS near SW_PWR pad3 (20.25,40.07) r<3mm ---")
p3 = pcbnew.VECTOR2I(pcbnew.FromMM(20.25), pcbnew.FromMM(40.07))
for t in B.GetTracks():
    if t.GetClass() == "PCB_VIA":
        d = math.hypot(mm(t.GetX())-20.25, mm(t.GetY())-40.07)
        if d < 3:
            print("VIA  net=%s at (%.2f,%.2f)" % (t.GetNetname(), mm(t.GetX()), mm(t.GetY())))
    else:
        s, e = t.GetStart(), t.GetEnd()
        d1 = math.hypot(mm(s.x)-20.25, mm(s.y)-40.07)
        d2 = math.hypot(mm(e.x)-20.25, mm(e.y)-40.07)
        if min(d1, d2) < 3:
            print("TRK  net=%-8s layer=%-5s (%.2f,%.2f)-(%.2f,%.2f) w=%.2f" % (
                t.GetNetname(), B.GetLayerName(t.GetLayer()), mm(s.x), mm(s.y), mm(e.x), mm(e.y), mm(t.GetWidth())))

# VBAT net tracks overview
print("\n--- ALL VBAT tracks ---")
for t in B.GetTracks():
    if t.GetNetname() == "VBAT":
        if t.GetClass() == "PCB_VIA":
            print("VIA  (%.2f,%.2f)" % (mm(t.GetX()), mm(t.GetY())))
        else:
            s, e = t.GetStart(), t.GetEnd()
            print("TRK  %-5s (%.2f,%.2f)-(%.2f,%.2f) w=%.2f" % (B.GetLayerName(t.GetLayer()), mm(s.x), mm(s.y), mm(e.x), mm(e.y), mm(t.GetWidth())))

# J_BAT pad1 position
for fp in B.GetFootprints():
    if fp.GetReference() in ("J_BAT", "SW_PWR"):
        print("\n%s pads:" % fp.GetReference())
        for p in fp.Pads():
            print("  pad %s net=%s at (%.2f,%.2f)" % (p.GetNumber(), p.GetNetname(), mm(p.GetX()), mm(p.GetY())))

# zone outlines
print("\n--- ZONES ---")
for i in range(B.GetAreaCount()):
    z = B.GetArea(i)
    bb = z.GetBoundingBox()
    print("zone net=%s layers=%s bbox x[%.1f,%.1f] y[%.1f,%.1f]" % (z.GetNetname(), z.GetLayerSet().FmtHex()[:8],
          mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
