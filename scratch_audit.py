import pcbnew

b = pcbnew.LoadBoard(r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb")

# Check all footprints and their pads
total_pads = 0
unassigned_pads = []
assigned_pads = []

for fp in b.GetFootprints():
    ref = fp.GetReference()
    for pad in fp.Pads():
        total_pads += 1
        p_num = pad.GetNumber()
        net = pad.GetNetname()
        if not net or net == "":
            unassigned_pads.append((ref, p_num))
        else:
            assigned_pads.append((ref, p_num, net))

print(f"Total pads: {total_pads}")
print(f"Assigned pads: {len(assigned_pads)}")
print(f"Unassigned pads: {len(unassigned_pads)}")
if unassigned_pads:
    print("Unassigned:")
    for ref, p_num in unassigned_pads:
        print(f"  {ref}.{p_num}")
