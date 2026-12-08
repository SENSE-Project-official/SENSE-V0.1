import pcbnew, math
B = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")
def mm(v): return round(pcbnew.ToMM(v), 2)

REGIONS = {
    "A x[11.5,15.5] y[50.5,55.3]": (11.5, 50.5, 15.5, 55.3),
    "B x[23.0,29.5] y[50.0,55.3]": (23.0, 50.0, 29.5, 55.3),
}

def hit(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
    return not (ax1 < bx0 or ax0 > bx1 or ay1 < by0 or ay0 > by1)

for name, (x0, y0, x1, y1) in REGIONS.items():
    print("\n=== %s ===" % name)
    # footprint bboxes
    for fp in B.GetFootprints():
        bb = fp.GetBoundingBox(False, False)
        if hit(x0, y0, x1, y1, mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())):
            print("  FP %s bbox x[%.2f,%.2f] y[%.2f,%.2f]" % (fp.GetReference(),
                  mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
        for p in fp.Pads():
            px, py = mm(p.GetX()), mm(p.GetY())
            sz = p.GetSize()
            hw, hh = mm(sz.x)/2, mm(sz.y)/2
            if hit(x0, y0, x1, y1, px-hw, py-hh, px+hw, py+hh):
                print("  PAD %s.%s net=%s at (%.2f,%.2f) size %.2fx%.2f" % (
                      fp.GetReference(), p.GetNumber(), p.GetNetname() or "-", px, py, hw*2, hh*2))
    # tracks
    for t in B.GetTracks():
        if t.GetClass() == "PCB_VIA":
            px, py = mm(t.GetX()), mm(t.GetY())
            if hit(x0, y0, x1, y1, px-0.4, py-0.4, px+0.4, py+0.4):
                print("  VIA net=%s (%.2f,%.2f)" % (t.GetNetname(), px, py))
        else:
            sx, sy = mm(t.GetStart().x), mm(t.GetStart().y)
            ex, ey = mm(t.GetEnd().x), mm(t.GetEnd().y)
            # bbox of segment
            if hit(x0, y0, x1, y1, min(sx, ex)-0.1, min(sy, ey)-0.1, max(sx, ex)+0.1, max(sy, ey)+0.1):
                print("  TRK net=%-6s %s (%.2f,%.2f)-(%.2f,%.2f)" % (t.GetNetname(),
                      B.GetLayerName(t.GetLayer()), sx, sy, ex, ey))
    # silk shapes & texts
    for d in B.GetDrawings():
        if not (d.GetLayer() in (B.GetLayerID("F.Silkscreen"), B.GetLayerID("B.Silkscreen"))):
            continue
        bb = d.GetBoundingBox()
        if hit(x0, y0, x1, y1, mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())):
            cls = d.GetClass()
            if cls == "PCB_TEXT":
                print("  TXT '%s' at (%.2f,%.2f) bbox x[%.2f,%.2f] y[%.2f,%.2f]" % (
                      d.GetText(), mm(d.GetX()), mm(d.GetY()),
                      mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
            else:
                try:
                    s, e = d.GetStart(), d.GetEnd()
                    print("  SHP %s (%.2f,%.2f)-(%.2f,%.2f)" % (cls, mm(s.x), mm(s.y), mm(e.x), mm(e.y)))
                except Exception:
                    print("  SHP %s bbox x[%.2f,%.2f] y[%.2f,%.2f]" % (cls,
                          mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
    # footprint silk
    for fp in B.GetFootprints():
        for it in fp.GraphicalItems():
            if it.GetLayer() in (B.GetLayerID("F.Silkscreen"), B.GetLayerID("B.Silkscreen")):
                bb = it.GetBoundingBox()
                if hit(x0, y0, x1, y1, mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())):
                    print("  FPSHP %s %s bbox x[%.2f,%.2f] y[%.2f,%.2f]" % (fp.GetReference(), it.GetClass(),
                          mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop()), mm(bb.GetBottom())))
