import pcbnew, math, sys
B = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")
def mm(v): return round(pcbnew.ToMM(v), 2)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# regione del previsto jumper B.Cu
X0, Y0, X1, Y1 = 10.5, 46.5, 19.0, 51.0
def hit(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
    return not (ax1 < bx0 or ax0 > bx1 or ay1 < by0 or ay0 > by1)

print("=== TRACKS B.Cu nella regione ===")
for t in B.GetTracks():
    if t.GetClass() == "PCB_VIA":
        px, py = mm(t.GetX()), mm(t.GetY())
        if hit(X0, Y0, X1, Y1, px-0.5, py-0.5, px+0.5, py+0.5):
            print("  VIA net=%s (%.2f,%.2f) d=%.2f/%.2f" % (t.GetNetname(), px, py,
                  mm(t.GetWidth()), mm(t.GetDrill())))
    elif t.GetLayer() == B.GetLayerID("B.Cu"):
        sx, sy = mm(t.GetStart().x), mm(t.GetStart().y)
        ex, ey = mm(t.GetEnd().x), mm(t.GetEnd().y)
        if hit(X0, Y0, X1, Y1, min(sx,ex)-0.1, min(sy,ey)-0.1, max(sx,ex)+0.1, max(sy,ey)+0.1):
            print("  BTRK net=%-10s (%.2f,%.2f)-(%.2f,%.2f) w=%.2f" % (t.GetNetname(), sx, sy, ex, ey, mm(t.GetWidth())))

print("=== PAD (tutti i layer) nella regione ===")
for fp in B.GetFootprints():
    for p in fp.Pads():
        px, py = mm(p.GetX()), mm(p.GetY())
        if hit(X0, Y0, X1, Y1, px-1.5, py-1.5, px+1.5, py+1.5):
            lay = "PTH" if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else ("NPTH" if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else "SMD")
            print("  %s.%s net=%-10s (%.2f,%.2f) %s size %.2fx%.2f" % (
                fp.GetReference(), p.GetNumber(), p.GetNetname() or "-", px, py, lay,
                mm(p.GetSize().x), mm(p.GetSize().y)))

print("=== D_FULL pads (per via clearance) ===")
for fp in B.GetFootprints():
    if fp.GetReference() in ("D_FULL", "D_CHG"):
        for p in fp.Pads():
            print("  %s.%s (%.3f,%.3f) size %.2fx%.2f net=%s" % (
                fp.GetReference(), p.GetNumber(), mm(p.GetX()), mm(p.GetY()),
                mm(p.GetSize().x), mm(p.GetSize().y), p.GetNetname()))

print("=== F.Cu tracks nella regione (per info) ===")
for t in B.GetTracks():
    if t.GetClass() != "PCB_VIA" and t.GetLayer() == B.GetLayerID("F.Cu"):
        sx, sy = mm(t.GetStart().x), mm(t.GetStart().y)
        ex, ey = mm(t.GetEnd().x), mm(t.GetEnd().y)
        if hit(X0, Y0, X1, Y1, min(sx,ex)-0.1, min(sy,ey)-0.1, max(sx,ex)+0.1, max(sy,ey)+0.1):
            print("  FTRK net=%-10s (%.2f,%.2f)-(%.2f,%.2f) w=%.2f" % (t.GetNetname(), sx, sy, ex, ey, mm(t.GetWidth())))
