"""
SENSE V01 - Arduino Uno Q Interface & I2C Hub Shield
Generazione automatica PCB tramite pcbnew Python API (KiCad 10.x)
Design serigrafico stile Arduino con etichette pin perfette e allineate ai pad.
"""

import pcbnew
import os
import math
import json

OUT_DIR = r"C:\Users\giuse\Desktop\SENSE V01"
PCB_FILE = os.path.join(OUT_DIR, "SENSE_V01.kicad_pcb")
PRO_FILE = os.path.join(OUT_DIR, "SENSE_V01.kicad_pro")
SCH_FILE = os.path.join(OUT_DIR, "SENSE_V01.kicad_sch")

FP_BASE = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"

LIB_CONN_HDR = os.path.join(FP_BASE, "Connector_PinHeader_2.54mm.pretty")
LIB_SMD_IC   = os.path.join(FP_BASE, "Package_SO.pretty")
LIB_SMD_CAP  = os.path.join(FP_BASE, "Capacitor_SMD.pretty")
LIB_SMD_RES  = os.path.join(FP_BASE, "Resistor_SMD.pretty")
LIB_MOUNTING = os.path.join(FP_BASE, "MountingHole.pretty")

def mm(v):
    return pcbnew.FromMM(v)

def add_footprint(board, lib_path, fp_name, ref, value, x_mm, y_mm, rot=0.0):
    """Carica e posiziona un footprint, nascondendo i testi automatici KiCad."""
    fp = pcbnew.FootprintLoad(lib_path, fp_name)
    if fp is None:
        raise RuntimeError(f"Footprint non trovato: {lib_path}/{fp_name}")
    fp.SetReference(ref)
    fp.SetValue(value)
    pos = pcbnew.VECTOR2I(mm(x_mm), mm(y_mm))
    fp.SetPosition(pos)
    fp.SetOrientationDegrees(rot)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    board.Add(fp)
    return fp

def add_silk_text(board, text, x_mm, y_mm, size_mm=0.75, thickness_mm=0.12,
                  bold=False, angle_deg=0.0, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pcbnew.VECTOR2I(mm(x_mm), mm(y_mm)))
    t.SetLayer(board.GetLayerID("F.Silkscreen"))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size_mm), mm(size_mm)))
    t.SetTextThickness(mm(thickness_mm))
    t.SetBold(bold)
    if angle_deg != 0.0:
        t.SetTextAngle(pcbnew.EDA_ANGLE(angle_deg, pcbnew.DEGREES_T))
    t.SetHorizJustify(hjust)
    board.Add(t)
    return t

def add_silk_line(board, x1, y1, x2, y2, width_mm=0.14):
    seg = pcbnew.PCB_SHAPE(board)
    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
    seg.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    seg.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    seg.SetLayer(board.GetLayerID("F.Silkscreen"))
    seg.SetWidth(mm(width_mm))
    board.Add(seg)
    return seg

def add_silk_box(board, x0, y0, x1, y1, width_mm=0.14):
    add_silk_line(board, x0, y0, x1, y0, width_mm)
    add_silk_line(board, x1, y0, x1, y1, width_mm)
    add_silk_line(board, x1, y1, x0, y1, width_mm)
    add_silk_line(board, x0, y1, x0, y0, width_mm)

def add_line_edge(board, x1, y1, x2, y2, width_mm=0.05):
    seg = pcbnew.PCB_SHAPE(board)
    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
    seg.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    seg.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    seg.SetLayer(board.GetLayerID("Edge.Cuts"))
    seg.SetWidth(mm(width_mm))
    board.Add(seg)
    return seg

def add_arc_edge(board, cx, cy, r, start_angle_deg, end_angle_deg, width_mm=0.05):
    arc = pcbnew.PCB_SHAPE(board)
    arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetCenter(pcbnew.VECTOR2I(mm(cx), mm(cy)))
    start_rad = math.radians(start_angle_deg)
    sx = cx + r * math.cos(start_rad)
    sy = cy + r * math.sin(start_rad)
    arc.SetStart(pcbnew.VECTOR2I(mm(sx), mm(sy)))
    arc.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(end_angle_deg - start_angle_deg, pcbnew.DEGREES_T))
    arc.SetLayer(board.GetLayerID("Edge.Cuts"))
    arc.SetWidth(mm(width_mm))
    board.Add(arc)
    return arc

def draw_board_outline(board, W, H, R, cx, cy):
    lw = 0.05
    x0 = cx - W/2
    x1 = cx + W/2
    y0 = cy - H/2
    y1 = cy + H/2
    add_line_edge(board, x0+R, y0, x1-R, y0, lw)
    add_line_edge(board, x0+R, y1, x1-R, y1, lw)
    add_line_edge(board, x0, y0+R, x0, y1-R, lw)
    add_line_edge(board, x1, y0+R, x1, y1-R, lw)
    add_arc_edge(board, x0+R, y0+R, R, 180, 270, lw)
    add_arc_edge(board, x1-R, y0+R, R, 270, 360, lw)
    add_arc_edge(board, x0+R, y1-R, R, 90,  180, lw)
    add_arc_edge(board, x1-R, y1-R, R, 0,    90, lw)

def add_net(board, name):
    existing = board.FindNet(name)
    if existing and existing.GetNetname() == name:
        return existing
    net = pcbnew.NETINFO_ITEM(board, name)
    board.Add(net)
    return net

def get_pad_pos_mm(fp, pad_num_str):
    """Restituisce le coordinate assolute in mm del pad specificato."""
    pad = fp.FindPadByNumber(pad_num_str)
    if pad is None:
        raise ValueError(f"Pad {pad_num_str} non trovato nel footprint {fp.GetReference()}")
    pos = pad.GetPosition()
    return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)

# ============================================================
# CREAZIONE BOARD
# ============================================================
print("Inizializzazione board SENSE V01...")
board = pcbnew.BOARD()

ds = board.GetDesignSettings()
ds.m_TrackMinWidth       = mm(0.2)
ds.m_MinThroughDrill     = mm(0.8)
ds.m_ViasMinSize         = mm(1.6)
ds.m_ViasMinAnnularWidth = mm(0.4)

# Reti
net_gnd    = add_net(board, "GND")
net_5v     = add_net(board, "+5V")
net_3v3    = add_net(board, "+3.3V")
net_sda    = add_net(board, "I2C_SDA")
net_scl    = add_net(board, "I2C_SCL")
net_sd0    = add_net(board, "I2C_SD0")
net_sc0    = add_net(board, "I2C_SC0")
net_up     = add_net(board, "BTN_UP")
net_down   = add_net(board, "BTN_DOWN")
net_enter  = add_net(board, "BTN_ENTER")
net_spk    = add_net(board, "SPK_OUT")
net_mic    = add_net(board, "MIC_IN")

# Dimensioni PCB
W_PCB = 62.0
H_PCB = 50.0
R_CORNER = 3.0
CX = W_PCB / 2.0  # 31.0 mm
CY = H_PCB / 2.0  # 25.0 mm

draw_board_outline(board, W_PCB, H_PCB, R_CORNER, CX, CY)

# Fori di montaggio M2
HOLE_OFFSET = 4.0
m_holes = [
    (HOLE_OFFSET, HOLE_OFFSET, "MH1"),
    (W_PCB - HOLE_OFFSET, HOLE_OFFSET, "MH2"),
    (HOLE_OFFSET, H_PCB - HOLE_OFFSET, "MH3"),
    (W_PCB - HOLE_OFFSET, H_PCB - HOLE_OFFSET, "MH4")
]
for mx, my, mref in m_holes:
    add_footprint(board, LIB_MOUNTING, "MountingHole_2.2mm_M2_Pad_Via", mref, "M2", mx, my)

# ============================================================
# COMPONENTI SMD AL CENTRO: IC1, C1, R1-R5
# ============================================================
ic1_x = CX
ic1_y = 23.5
ic1 = add_footprint(board, LIB_SMD_IC, "TSSOP-24_4.4x7.8mm_P0.65mm", "IC1", "TCA9548A", ic1_x, ic1_y, rot=0.0)

c1_x = ic1_x + 6.0
c1_y = ic1_y - 2.5
c1 = add_footprint(board, LIB_SMD_CAP, "C_0805_2012Metric", "C1", "100nF", c1_x, c1_y, rot=90.0)

res_data = [
    ("R1", "4k7", ic1_x - 7.0, ic1_y - 6.5),
    ("R2", "4k7", ic1_x - 3.5, ic1_y - 6.5),
    ("R3", "4k7", ic1_x + 0.0, ic1_y - 6.5),
    ("R4", "4k7", ic1_x + 3.5, ic1_y - 6.5),
    ("R5", "10k", ic1_x + 7.0, ic1_y - 6.5),
]
for rref, rval, rx, ry in res_data:
    add_footprint(board, LIB_SMD_RES, "R_0805_2012Metric", rref, rval, rx, ry, rot=0.0)

# ============================================================
# CONNETTORI PIN HEADER 2.54mm (POSIZIONI CORRETTE AL PIN 1)
# ============================================================
# J2: External Buttons (1x4) - Pin 1 a (7.5, 10.5)
j2 = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J2", "BUTTONS", 7.5, 10.5, rot=0.0)

# J3: OLED Display I2C (1x4) - Pin 1 a (W_PCB - 7.5 = 54.5, 10.5)
j3 = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J3", "OLED_I2C", W_PCB - 7.5, 10.5, rot=0.0)

# J1: Host Interface Arduino Uno Q (2x5) - Pin 1 a (11.5, 23.5)
j1 = add_footprint(board, LIB_CONN_HDR, "PinHeader_2x05_P2.54mm_Vertical", "J1", "HOST_UNO_Q", 11.5, 23.5, rot=0.0)

# J4: Aux Power Rails (2x5) - Pin 1 a (W_PCB - 14.04 = 47.96, 23.5)
j4 = add_footprint(board, LIB_CONN_HDR, "PinHeader_2x05_P2.54mm_Vertical", "J4", "POWER_RAILS", W_PCB - 14.04, 23.5, rot=0.0)

# J5: Speaker OUT (1x2 Verticale) - Pin 1 a (16.5, 41.5)
j5 = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x02_P2.54mm_Vertical", "J5", "SPEAKER", 16.5, 41.5, rot=0.0)

# J6: Microphone IN (1x3 Verticale) - Pin 1 a (34.0, 40.2)
j6 = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x03_P2.54mm_Vertical", "J6", "MIC_IN", 34.0, 40.2, rot=0.0)

# ============================================================
# SERIGRAFIA PROFESSIONALE STILE ARDUINO UNO (ALLINEATA AI PAD)
# ============================================================
print("Applicazione serigrafia stile Arduino...")

# 1. INTESTAZIONE DELLA SCHEDA
add_silk_text(board, "SENSE V01", CX, 2.8, size_mm=1.4, thickness_mm=0.20, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "ARDUINO UNO Q INTERFACE & I2C HUB", CX, 4.8, size_mm=0.75, thickness_mm=0.12, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 7.0, 5.8, W_PCB - 7.0, 5.8, width_mm=0.18)

# 2. SEZIONE J2: PULSANTI ESTERNI (1x4)
add_silk_box(board, 3.5, 6.8, 22.5, 20.0, width_mm=0.14)
add_silk_text(board, "BUTTONS", 13.0, 7.9, size_mm=0.75, thickness_mm=0.14, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 4.0, 8.8, 22.0, 8.8, width_mm=0.12)

j2_labels = [("1", "GND"), ("2", "UP (D2)"), ("3", "DOWN (D3)"), ("4", "ENTER (D4)")]
for pad_num, lbl in j2_labels:
    px, py = get_pad_pos_mm(j2, pad_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.5, py - 0.35, size_mm=0.72, thickness_mm=0.12, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 3. SEZIONE J3: DISPLAY OLED I2C (1x4)
add_silk_box(board, W_PCB - 22.5, 6.8, W_PCB - 3.5, 20.0, width_mm=0.14)
add_silk_text(board, "OLED (CH0)", W_PCB - 13.0, 7.9, size_mm=0.75, thickness_mm=0.14, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, W_PCB - 22.0, 8.8, W_PCB - 4.0, 8.8, width_mm=0.12)

j3_labels = [("1", "GND"), ("2", "+3.3V"), ("3", "SCL (0)"), ("4", "SDA (0)")]
for pad_num, lbl in j3_labels:
    px, py = get_pad_pos_mm(j3, pad_num)
    add_silk_line(board, px - 1.3, py, px - 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px - 2.5, py - 0.35, size_mm=0.72, thickness_mm=0.12, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)

# 4. SEZIONE J1: ARDUINO UNO Q INTERFACE (2x5)
add_silk_box(board, 2.5, 20.2, 23.0, 35.5, width_mm=0.14)
add_silk_text(board, "ARDUINO INTERFACE", 12.75, 21.3, size_mm=0.70, thickness_mm=0.13, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 3.0, 22.2, 22.5, 22.2, width_mm=0.12)

j1_pin_map = [
    ("1", "GND",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("3", "+3V3", -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("5", "D3",   -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("7", "D9",   -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("9", "SDA",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("2", "+5V",  +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("4", "D2",   +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("6", "D4",   +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("8", "A0",   +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("10", "SCL", +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT)
]
for pad_num, lbl, off_x, align in j1_pin_map:
    px, py = get_pad_pos_mm(j1, pad_num)
    add_silk_text(board, lbl, px + off_x, py - 0.35, size_mm=0.70, thickness_mm=0.12, hjust=align)

# 5. SEZIONE J4: FREE POWER RAILS (2x5)
add_silk_box(board, W_PCB - 23.0, 20.2, W_PCB - 2.5, 35.5, width_mm=0.14)
add_silk_text(board, "POWER RAILS", W_PCB - 12.75, 21.3, size_mm=0.70, thickness_mm=0.13, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, W_PCB - 22.5, 22.2, W_PCB - 3.0, 22.2, width_mm=0.12)

j4_pin_map = [
    ("1", "+5V",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("3", "+5V",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("5", "+5V",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("7", "GND",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("9", "GND",  -2.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("2", "+3V3", +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("4", "+3V3", +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("6", "+3V3", +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("8", "GND",  +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("10", "GND", +2.2, pcbnew.GR_TEXT_H_ALIGN_LEFT)
]
for pad_num, lbl, off_x, align in j4_pin_map:
    px, py = get_pad_pos_mm(j4, pad_num)
    add_silk_text(board, lbl, px + off_x, py - 0.35, size_mm=0.70, thickness_mm=0.12, hjust=align)

# 6. SEZIONE AUDIO IN BASSO: J5 (SPEAKER) & J6 (MIC)
# J5: Speaker (1x2 verticale)
add_silk_box(board, 11.0, 37.8, 25.5, 47.5, width_mm=0.14)
add_silk_text(board, "SPEAKER", 18.25, 38.9, size_mm=0.70, thickness_mm=0.13, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 11.5, 39.8, 25.0, 39.8, width_mm=0.12)

j5_labels = [("1", "SPK+"), ("2", "GND")]
for pad_num, lbl in j5_labels:
    px, py = get_pad_pos_mm(j5, pad_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.5, py - 0.35, size_mm=0.70, thickness_mm=0.12, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# J6: Microphone (1x3 verticale)
add_silk_box(board, 28.5, 36.8, 49.5, 48.2, width_mm=0.14)
add_silk_text(board, "MIC (ANALOG)", 39.0, 37.9, size_mm=0.70, thickness_mm=0.13, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 29.0, 38.8, 49.0, 38.8, width_mm=0.12)

j6_labels = [("1", "VCC (3V3)"), ("2", "GND"), ("3", "A0 (OUT)")]
for pad_num, lbl in j6_labels:
    px, py = get_pad_pos_mm(j6, pad_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.5, py - 0.35, size_mm=0.70, thickness_mm=0.12, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 7. SEZIONE CENTRALE: TCA9548A & PULL-UP
add_silk_box(board, CX - 9.5, ic1_y - 9.0, CX + 9.5, ic1_y + 7.5, width_mm=0.12)
add_silk_text(board, "PULL-UP 4.7k (SDA/SCL)", CX, ic1_y - 8.0, size_mm=0.60, thickness_mm=0.10, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "TCA9548A I2C MUX (0x70)", CX, ic1_y + 6.2, size_mm=0.68, thickness_mm=0.11, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "C1 100nF", c1_x + 1.2, c1_y - 0.4, size_mm=0.55, thickness_mm=0.09, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# Footer minimale
add_silk_text(board, "SENSE V01  *  2026", CX, H_PCB - 1.5, size_mm=0.60, thickness_mm=0.10, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# ============================================================
# COPPER POUR (GND Plane) su F.Cu e B.Cu
# ============================================================
print("Applicazione GND Plane...")
for layer_name in ["F.Cu", "B.Cu"]:
    zone = pcbnew.ZONE(board)
    zone.SetLayer(board.GetLayerID(layer_name))
    zone.SetNet(net_gnd)
    zone.SetIsRuleArea(False)
    zone.SetLocalClearance(mm(0.3))
    zone.SetMinThickness(mm(0.25))

    outline = zone.Outline()
    outline.NewOutline()
    margin = 0.3
    outline.Append(mm(margin), mm(margin))
    outline.Append(mm(W_PCB - margin), mm(margin))
    outline.Append(mm(W_PCB - margin), mm(H_PCB - margin))
    outline.Append(mm(margin), mm(H_PCB - margin))
    board.Add(zone)

print(f"Salvataggio board in: {PCB_FILE}")
board.Save(PCB_FILE)

# Progetto KiCad
pro_data = {
    "board": {"3dviewports": [], "design_settings": {}, "layer_presets": [], "viewports": []},
    "boards": [],
    "cvpcb": {"equivalence_files": []},
    "erc": {"erc_exclusions": [], "meta": {"version": 0}},
    "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
    "meta": {"filename": "SENSE_V01.kicad_pro", "version": 1},
    "net_settings": {
        "classes": [{
            "bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "name": "Default", "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.25, "via_diameter": 1.6, "via_drill": 0.8, "wire_width": 6
        }],
        "meta": {"version": 3},
        "net_colors": {}
    },
    "pcbnew": {"last_paths": {"gencad": "", "idf": "", "netlist": "", "specctra_dsn": "", "step": "", "vmrl": ""}, "page_layout_descr_file": ""},
    "schematic": {"annotate_start_num": 0, "bom_export_filename": "", "bus_alias_collapse": False, "connection_grid_size": 50, "drawing": {}, "legacy_lib_dir": "", "legacy_lib_list": [], "meta": {"version": 1}, "net_format_name": ""},
    "sheets": [],
    "text_variables": {}
}
with open(PRO_FILE, "w", encoding="utf-8") as f:
    json.dump(pro_data, f, indent=2)

print("Rigenerazione completata con successo!")
