import pcbnew, sys

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
def mm(v): return pcbnew.FromMM(v)
def tmm(v): return round(pcbnew.ToMM(v), 4)

B = pcbnew.LoadBoard(PCB)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# --- 1. trim linea silk y=52.5 (match robusto per layer + y + estensione) ---
done = False
for d in list(B.GetDrawings()):
    if d.GetClass() != "PCB_SHAPE" or d.GetLayer() != B.GetLayerID("F.Silkscreen"):
        continue
    s = (tmm(d.GetStart().x), tmm(d.GetStart().y))
    e = (tmm(d.GetEnd().x), tmm(d.GetEnd().y))
    if abs(s[1]-52.5) < 0.02 and abs(e[1]-52.5) < 0.02 and min(s[0], e[0]) < 7 and max(s[0], e[0]) > 24:
        w = d.GetWidth()
        d.SetStart(pcbnew.VECTOR2I(mm(6.35), mm(52.5)))
        d.SetEnd(pcbnew.VECTOR2I(mm(11.0), mm(52.5)))
        seg = pcbnew.PCB_SHAPE(B)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(pcbnew.VECTOR2I(mm(14.2), mm(52.5)))
        seg.SetEnd(pcbnew.VECTOR2I(mm(24.75), mm(52.5)))
        seg.SetLayer(B.GetLayerID("F.Silkscreen"))
        seg.SetWidth(w)
        B.Add(seg)
        done = True
        break
print("trim linea y=52.5: %s" % ("OK" if done else "FALLITO"), flush=True)

# --- 2. sposta testo FULL: via dai pad di R_BAT1 ---
moved = False
for d in B.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetText() == "FULL":
        old = (tmm(d.GetX()), tmm(d.GetY()))
        d.SetPosition(pcbnew.VECTOR2I(mm(7.6), mm(49.5)))
        print("testo FULL: (%.1f,%.1f) -> (%.1f,%.1f)" % (old[0], old[1], 7.6, 49.5), flush=True)
        moved = True
        break
print("testo FULL spostato: %s" % ("OK" if moved else "NON TROVATO"), flush=True)

B.Save(PCB)
print("SALVATO", flush=True)
