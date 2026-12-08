import pcbnew

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
b = pcbnew.LoadBoard(PCB)
nc = b.FindNet("+3V3").GetNetCode()

Vb = (31.7, 45.0)      # sul segmento +3V3 F.Cu (31.995,45)->(30.05,45)
Va = (34.5, 41.851)    # sul segmento +3V3 F.Cu (34.249,41.851)->(49.2,41.851)


def add_via(x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    try:
        v.SetWidth(pcbnew.FromMM(0.65))
    except TypeError:
        v.SetWidth(pcbnew.F_Cu, pcbnew.FromMM(0.65))
    v.SetDrill(pcbnew.FromMM(0.35))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNetCode(nc)
    b.Add(v)


add_via(*Vb)
add_via(*Va)

t = pcbnew.PCB_TRACK(b)
t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(Vb[0]), pcbnew.FromMM(Vb[1])))
t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(Va[0]), pcbnew.FromMM(Va[1])))
t.SetWidth(pcbnew.FromMM(0.2))
t.SetLayer(pcbnew.B_Cu)
t.SetNetCode(nc)
b.Add(t)

filler = pcbnew.ZONE_FILLER(b)
print("fill ok:", filler.Fill(b.Zones()))
pcbnew.SaveBoard(PCB, b)
print("saved")
