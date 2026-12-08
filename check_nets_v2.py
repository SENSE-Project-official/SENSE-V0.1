"""
check_nets_v2.py - Audit completo connettività SENSE_V02
Verifica: pad senza rete, reti con 0 piste, riepilogo completo
"""
import pcbnew, collections

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"
board = pcbnew.LoadBoard(PCB)

all_pads   = [p for fp in board.GetFootprints() for p in fp.Pads()]
all_tracks = list(board.GetTracks())

# Conteggio piste per rete
net_tracks = collections.Counter()
net_vias   = collections.Counter()
for t in all_tracks:
    n = t.GetNetname()
    if hasattr(t, 'GetDrill'):
        net_vias[n] += 1
    else:
        net_tracks[n] += 1

# Pad senza rete assegnata
unassigned = [(p.GetParentFootprint().GetReference(), p.GetNumber()) for p in all_pads if p.GetNetname() in ("", "/")]

# Reti con pad ma 0 piste (eccetto GND che usa copper pour)
net_pads = collections.defaultdict(list)
for p in all_pads:
    nn = p.GetNetname()
    if nn and nn != "/":
        net_pads[nn].append((p.GetParentFootprint().GetReference(), p.GetNumber()))

print("=" * 60)
print("AUDIT CONNETTIVITA' SENSE_V02")
print("=" * 60)

print(f"\n[OK] Totale pad:    {len(all_pads)}")
print(f"[OK] Totale piste:  {len([t for t in all_tracks if not hasattr(t,'GetDrill')])}")
print(f"[OK] Totale vie:    {len([t for t in all_tracks if hasattr(t,'GetDrill')])}")
print(f"[OK] Reti totali:   {len(net_pads)}")

print("\n--- PAD SENZA RETE (devono essere 0) ---")
if unassigned:
    for ref, num in sorted(unassigned):
        print(f"  NO-NET: {ref}.{num}")
else:
    print("  [OK] Tutti i pad hanno una rete assegnata!")

print("\n--- RETI CON 0 PISTE (escluso GND) ---")
no_track_nets = []
for nn, pads in sorted(net_pads.items()):
    if nn == "GND":
        continue
    n_tracks = net_tracks.get(nn, 0) + net_vias.get(nn, 0)
    if n_tracks == 0:
        no_track_nets.append((nn, pads))

if no_track_nets:
    for nn, pads in no_track_nets:
        pad_list = ", ".join(f"{r}.{p}" for r, p in pads)
        print(f"  ATTENZIONE [{nn}]: {pad_list}")
else:
    print("  [OK] Tutte le reti hanno almeno una pista!")

print("\n--- RIEPILOGO RETI ---")
for nn, pads in sorted(net_pads.items()):
    nt = net_tracks.get(nn, 0)
    nv = net_vias.get(nn, 0)
    print(f"  {nn:<25} {len(pads):2d} pad  {nt:3d} piste  {nv:2d} vie")

print("\nAudit completato.")
