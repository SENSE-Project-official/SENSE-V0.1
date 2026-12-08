import pcbnew

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"

# Il percorso +3V3 sotto U_HAP (pad10 -> pad6) crea un muro che isola
# la tasca di pad8 [GND] dal resto del pour F.Cu. pad10 resta collegato
# dal lato est (diagonale verso C1), pad6 resta collegato verso ovest
# (y=45 verso C_VDD): i 3 segmenti sotto possono essere rimossi.
DELETE = [
    ((33.100, 43.000), (32.286, 43.000)),
    ((32.286, 43.000), (31.995, 43.291)),
    ((31.995, 43.291), (31.995, 45.000)),
]

b = pcbnew.LoadBoard(PCB)


def mm(p):
    return (round(pcbnew.ToMM(p.x), 3), round(pcbnew.ToMM(p.y), 3))


to_remove = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        continue
    if t.GetNetname() != "+3V3":
        continue
    key = (mm(t.GetStart()), mm(t.GetEnd()))
    key_r = (key[1], key[0])
    for d in DELETE:
        if key == d or key_r == d:
            to_remove.append(t)
            print("remove", key, b.GetLayerName(t.GetLayer()))

if len(to_remove) != 3:
    raise SystemExit("expected 3 segments, found %d" % len(to_remove))

for t in to_remove:
    b.Remove(t)

filler = pcbnew.ZONE_FILLER(b)
ok = filler.Fill(b.Zones())
print("fill ok:", ok)

pcbnew.SaveBoard(PCB, b)
print("saved")
