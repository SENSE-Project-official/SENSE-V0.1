import pcbnew, sys

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
FP_BASE = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"
LIB_RES  = FP_BASE + r"\Resistor_SMD.pretty"
LIB_CAP  = FP_BASE + r"\Capacitor_SMD.pretty"
LIB_HDR  = FP_BASE + r"\Connector_PinHeader_2.54mm.pretty"

def mm(v): return pcbnew.FromMM(v)
def tmm(v): return round(pcbnew.ToMM(v), 4)

B = pcbnew.LoadBoard(PCB)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ============================================================
# PARTE 1 - FIX SWITCH: SW_PWR pad3 -> NC, rimuovere branch VBAT
# ============================================================
BRANCH = [
    ((20.25, 40.07), (20.25, 41.12)),
    ((20.25, 41.12), (21.36, 42.23)),
    ((21.36, 42.23), (22.27, 42.23)),
    ((22.27, 42.23), (22.45, 42.41)),
    ((22.45, 42.41), (22.45, 43.45)),
    ((22.45, 43.45), (22.27, 43.63)),
    ((22.27, 43.63), (19.49, 43.63)),
]
def near(a, b, tol=0.02):
    return abs(a[0]-b[0]) < tol and abs(a[1]-b[1]) < tol

removed = 0
removed_keep = []   # tenere vivi i wrapper: evita double-free SWIG
for t in list(B.GetTracks()):
    if t.GetClass() == "PCB_VIA" or t.GetNetname() != "VBAT":
        continue
    s = (tmm(t.GetStart().x), tmm(t.GetStart().y))
    e = (tmm(t.GetEnd().x), tmm(t.GetEnd().y))
    for a, b in BRANCH:
        if (near(s, a) and near(e, b)) or (near(s, b) and near(e, a)):
            removed_keep.append(t)
            B.Remove(t); removed += 1
            break
print("PARTE1: rimossi %d/7 segmenti branch VBAT -> pad3" % removed)

sw = [f for f in B.GetFootprints() if f.GetReference() == "SW_PWR"][0]
pad3 = [p for p in sw.Pads() if p.GetNumber() == "3"][0]
pad3.SetNetCode(0)
print("PARTE1: SW_PWR pad3 -> net '%s'" % (pad3.GetNetname() or "<nessuna>"))

# verifica connessioni VBAT residue
vb_pads = []
for fp in B.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname() == "VBAT":
            vb_pads.append("%s.%s" % (fp.GetReference(), p.GetNumber()))
print("PARTE1: pad VBAT rimasti: %s" % ", ".join(vb_pads))

# ============================================================
# PARTE 2 - RETE VBAT_SENSE
# ============================================================
net = B.FindNet("VBAT_SENSE")
if net is None:
    net = pcbnew.NETINFO_ITEM(B, "VBAT_SENSE")
    B.Add(net)
    print("PARTE2: creata rete VBAT_SENSE")

# ============================================================
# PARTE 3 - NUOVI COMPONENTI
# ============================================================
def add_fp(lib, name, ref, value, x, y, rot):
    fp = pcbnew.FootprintLoad(lib, name)
    if fp is None:
        raise RuntimeError("footprint mancante: %s/%s" % (lib, name))
    fp.SetReference(ref); fp.SetValue(value)
    fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    fp.SetOrientationDegrees(rot)
    fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    B.Add(fp)
    return fp

R1 = add_fp(LIB_RES, "R_0603_1608Metric", "R_BAT1", "100k", 10.70, 51.00, 0)
R2 = add_fp(LIB_RES, "R_0603_1608Metric", "R_BAT2", "100k", 9.875, 53.95, 90)
C1 = add_fp(LIB_CAP, "C_0603_1608Metric", "C_BAT", "100nF", 16.00, 54.00, 0)
J1 = add_fp(LIB_HDR, "PinHeader_1x01_P2.54mm_Vertical", "J_VBAT", "A1_SENSE", 12.60, 53.95, 0)

def pads(fp):
    return sorted(fp.Pads(), key=lambda p: (p.GetX(), p.GetY()))

gnd = B.FindNet("GND"); vbat = B.FindNet("VBAT"); vsense = B.FindNet("VBAT_SENSE")

# R_BAT1: pad con x minore = SENSE, maggiore = VBAT
p = pads(R1); p[0].SetNet(vsense); p[1].SetNet(vbat)
# R_BAT2 (rot90): pad con y minore = SENSE, maggiore = GND
p = sorted(R2.Pads(), key=lambda q: q.GetY()); p[0].SetNet(vsense); p[1].SetNet(gnd)
# C_BAT: x min = SENSE, x max = GND
p = pads(C1); p[0].SetNet(vsense); p[1].SetNet(gnd)
# J_VBAT: SENSE
for pp in J1.Pads():
    pp.SetNet(vsense)

print("PARTE3: componenti aggiunti:")
for fp in (R1, R2, C1, J1):
    for pp in fp.Pads():
        print("   %-8s pad %s net=%-10s at (%.3f, %.3f)" % (
            fp.GetReference(), pp.GetNumber(), pp.GetNetname(),
            tmm(pp.GetX()), tmm(pp.GetY())))

# ============================================================
# PARTE 4 - ROUTING
# ============================================================
def track(x1, y1, x2, y2, netname, w=0.25):
    t = pcbnew.PCB_TRACK(B)
    t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    t.SetWidth(mm(w))
    t.SetLayer(B.GetLayerID("F.Cu"))
    t.SetNet(B.FindNet(netname))
    B.Add(t)

# helper coordinate pad
r1s = [q for q in R1.Pads() if q.GetNetname() == "VBAT_SENSE"][0]
r1v = [q for q in R1.Pads() if q.GetNetname() == "VBAT"][0]
r2s = min(R2.Pads(), key=lambda q: q.GetY())
c1s = min(C1.Pads(), key=lambda q: q.GetX())
j1p = list(J1.Pads())[0]

r1v_x, r1v_y = tmm(r1v.GetX()), tmm(r1v.GetY())
r1s_x, r1s_y = tmm(r1s.GetX()), tmm(r1s.GetY())
r2s_x, r2s_y = tmm(r2s.GetX()), tmm(r2s.GetY())
c1s_x, c1s_y = tmm(c1s.GetX()), tmm(c1s.GetY())
j1_x, j1_y   = tmm(j1p.GetX()), tmm(j1p.GetY())

# VBAT: J_BAT-1 -> sud -> ovest -> R_BAT1
track(18.00, 47.50, 18.00, 49.90, "VBAT")
track(18.00, 49.90, r1v_x, 49.90, "VBAT")
track(r1v_x, 49.90, r1v_x, r1v_y, "VBAT")

# SENSE: R_BAT1 -> R_BAT2 -> (45) -> J_VBAT -> C_BAT
track(r1s_x, r1s_y, r2s_x, r2s_y, "VBAT_SENSE")
dx45 = c1s_y - r2s_y            # non usato: segmento verso header
# da R_BAT2 a J_VBAT con 45 finale
x1 = j1_x - (j1_y - r2s_y)
track(r2s_x, r2s_y, x1, r2s_y, "VBAT_SENSE")
track(x1, r2s_y, j1_x, j1_y, "VBAT_SENSE")
# da J_VBAT a C_BAT
xh = c1s_x - 0.05
track(j1_x, j1_y, xh, j1_y, "VBAT_SENSE")
track(xh, j1_y, c1s_x, c1s_y, "VBAT_SENSE")

print("PARTE4: aggiunti 8 segmenti (3 VBAT, 5 VBAT_SENSE)")

# ============================================================
# PARTE 5 - TRIM LINEA SILK y=52.5 (passa sotto header)
# ============================================================
trimmed = False
for d in list(B.GetDrawings()):
    if d.GetClass() != "PCB_SHAPE" or d.GetLayer() != B.GetLayerID("F.Silkscreen"):
        continue
    s = (tmm(d.GetStart().x), tmm(d.GetStart().y))
    e = (tmm(d.GetEnd().x), tmm(d.GetEnd().y))
    if near(s, (6.35, 52.5)) and near(e, (24.75, 52.5)):
        d.SetEnd(pcbnew.VECTOR2I(mm(11.0), mm(52.5)))
        seg = pcbnew.PCB_SHAPE(B)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(pcbnew.VECTOR2I(mm(14.2), mm(52.5)))
        seg.SetEnd(pcbnew.VECTOR2I(mm(24.75), mm(52.5)))
        seg.SetLayer(B.GetLayerID("F.Silkscreen"))
        seg.SetWidth(d.GetWidth())
        B.Add(seg)
        trimmed = True
        break
print("PARTE5: linea silk y=52.5 tagliata: %s" % ("si" if trimmed else "NON TROVATA"))

# ============================================================
# PARTE 6 - REPORT COLLISIONI (silk vs nuovi pad / nuovi silk)
# ============================================================
def bbmm(bb):
    return (tmm(bb.GetLeft()), tmm(bb.GetTop()), tmm(bb.GetRight()), tmm(bb.GetBottom()))

def overlap(a, b, m=0.0):
    return not (a[2]+m < b[0] or a[0]-m > b[2] or a[3]+m < b[1] or a[1]-m > b[3])

new_fps = [R1, R2, C1, J1]
new_pads_bb = []
new_silk_bb = []
for fp in new_fps:
    for pp in fp.Pads():
        b_ = pp.GetBoundingBox()
        new_pads_bb.append((fp.GetReference() + "." + pp.GetNumber(), bbmm(b_)))
    for it in fp.GraphicalItems():
        if it.GetLayer() == B.GetLayerID("F.Silkscreen"):
            new_silk_bb.append((fp.GetReference() + ".silk", bbmm(it.GetBoundingBox())))

all_silk = []
for d in B.GetDrawings():
    if d.GetLayer() == B.GetLayerID("F.Silkscreen"):
        nm = ("TXT:'%s'" % d.GetText()) if d.GetClass() == "PCB_TEXT" else d.GetClass()
        all_silk.append((nm, bbmm(d.GetBoundingBox())))
NEW_REFS = ("R_BAT1", "R_BAT2", "C_BAT", "J_VBAT")
for fp in B.GetFootprints():
    if fp.GetReference() in NEW_REFS:
        continue
    for it in fp.GraphicalItems():
        if it.GetLayer() == B.GetLayerID("F.Silkscreen"):
            all_silk.append((fp.GetReference() + ".silk", bbmm(it.GetBoundingBox())))
    if fp.Reference().IsVisible() and fp.Reference().GetLayer() == B.GetLayerID("F.Silkscreen"):
        all_silk.append((fp.GetReference() + ".ref", bbmm(fp.Reference().GetBoundingBox())))

print("\nPARTE6: possibili collisioni silk->pad (margin 0.15):")
hits = 0
for pname, pbb in new_pads_bb:
    for sname, sbb in all_silk:
        if overlap(pbb, sbb, 0.15):
            print("   PAD %s x[%.2f,%.2f]y[%.2f,%.2f] vs %s x[%.2f,%.2f]y[%.2f,%.2f]" % (
                pname, pbb[0], pbb[2], pbb[1], pbb[3], sname, sbb[0], sbb[2], sbb[1], sbb[3]))
            hits += 1
print("   (%d possibili)" % hits)
print("PARTE6: possibili collisioni silk->silk (margin 0.15):")
hits = 0
for nname, nbb in new_silk_bb:
    for sname, sbb in all_silk:
        if sname.startswith(("R_BAT", "C_BAT", "J_VBAT")):
            continue
        if overlap(nbb, sbb, 0.15):
            print("   %s x[%.2f,%.2f]y[%.2f,%.2f] vs %s x[%.2f,%.2f]y[%.2f,%.2f]" % (
                nname, nbb[0], nbb[2], nbb[1], nbb[3], sname, sbb[0], sbb[2], sbb[1], sbb[3]))
            hits += 1
print("   (%d possibili)" % hits)

# ============================================================
# PARTE 7 - ZONE FILL + SAVE
# ============================================================
filler = pcbnew.ZONE_FILLER(B)
filler.Fill(B.Zones())
B.Save(PCB)
print("\nSALVATO: %s" % PCB)
