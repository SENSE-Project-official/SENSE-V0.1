import pcbnew, sys

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
def mm(v): return pcbnew.FromMM(v)
def tmm(v): return round(pcbnew.ToMM(v), 3)

B = pcbnew.LoadBoard(PCB)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# --- 1. rimuovere i 3 segmenti F.Cu del feed VBAT che incrociano la diagonale +5V ---
KILL = [((18.0, 47.5), (18.0, 49.9)),
        ((18.0, 49.9), (11.53, 49.9)),
        ((11.53, 49.9), (11.53, 51.0))]
def near(a, b, tol=0.03):
    return abs(a[0]-b[0]) < tol and abs(a[1]-b[1]) < tol

keep = []
n = 0
for t in list(B.GetTracks()):
    if t.GetClass() == "PCB_VIA" or t.GetNetname() != "VBAT":
        continue
    if t.GetLayer() != B.GetLayerID("F.Cu"):
        continue
    s = (tmm(t.GetStart().x), tmm(t.GetStart().y))
    e = (tmm(t.GetEnd().x), tmm(t.GetEnd().y))
    for a, b in KILL:
        if (near(s, a) and near(e, b)) or (near(s, b) and near(e, a)):
            keep.append(t); B.Remove(t); n += 1
            break
print("rimossi %d/3 segmenti F.Cu" % n, flush=True)

# --- 2. jumper: B.Cu da pad PTH J_BAT-1 + via + stub F.Cu ---
def track(x1, y1, x2, y2, layer, netname, w=0.25):
    t = pcbnew.PCB_TRACK(B)
    t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    t.SetWidth(mm(w))
    t.SetLayer(B.GetLayerID(layer))
    t.SetNet(B.FindNet(netname))
    B.Add(t)

track(18.0, 47.5, 18.0, 49.9, "B.Cu", "VBAT")
track(18.0, 49.9, 11.53, 49.9, "B.Cu", "VBAT")

v = pcbnew.PCB_VIA(B)
v.SetPosition(pcbnew.VECTOR2I(mm(11.53), mm(49.9)))
v.SetWidth(mm(0.65))
v.SetDrill(mm(0.35))
v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
v.SetNet(B.FindNet("VBAT"))
B.Add(v)

track(11.53, 49.9, 11.53, 51.0, "F.Cu", "VBAT")
print("jumper B.Cu + via (11.53,49.9) + stub F.Cu aggiunti", flush=True)

# --- 3. testo FULL -> destra del LED (via da silk D_FULL e pad R_BAT1) ---
moved = False
for d in B.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetText() == "FULL":
        d.SetPosition(pcbnew.VECTOR2I(mm(13.4), mm(48.5)))
        moved = True
        break
print("testo FULL -> (13.4,48.5): %s" % ("OK" if moved else "NON TROVATO"), flush=True)

B.Save(PCB)
print("SALVATO", flush=True)
