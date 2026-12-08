import pcbnew
from pcbnew import ToMM as M

PATH = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
board = pcbnew.LoadBoard(PATH)

def get_fp(ref):
    for fp in board.GetFootprints():
        if fp.GetReference() == ref:
            return fp
    raise SystemExit(f"footprint {ref} not found")

def set_pad_net(ref, num, net):
    fp = get_fp(ref)
    for p in fp.Pads():
        if p.GetNumber() == num:
            p.SetNet(net)
            return
    raise SystemExit(f"pad {ref}.{num} not found")

def get_net(name):
    n = board.FindNet(name)
    if n is None:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
    return n

def near(a, b, tol=0.01):
    return abs(a - b) < tol

def trk(net, layer, x1, y1, x2, y2, w=0.2):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
    t.SetWidth(pcbnew.FromMM(w))
    t.SetLayer(layer)
    t.SetNet(net)
    board.Add(t)
    return t

def via(net, x, y, d=0.65, drill=0.35):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    v.SetWidth(pcbnew.FromMM(d))
    v.SetDrill(pcbnew.FromMM(drill))
    v.SetNet(net)
    board.Add(v)
    return v

F, B = pcbnew.F_Cu, pcbnew.B_Cu
keepalive = []  # evita double-free SWIG sui rimosso

N5V = get_net("+5V")
NST = get_net("CHRG_STAT")
NCL = get_net("CHG_LED")
NFL = get_net("FULL_LED")
NCP = get_net("CHG_PROG")

# --- 1. rimuovi TUTTI i vecchi track CHRG_STAT ---
n_stat = 0
for t in list(board.GetTracks()):
    if t.GetNetname() == "CHRG_STAT":
        keepalive.append(t)
        board.Remove(t)
        n_stat += 1

# --- 2. rimuovi la barriera CHG_PROG (2 F.Cu + via + 1 B.Cu) ---
n_cp = 0
for t in list(board.GetTracks()):
    cls = t.GetClass()
    if cls == "PCB_VIA":
        x, y = M(t.GetPosition().x), M(t.GetPosition().y)
        if near(x, 7.838) and near(y, 45.717):
            keepalive.append(t); board.Remove(t); n_cp += 1
    elif t.GetNetname() == "CHG_PROG":
        s, e = t.GetStart(), t.GetEnd()
        sx, sy, ex, ey = M(s.x), M(s.y), M(e.x), M(e.y)
        seg = {(round(sx, 3), round(sy, 3)), (round(ex, 3), round(ey, 3))}
        if seg in (
            {(10.588, 44.5), (9.371, 45.717)},
            {(9.371, 45.717), (7.838, 45.717)},
            {(7.838, 45.717), (8.535, 45.019)},
        ):
            keepalive.append(t); board.Remove(t); n_cp += 1

# --- 3. riassegna i pad (K=1, A=2) ---
set_pad_net("R_CHG", "1", NCL)   # -> anodo D_CHG
set_pad_net("R_CHG", "2", N5V)   # -> +5V
set_pad_net("D_CHG", "1", NST)   # catodo -> STAT (invariato)
set_pad_net("D_CHG", "2", NCL)   # anodo
set_pad_net("R_FULL", "1", NST)  # -> STAT (invariato)
set_pad_net("R_FULL", "2", NFL)  # -> anodo D_FULL
set_pad_net("D_FULL", "1", get_net("GND"))  # catodo -> GND
set_pad_net("D_FULL", "2", NFL)  # anodo

# --- 4. routing nuovo ---
# +5V: U_CHG.4 -> R_CHG.2
trk(N5V, F, 8.637, 42.45, 8.637, 43.45)
trk(N5V, F, 8.637, 43.45, 5.412, 43.45)
trk(N5V, F, 5.412, 43.45, 5.412, 44.5)

# CHG_LED: R_CHG.1 -> D_CHG.2 (anodo)
trk(NCL, F, 3.587, 44.5, 5.438, 46.351)
trk(NCL, F, 5.438, 46.351, 5.438, 48.0)

# CHRG_STAT: U_CHG.1 -> D_CHG.1 -> R_FULL.1 (tutto ovest/sud, nessun incrocio)
trk(NST, F, 6.362, 40.55, 2.4, 40.55)
trk(NST, F, 2.4, 40.55, 2.4, 46.9)
trk(NST, F, 2.4, 46.9, 3.562, 48.0)
trk(NST, F, 3.562, 48.0, 3.562, 49.4)
trk(NST, F, 3.562, 49.4, 7.088, 49.4)
trk(NST, F, 7.088, 49.4, 7.088, 44.5)

# FULL_LED: R_FULL.2 -> D_FULL.2 (anodo)
trk(NFL, F, 8.912, 44.5, 8.912, 46.8)
trk(NFL, F, 8.912, 46.8, 10.438, 48.0)

# CHG_PROG ri-route: R_PROG.1 -> via -> B.Cu (riaggancia al tratto esistente)
trk(NCP, F, 10.588, 44.5, 9.8, 45.8)
via(NCP, 9.8, 45.8)
trk(NCP, B, 9.8, 45.8, 8.535, 45.019)

# --- 5. verifica connettivita' a livello pad ---
print(f"rimossi: {n_stat} CHRG_STAT + {n_cp} CHG_PROG")
from collections import defaultdict
padmap = defaultdict(list)
for fp in board.GetFootprints():
    for p in fp.Pads():
        padmap[p.GetNetname()].append(f"{fp.GetReference()}.{p.GetNumber()}")
for net in ("+5V", "CHRG_STAT", "CHG_LED", "FULL_LED", "CHG_PROG", "GND"):
    if net == "GND":
        print(f"{net}: {len(padmap[net])} pad")
    else:
        print(f"{net}: {sorted(padmap[net])}")

# --- 6. refill zone + salva ---
filler = pcbnew.ZONE_FILLER(board)
filler.Fill(board.Zones())
board.Save(PATH)
print("saved")
