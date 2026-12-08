import pcbnew

b = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")
b.BuildConnectivity()

# Let's check for each net: how many pads it has, and which pads are connected together by tracks
connectivity = b.GetConnectivity()

nets = b.GetNetsByName()
print(f"Total nets: {len(nets)}")

all_pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
all_tracks = list(b.GetTracks())

for netcode, net in b.GetNetsByNetcode().items():
    netname = net.GetNetname()
    if netname == "":
        continue
    pads = [p for p in all_pads if p.GetNetname() == netname]
    tracks = [t for t in all_tracks if t.GetNetname() == netname]
    pad_refs = [f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}" for p in pads]
    print(f"Net '{netname}': {len(pads)} pads ({', '.join(pad_refs)}), {len(tracks)} tracks/vias")

