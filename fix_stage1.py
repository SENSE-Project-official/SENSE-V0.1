import pcbnew

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"

b = pcbnew.LoadBoard(PCB)

# R_FULL e R_PROG si sovrappongono (short CHG_PROG/CHRG_STAT + courtyard + mask bridge).
# Courtyard R_0805 = 3.45mm -> servono >=3.45mm tra centri.
# Finestra per R_FULL: [R_CHG+3.45, R_PROG-3.45] = [7.95, 8.05] -> 8.0mm.
fp = b.FindFootprintByReference("R_FULL")
if fp is None:
    raise SystemExit("R_FULL not found")
pos = fp.GetPosition()
new_x = pcbnew.FromMM(8.0)
fp.SetPosition(pcbnew.VECTOR2I(new_x, pos.y))
print(f"R_FULL: {pcbnew.ToMM(pos.x):.3f} -> {pcbnew.ToMM(new_x):.3f} mm")

pcbnew.SaveBoard(PCB, b)
print("saved")
