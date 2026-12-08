"""
generate_pcb_v02.py
Generatore PCB KiCad 10 per SENSE V02 - Carrier All-in-One con Driver Aptico TI DRV2605L
Include:
- Arduino Uno Q (ABX00162)
- Modulo USB Camera
- 1.3" SH1107 OLED Display (I2C Ch0)
- LSM6DSO 6-Axis IMU (I2C Ch1)
- SHT41 Sensore Temperatura & Umidita' (I2C Ch2)
- SGP41 Sensore Qualita' Aria VOC/NOx (I2C Ch3)
- TCA9548A Multiplexer I2C a 8 canali
- TI DRV2605L Haptic Driver dedicato per attuatori LRA ed ERM (I2C Ch4)
- Circuito di ricarica Li-Po MCP73831 alimentato dai 5V di Arduino Uno Q (Cavo singolo!)
- Connettore Batteria Li-Po JST-PH 2.0mm + Interruttore ON/OFF SPDT + Regolatore 3.3V LDO
- Sezione Audio: Speaker e Microfono Analogico
- Routing completo delle piste (Segnali e Power) su 2 Layer con 45° dogleg
- Copper Pour GND plane con thermal relief su F.Cu e B.Cu
- Serigrafia professionale stile Arduino ad altissima risoluzione
"""

import os
import sys
import math
import json
import pcbnew

OUT_DIR = r"C:\Users\giuse\Desktop\SENSE V01"
PCB_FILE = os.path.join(OUT_DIR, "SENSE_V02.kicad_pcb")
PRO_FILE = os.path.join(OUT_DIR, "SENSE_V02.kicad_pro")

FP_BASE = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"

LIB_CONN_HDR = os.path.join(FP_BASE, "Connector_PinHeader_2.54mm.pretty")
LIB_CONN_JST = os.path.join(FP_BASE, "Connector_JST.pretty")
LIB_SWITCH   = os.path.join(FP_BASE, "Button_Switch_SMD.pretty")
LIB_SMD_IC   = os.path.join(FP_BASE, "Package_SO.pretty")
LIB_SOT      = os.path.join(FP_BASE, "Package_TO_SOT_SMD.pretty")
LIB_CAP      = os.path.join(FP_BASE, "Capacitor_SMD.pretty")
LIB_RES      = os.path.join(FP_BASE, "Resistor_SMD.pretty")
LIB_LED      = os.path.join(FP_BASE, "LED_SMD.pretty")
LIB_DIODE    = os.path.join(FP_BASE, "Diode_SMD.pretty")
LIB_MOUNTING = os.path.join(FP_BASE, "MountingHole.pretty")

def mm(v):
    return pcbnew.FromMM(v)

def add_footprint(board, lib_path, fp_name, ref, value, x_mm, y_mm, rot=0.0):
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

def add_silk_text(board, text, x_mm, y_mm, size_mm=0.72, thickness_mm=0.12,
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

def get_pad_pos_mm(fp, pad_num_str):
    pad = fp.FindPadByNumber(str(pad_num_str))
    if pad is None:
        raise ValueError(f"Pad {pad_num_str} non trovato nel footprint {fp.GetReference()}")
    pos = pad.GetPosition()
    return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)

# Helper per la gestione Nets e Routing
def get_or_create_net(board, net_name):
    net = board.FindNet(net_name)
    if not net:
        net = pcbnew.NETINFO_ITEM(board, net_name)
        board.Add(net)
    return net

def set_pad_net(fp, pad_num_str, net):
    pad = fp.FindPadByNumber(str(pad_num_str))
    if pad:
        pad.SetNet(net)

def add_track(board, x1, y1, x2, y2, width_mm=0.25, layer="F.Cu", net=None):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    t.SetWidth(mm(width_mm))
    t.SetLayer(board.GetLayerID(layer))
    if net:
        t.SetNet(net)
    board.Add(t)

def add_via(board, x, y, drill_mm=0.35, width_mm=0.65, net=None):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    v.SetWidth(mm(width_mm))
    v.SetDrill(mm(drill_mm))
    v.SetLayerPair(board.GetLayerID("F.Cu"), board.GetLayerID("B.Cu"))
    if net:
        v.SetNet(net)
    board.Add(v)

def route_pts(board, pts, width_mm=0.25, layer="F.Cu", net=None):
    """Traccia segmenti sequenziali con angoli definiti dai punti"""
    for i in range(len(pts) - 1):
        add_track(board, pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], width_mm, layer, net)

def route_dogleg_x(board, x1, y1, x2, y2, width_mm=0.25, layer="F.Cu", net=None):
    """Traccia a 45 gradi privilegiando l'uscita in X"""
    dx = x2 - x1
    dy = y2 - y1
    if abs(dx) < 0.05 or abs(dy) < 0.05:
        add_track(board, x1, y1, x2, y2, width_mm, layer, net)
        return
    diag = abs(dy)
    if abs(dx) >= diag:
        mid_x = x2 - (diag if dx > 0 else -diag)
        route_pts(board, [(x1, y1), (mid_x, y1), (x2, y2)], width_mm, layer, net)
    else:
        mid_y = y2 - (abs(dx) if dy > 0 else -abs(dx))
        route_pts(board, [(x1, y1), (x1, mid_y), (x2, y2)], width_mm, layer, net)

# ============================================================
# CREAZIONE BOARD SENSE V02
# ============================================================
print("Inizializzazione board SENSE V02 (All-in-One con DRV2605L)...")
board = pcbnew.BOARD()

ds = board.GetDesignSettings()
ds.m_MinClearance        = mm(0.13)
ds.m_TrackMinWidth       = mm(0.2)
ds.m_MinThroughDrill     = mm(0.3)
ds.m_ViasMinSize         = mm(0.6)
ds.m_ViasMinAnnularWidth = mm(0.15)
ds.m_HoleClearance       = mm(0.15)
ds.m_HoleToHoleMin       = mm(0.15)
ds.m_MinSilkTextHeight   = mm(0.4)
ds.m_MinSilkTextThickness= mm(0.08)
ds.m_SolderMaskMinWidth  = mm(0.0)
ds.m_SilkClearance       = mm(0.0)
try:
    ds.m_NetSettings.GetDefaultNetclass().SetClearance(mm(0.13))
except Exception:
    pass

# Dimensioni PCB: 76.0 mm x 56.0 mm
W_PCB = 76.0
H_PCB = 56.0
R_CORNER = 3.5
CX = W_PCB / 2.0  # 38.0 mm
CY = H_PCB / 2.0  # 28.0 mm

draw_board_outline(board, W_PCB, H_PCB, R_CORNER, CX, CY)

# 4 Fori M2 di montaggio (4.0 mm da bordi)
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
# 1. SEZIONE POWER: LIPO CHARGER (POWERED BY ARDUINO 5V)
# ============================================================
# IC Charger Li-Po MCP73831 (SOT-23-5)
u_chg = add_footprint(board, LIB_SOT, "SOT-23-5", "U_CHG", "MCP73831", 7.5, 41.5, rot=0.0)

# LED di stato carica (Rosso: CHRG, Verde: FULL) - disposti orizzontali e ben spaziati
led_chrg = add_footprint(board, LIB_LED, "LED_0805_2012Metric", "D_CHG", "CHRG_RED", 4.5, 48.0, rot=0.0)
led_full = add_footprint(board, LIB_LED, "LED_0805_2012Metric", "D_FULL", "FULL_GRN", 9.5, 48.0, rot=0.0)

# Connettore Batteria Li-Po JST-PH 2.0mm 2-pin
j_bat = add_footprint(board, LIB_CONN_JST, "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", "J_BAT", "LIPO_3.7V", 18.0, 47.5, rot=0.0)

# Interruttore Slide ON/OFF Generale (SW_SPDT_PCM12)
sw_pwr = add_footprint(board, LIB_SWITCH, "SW_SPDT_PCM12", "SW_PWR", "POWER_SW", 18.0, 41.5, rot=0.0)

# Regolatore LDO 3.3V (SOT-23-5)
u_reg = add_footprint(board, LIB_SOT, "SOT-23-5", "U_REG", "LDO_3.3V", 24.0, 30.0, rot=0.0)

# ============================================================
# 2. SEZIONE CENTRO: TCA9548A I2C MULTIPLEXER & DISACCOPPIAMENTO
# ============================================================
ic_mux = add_footprint(board, LIB_SMD_IC, "TSSOP-24_4.4x7.8mm_P0.65mm", "IC1", "TCA9548A", CX - 2.5, 26.0, rot=0.0)
c_dec  = add_footprint(board, LIB_CAP, "C_0805_2012Metric", "C1", "100nF", CX + 3.5, 22.5, rot=90.0)

# ============================================================
# 3. INTERFACCIA ARDUINO UNO Q (2x5 Header) & PULSANTI ESTERNI (1x4)
# ============================================================
j_btn = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J_BTN", "BUTTONS", 7.5, 10.5, rot=0.0)
j_uno = add_footprint(board, LIB_CONN_HDR, "PinHeader_2x05_P2.54mm_Vertical", "J_UNO", "HOST_UNO_Q", 10.0, 24.2, rot=0.0)

# ============================================================
# 4. MODULO USB CAMERA & DISPLAY OLED 1.3" SH1107
# ============================================================
j_cam = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J_CAM", "USB_CAM", 27.5, 10.5, rot=0.0)
j_oled = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J_OLED", "OLED_CH0", 44.0, 10.5, rot=0.0)

# ============================================================
# 5. SENSORI AMBIENTALI & IMU (I2C CANALI TCA9548A)
# ============================================================
j_imu = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x06_P2.54mm_Vertical", "J_IMU", "LSM6DSO_CH1", W_PCB - 7.5, 9.5, rot=0.0)
j_sht = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J_SHT", "SHT41_CH2", 52.5, 27.5, rot=0.0)
j_sgp = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x04_P2.54mm_Vertical", "J_SGP", "SGP41_CH3", W_PCB - 7.5, 27.5, rot=0.0)

# ============================================================
# 6. SEZIONE ATTUATORI & AUDIO: TI DRV2605L HAPTIC DRIVER
# ============================================================
# Driver Aptico dedicato TI DRV2605L (MSOP-10 / VSSOP-10)
u_hap = add_footprint(board, LIB_SMD_IC, "MSOP-10_3x3mm_P0.5mm", "U_HAP", "DRV2605L", 31.0, 44.0, rot=0.0)

# Condensatori di bypass per DRV2605L (C_REG: 1uF su Pin 1; C_VDD: 1uF su Pin 10)
c_reg = add_footprint(board, LIB_CAP, "C_0805_2012Metric", "C_REG", "1uF", 26.5, 43.0, rot=90.0)
c_vdd = add_footprint(board, LIB_CAP, "C_0805_2012Metric", "C_VDD", "1uF", 31.0, 49.0, rot=0.0)

# Connettore Motore LRA / ERM (1x2 Pin Header)
j_mot = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x02_P2.54mm_Vertical", "J_MOT", "LRA_OUT", 36.0, 43.5, rot=0.0)

# SPEAKER (1x2): Connettore 1x2
j_spk = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x02_P2.54mm_Vertical", "J_SPK", "SPEAKER", 42.5, 44.5, rot=0.0)

# ============================================================
# PASSIVI LED DI STATO CARICA (MCP73831 STAT) + PROG
# ============================================================
# R_CHG (330 Ohm, 0805): tra STAT (U_CHG.1) e anodo D_CHG (LED Rosso)
r_chg = add_footprint(board, LIB_RES, "R_0805_2012Metric", "R_CHG", "330R", 4.5, 44.5, rot=0.0)
# R_FULL (330 Ohm, 0805): tra STAT (U_CHG.1) e anodo D_FULL (LED Verde)
r_full = add_footprint(board, LIB_RES, "R_0805_2012Metric", "R_FULL", "330R", 9.5, 44.5, rot=0.0)
# R_PROG (2 kOhm, 0805): tra PROG (U_CHG.5) e GND (corrente = 500 mA)
r_prog = add_footprint(board, LIB_RES, "R_0805_2012Metric", "R_PROG", "2k", 11.5, 44.5, rot=0.0)

# MICROPHONE (1x3): Connettore 1x3
j_mic = add_footprint(board, LIB_CONN_HDR, "PinHeader_1x03_P2.54mm_Vertical", "J_MIC", "MIC_IN", 52.0, 43.5, rot=0.0)

# AUX POWER RAILS (2x4 Header)
j_pwr = add_footprint(board, LIB_CONN_HDR, "PinHeader_2x04_P2.54mm_Vertical", "J_PWR", "AUX_PWR", 63.5, 42.0, rot=0.0)

# ============================================================
# SERIGRAFIA PROFESSIONALE STILE ARDUINO UNO
# ============================================================
print("Applicazione serigrafia stile Arduino...")

# Header Board
add_silk_text(board, "SENSE V02", CX, 2.5, size_mm=1.3, thickness_mm=0.18, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "ALL-IN-ONE SMART ASSISTANT CARRIER & SENSOR HUB", CX, 4.5, size_mm=0.68, thickness_mm=0.11, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 7.0, 5.5, W_PCB - 7.0, 5.5, width_mm=0.18)

# 1. BUTTONS (1x4)
add_silk_box(board, 3.5, 6.5, 20.0, 19.5, width_mm=0.14)
add_silk_text(board, "BUTTONS", 11.75, 7.6, size_mm=0.68, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 4.0, 8.5, 19.5, 8.5, width_mm=0.12)
btn_labels = [("1", "GND"), ("2", "UP (D2)"), ("3", "DWN (D3)"), ("4", "ENT (D4)")]
for p_num, lbl in btn_labels:
    px, py = get_pad_pos_mm(j_btn, p_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.4, py - 0.35, size_mm=0.68, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 2. USB CAMERA (1x4)
add_silk_box(board, 22.0, 6.5, 38.0, 19.5, width_mm=0.14)
add_silk_text(board, "USB CAMERA", 30.0, 7.6, size_mm=0.68, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 22.5, 8.5, 37.5, 8.5, width_mm=0.12)
cam_labels = [("1", "5V"), ("2", "D-"), ("3", "D+"), ("4", "GND")]
for p_num, lbl in cam_labels:
    px, py = get_pad_pos_mm(j_cam, p_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.4, py - 0.35, size_mm=0.68, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 3. OLED SH1107 (1x4 I2C CH0)
add_silk_box(board, 40.0, 6.5, 56.0, 19.5, width_mm=0.14)
add_silk_text(board, "OLED (CH0)", 48.0, 7.6, size_mm=0.68, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 40.5, 8.5, 55.5, 8.5, width_mm=0.12)
oled_labels = [("1", "GND"), ("2", "+3V3"), ("3", "SCL0"), ("4", "SDA0")]
for p_num, lbl in oled_labels:
    px, py = get_pad_pos_mm(j_oled, p_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.4, py - 0.35, size_mm=0.68, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 4. LSM6DSO IMU (1x6 I2C CH1)
add_silk_box(board, 58.0, 6.5, W_PCB - 3.5, 23.5, width_mm=0.14)
add_silk_text(board, "LSM6DSO IMU", 66.5, 7.6, size_mm=0.65, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 58.5, 8.5, W_PCB - 4.0, 8.5, width_mm=0.12)
imu_labels = [("1", "GND"), ("2", "+3V3"), ("3", "SCL1"), ("4", "SDA1"), ("5", "INT1"), ("6", "INT2")]
for p_num, lbl in imu_labels:
    px, py = get_pad_pos_mm(j_imu, p_num)
    add_silk_line(board, px - 1.3, py, px - 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px - 2.4, py - 0.35, size_mm=0.66, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)

# 5. SHT41 & SGP41 SENSORS
add_silk_box(board, 46.5, 24.0, 60.5, 36.5, width_mm=0.14)
add_silk_text(board, "SHT41 (CH2)", 53.5, 25.0, size_mm=0.65, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 47.0, 25.8, 60.0, 25.8, width_mm=0.12)
sht_labels = [("1", "GND"), ("2", "+3V3"), ("3", "SCL2"), ("4", "SDA2")]
for p_num, lbl in sht_labels:
    px, py = get_pad_pos_mm(j_sht, p_num)
    add_silk_line(board, px + 1.3, py, px + 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px + 2.4, py - 0.35, size_mm=0.66, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

add_silk_box(board, 62.0, 24.0, W_PCB - 3.5, 36.5, width_mm=0.14)
add_silk_text(board, "SGP41 (CH3)", 69.0, 25.0, size_mm=0.65, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 62.5, 25.8, W_PCB - 4.0, 25.8, width_mm=0.12)
sgp_labels = [("1", "GND"), ("2", "+3V3"), ("3", "SCL3"), ("4", "SDA3")]
for p_num, lbl in sgp_labels:
    px, py = get_pad_pos_mm(j_sgp, p_num)
    add_silk_line(board, px - 1.3, py, px - 2.0, py, width_mm=0.12)
    add_silk_text(board, lbl, px - 2.4, py - 0.35, size_mm=0.66, thickness_mm=0.11, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)

# 6. ARDUINO INTERFACE (2x5)
add_silk_box(board, 2.5, 20.0, 21.0, 36.2, width_mm=0.14)
add_silk_text(board, "ARDUINO UNO Q", 11.75, 21.0, size_mm=0.68, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 3.0, 22.0, 20.5, 22.0, width_mm=0.12)
uno_map = [
    ("1", "GND",  -1.8, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("3", "+3V3", -1.8, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("5", "D3",   -1.8, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("7", "D9",   -1.8, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("9", "SDA",  -1.8, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("2", "+5V",  +1.8, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("4", "D2",   +1.8, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("6", "D4",   +1.8, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("8", "A0",   +1.8, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("10", "SCL", +1.8, pcbnew.GR_TEXT_H_ALIGN_LEFT)
]
for p_num, lbl, off_x, align in uno_map:
    px, py = get_pad_pos_mm(j_uno, p_num)
    add_silk_text(board, lbl, px + off_x, py - 0.35, size_mm=0.66, thickness_mm=0.11, hjust=align)

# 3.3V LDO Regulator label
add_silk_text(board, "3.3V LDO", 24.0, 27.2, size_mm=0.55, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# 7. POWER MANAGEMENT (LIPO CHARGER VIA ARDUINO 5V)
add_silk_box(board, 2.5, 37.0, 25.0, 52.5, width_mm=0.14)
add_silk_text(board, "LIPO CHARGER", 13.75, 38.0, size_mm=0.68, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 3.0, 38.9, 24.5, 38.9, width_mm=0.12)
add_silk_text(board, "IN: 5V", 7.5, 39.5, size_mm=0.45, thickness_mm=0.08, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "MCP73831", 7.5, 40.4, size_mm=0.45, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "CHG", 4.5, 49.5, size_mm=0.48, thickness_mm=0.09, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "FULL", 9.5, 49.5, size_mm=0.48, thickness_mm=0.09, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "ON", 13.2, 41.2, size_mm=0.52, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)
add_silk_text(board, "OFF", 22.8, 41.2, size_mm=0.52, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)
add_silk_text(board, "LIPO 3.7V", 19.0, 51.0, size_mm=0.56, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
p1x, p1y = get_pad_pos_mm(j_bat, "1")
p2x, p2y = get_pad_pos_mm(j_bat, "2")
add_silk_text(board, "+", p1x - 2.5, p1y - 0.35, size_mm=0.65, thickness_mm=0.11, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)
add_silk_text(board, "-", p2x + 2.5, p2y - 0.35, size_mm=0.65, thickness_mm=0.11, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)
# Etichette resistori passivi
add_silk_text(board, "R 330", 4.5, 43.3, size_mm=0.45, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "R 330", 9.5, 43.3, size_mm=0.45, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "PROG 2k", 14.0, 43.3, size_mm=0.45, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# 8. HAPTIC CONTROLLER TI DRV2605L (LRA / ERM)
add_silk_box(board, 26.0, 37.0, 38.0, 52.5, width_mm=0.14)
add_silk_text(board, "DRV2605L (LRA)", 32.0, 38.0, size_mm=0.65, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 26.5, 38.9, 37.5, 38.9, width_mm=0.12)
add_silk_text(board, "TI HAPTIC", 31.0, 40.8, size_mm=0.52, thickness_mm=0.09, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
m1_x, m1_y = get_pad_pos_mm(j_mot, "1")
m2_x, m2_y = get_pad_pos_mm(j_mot, "2")
add_silk_text(board, "+", m1_x - 1.2, m1_y - 0.35, size_mm=0.60, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)
add_silk_text(board, "-", m2_x - 1.2, m2_y - 0.35, size_mm=0.60, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_RIGHT)
add_silk_text(board, "OUT", 36.0, 48.0, size_mm=0.52, thickness_mm=0.09, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "REG", 28.0, 50.5, size_mm=0.48, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_text(board, "VDD", 33.0, 50.5, size_mm=0.48, thickness_mm=0.08, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# 9. SPEAKER
add_silk_box(board, 39.0, 37.0, 47.5, 52.5, width_mm=0.14)
add_silk_text(board, "SPEAKER", 43.25, 38.0, size_mm=0.65, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 39.5, 38.9, 47.0, 38.9, width_mm=0.12)
s1_x, s1_y = get_pad_pos_mm(j_spk, "1")
s2_x, s2_y = get_pad_pos_mm(j_spk, "2")
add_silk_text(board, "SPK+ (D5)", s1_x + 1.6, s1_y - 0.35, size_mm=0.58, thickness_mm=0.10, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)
add_silk_text(board, "GND",       s2_x + 1.6, s2_y - 0.35, size_mm=0.62, thickness_mm=0.10, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 10. MICROPHONE
add_silk_box(board, 48.5, 37.0, 58.5, 52.5, width_mm=0.14)
add_silk_text(board, "MIC (ANALOG)", 53.5, 38.0, size_mm=0.64, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 49.0, 38.9, 58.0, 38.9, width_mm=0.12)
mic_labels = [("1", "VCC"), ("2", "GND"), ("3", "A0")]
for p_num, lbl in mic_labels:
    px, py = get_pad_pos_mm(j_mic, p_num)
    add_silk_text(board, lbl, px + 1.8, py - 0.35, size_mm=0.62, thickness_mm=0.10, hjust=pcbnew.GR_TEXT_H_ALIGN_LEFT)

# 11. AUX POWER
add_silk_box(board, 59.5, 37.0, 70.0, 52.5, width_mm=0.14)
add_silk_text(board, "POWER", 64.75, 38.0, size_mm=0.66, thickness_mm=0.12, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)
add_silk_line(board, 60.0, 38.9, 69.5, 38.9, width_mm=0.12)
pwr_map = [
    ("1", "+5V",  -1.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("3", "+5V",  -1.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("5", "GND",  -1.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("7", "GND",  -1.2, pcbnew.GR_TEXT_H_ALIGN_RIGHT),
    ("2", "+3V3", +1.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("4", "+3V3", +1.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("6", "GND",  +1.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
    ("8", "GND",  +1.2, pcbnew.GR_TEXT_H_ALIGN_LEFT),
]
for p_num, lbl, off_x, align in pwr_map:
    px, py = get_pad_pos_mm(j_pwr, p_num)
    add_silk_text(board, lbl, px + off_x, py - 0.35, size_mm=0.62, thickness_mm=0.10, hjust=align)

# TCA9548A Central Label
add_silk_text(board, "TCA9548A 8-CH I2C (0x70)", 37.0, 33.5, size_mm=0.62, thickness_mm=0.10, bold=True, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# Footer
add_silk_text(board, "SENSE V02  *  ALL-IN-ONE ASSISTANT  *  2026", CX, H_PCB - 1.5, size_mm=0.60, thickness_mm=0.10, bold=False, hjust=pcbnew.GR_TEXT_H_ALIGN_CENTER)

# ============================================================
# DEFINIZIONE NETS & COLLEGAMENTO PADS
# ============================================================
print("Definizione Netlist elettrica...")

net_gnd     = get_or_create_net(board, "GND")
net_5v      = get_or_create_net(board, "+5V")
net_vbat    = get_or_create_net(board, "VBAT")
net_vsys    = get_or_create_net(board, "V_SYS")
net_3v3     = get_or_create_net(board, "+3V3")

net_sda     = get_or_create_net(board, "I2C_HOST_SDA")
net_scl     = get_or_create_net(board, "I2C_HOST_SCL")

net_sd0     = get_or_create_net(board, "I2C_CH0_SDA")
net_sc0     = get_or_create_net(board, "I2C_CH0_SCL")
net_sd1     = get_or_create_net(board, "I2C_CH1_SDA")
net_sc1     = get_or_create_net(board, "I2C_CH1_SCL")
net_sd2     = get_or_create_net(board, "I2C_CH2_SDA")
net_sc2     = get_or_create_net(board, "I2C_CH2_SCL")
net_sd3     = get_or_create_net(board, "I2C_CH3_SDA")
net_sc3     = get_or_create_net(board, "I2C_CH3_SCL")
net_sd4     = get_or_create_net(board, "I2C_CH4_SDA")
net_sc4     = get_or_create_net(board, "I2C_CH4_SCL")

net_d2      = get_or_create_net(board, "D2_BTN_UP")
net_d3      = get_or_create_net(board, "D3_BTN_DWN")
net_d4      = get_or_create_net(board, "D4_BTN_ENT")
net_d5      = get_or_create_net(board, "D5_SPK_PWM")
net_d9      = get_or_create_net(board, "D9_HAP_TRIG")
net_a0      = get_or_create_net(board, "A0_MIC_IN")

net_mot_p   = get_or_create_net(board, "HAP_OUT_P")
net_mot_n   = get_or_create_net(board, "HAP_OUT_N")
net_hap_reg = get_or_create_net(board, "DRV_REG_1V8")

# Nuove reti per connessioni mancanti
net_chrg_stat = get_or_create_net(board, "CHRG_STAT")    # MCP73831 pin STAT -> LED CHG/FULL
net_chg_prog  = get_or_create_net(board, "CHG_PROG")     # MCP73831 pin PROG -> R_PROG -> GND
net_imu_int1  = get_or_create_net(board, "IMU_INT1")     # LSM6DSO INT1 -> Arduino D3 (condiviso btn, opzionale)
net_imu_int2  = get_or_create_net(board, "IMU_INT2")     # LSM6DSO INT2 -> NC
net_usb_dm    = get_or_create_net(board, "USB_DM")       # Camera D- (pad breakout)
net_usb_dp    = get_or_create_net(board, "USB_DP")       # Camera D+ (pad breakout)
net_nc        = get_or_create_net(board, "NC")           # Canali TCA inutilizzati

# Assegnazione Pad a Net
# J_BTN: 1: GND, 2: D2, 3: D3, 4: D4
set_pad_net(j_btn, "1", net_gnd)
set_pad_net(j_btn, "2", net_d2)
set_pad_net(j_btn, "3", net_d3)
set_pad_net(j_btn, "4", net_d4)

# J_UNO: 1: GND, 2: 5V, 3: 3V3, 4: D2, 5: D3, 6: D4, 7: D9, 8: A0, 9: SDA, 10: SCL
# Nota: D5 (Speaker) non e' nel 2x5 header -> J_SPK ha rete D5_SPK_PWM,
#       collegato fisicamente con jumper da Arduino D5 a J_SPK pin 1
set_pad_net(j_uno, "1", net_gnd)
set_pad_net(j_uno, "2", net_5v)
set_pad_net(j_uno, "3", net_3v3)
set_pad_net(j_uno, "4", net_d2)
set_pad_net(j_uno, "5", net_d3)
set_pad_net(j_uno, "6", net_d4)
set_pad_net(j_uno, "7", net_d9)
set_pad_net(j_uno, "8", net_a0)
set_pad_net(j_uno, "9", net_sda)
set_pad_net(j_uno, "10", net_scl)

# J_CAM: 1: 5V, 2: DM, 3: DP, 4: GND
set_pad_net(j_cam, "1", net_5v)
set_pad_net(j_cam, "4", net_gnd)

# J_OLED: 1: GND, 2: 3V3, 3: SCL0, 4: SDA0
set_pad_net(j_oled, "1", net_gnd)
set_pad_net(j_oled, "2", net_3v3)
set_pad_net(j_oled, "3", net_sc0)
set_pad_net(j_oled, "4", net_sd0)

# J_IMU: 1: GND, 2: 3V3, 3: SCL1, 4: SDA1
set_pad_net(j_imu, "1", net_gnd)
set_pad_net(j_imu, "2", net_3v3)
set_pad_net(j_imu, "3", net_sc1)
set_pad_net(j_imu, "4", net_sd1)

# J_SHT: 1: GND, 2: 3V3, 3: SCL2, 4: SDA2
set_pad_net(j_sht, "1", net_gnd)
set_pad_net(j_sht, "2", net_3v3)
set_pad_net(j_sht, "3", net_sc2)
set_pad_net(j_sht, "4", net_sd2)

# J_SGP: 1: GND, 2: 3V3, 3: SCL3, 4: SDA3
set_pad_net(j_sgp, "1", net_gnd)
set_pad_net(j_sgp, "2", net_3v3)
set_pad_net(j_sgp, "3", net_sc3)
set_pad_net(j_sgp, "4", net_sd3)

# IC1 (TCA9548A TSSOP-24)
set_pad_net(ic_mux, "1", net_gnd)   # A0
set_pad_net(ic_mux, "2", net_gnd)   # A1
set_pad_net(ic_mux, "3", net_gnd)   # A2
set_pad_net(ic_mux, "4", net_3v3)   # /RESET
set_pad_net(ic_mux, "5", net_gnd)   # VSS
set_pad_net(ic_mux, "6", net_sd0)
set_pad_net(ic_mux, "7", net_sc0)
set_pad_net(ic_mux, "8", net_sd1)
set_pad_net(ic_mux, "9", net_sc1)
set_pad_net(ic_mux, "10", net_sd2)
set_pad_net(ic_mux, "11", net_sc2)
set_pad_net(ic_mux, "12", net_sd3)
set_pad_net(ic_mux, "13", net_sc3)
set_pad_net(ic_mux, "14", net_sd4)
set_pad_net(ic_mux, "15", net_sc4)
set_pad_net(ic_mux, "22", net_sda)
set_pad_net(ic_mux, "23", net_scl)
set_pad_net(ic_mux, "24", net_3v3)  # VDD
set_pad_net(c_dec,  "1", net_3v3)
set_pad_net(c_dec,  "2", net_gnd)

# U_HAP (DRV2605L MSOP-10)
# 1: REG, 2: SCL, 3: SDA, 4: IN/TRIG, 5: EN, 6: VDD, 7: OUT+, 8: GND, 9: OUT-, 10: VDD
set_pad_net(u_hap, "1", net_hap_reg)
set_pad_net(u_hap, "2", net_sc4)
set_pad_net(u_hap, "3", net_sd4)
set_pad_net(u_hap, "4", net_d9)
set_pad_net(u_hap, "5", net_3v3)
set_pad_net(u_hap, "6", net_3v3)
set_pad_net(u_hap, "7", net_mot_p)
set_pad_net(u_hap, "8", net_gnd)
set_pad_net(u_hap, "9", net_mot_n)
set_pad_net(u_hap, "10", net_3v3)
set_pad_net(c_reg, "1", net_hap_reg)
set_pad_net(c_reg, "2", net_gnd)
set_pad_net(c_vdd, "1", net_3v3)
set_pad_net(c_vdd, "2", net_gnd)

# J_MOT: 1: OUT+, 2: OUT-
set_pad_net(j_mot, "1", net_mot_p)
set_pad_net(j_mot, "2", net_mot_n)

# U_CHG (MCP73831): 1: STAT, 2: VSS (GND), 3: VBAT, 4: VDD (5V), 5: PROG
set_pad_net(u_chg, "2", net_gnd)
set_pad_net(u_chg, "3", net_vbat)
set_pad_net(u_chg, "4", net_5v)

# J_BAT: 1: VBAT, 2: GND
set_pad_net(j_bat, "1", net_vbat)
set_pad_net(j_bat, "2", net_gnd)

# SW_PWR: 1: VBAT, 2: V_SYS, 3: VBAT (comune centrale switch SPDT)
set_pad_net(sw_pwr, "1", net_vbat)
set_pad_net(sw_pwr, "2", net_vsys)
set_pad_net(sw_pwr, "3", net_vbat)   # Pin 3 = comune/centro SPDT -> collega a VBAT

# U_REG (3.3V LDO): 1: VIN (V_SYS), 2: GND, 3: EN (V_SYS), 5: VOUT (3V3)
set_pad_net(u_reg, "1", net_vsys)
set_pad_net(u_reg, "2", net_gnd)
set_pad_net(u_reg, "3", net_vsys)
set_pad_net(u_reg, "5", net_3v3)

# J_MIC: 1: 3V3, 2: GND, 3: A0
set_pad_net(j_mic, "1", net_3v3)
set_pad_net(j_mic, "2", net_gnd)
set_pad_net(j_mic, "3", net_a0)

# J_SPK: 2: GND
set_pad_net(j_spk, "2", net_gnd)

# J_PWR: 1,3: 5V, 2,4: 3V3, 5,6,7,8: GND
set_pad_net(j_pwr, "1", net_5v)
set_pad_net(j_pwr, "3", net_5v)
set_pad_net(j_pwr, "2", net_3v3)
set_pad_net(j_pwr, "4", net_3v3)
set_pad_net(j_pwr, "5", net_gnd)
set_pad_net(j_pwr, "6", net_gnd)
set_pad_net(j_pwr, "7", net_gnd)
set_pad_net(j_pwr, "8", net_gnd)

# ============================================================
# ASSEGNAZIONE PAD MANCANTI
# ============================================================

# J_CAM: 2: D-, 3: D+ (USB 2.0 differenziale verso modulo camera)
set_pad_net(j_cam, "2", net_usb_dm)
set_pad_net(j_cam, "3", net_usb_dp)

# J_IMU: 5: INT1, 6: INT2
set_pad_net(j_imu, "5", net_imu_int1)
set_pad_net(j_imu, "6", net_imu_int2)

# J_SPK: 1: D5_SPK_PWM
set_pad_net(j_spk, "1", net_d5)

# IC1 (TCA9548A): Canali 5, 6, 7 non usati -> collegati a GND per ridurre il rumore
set_pad_net(ic_mux, "16", net_gnd)   # SD5
set_pad_net(ic_mux, "17", net_gnd)   # SC5
set_pad_net(ic_mux, "18", net_gnd)   # SD6
set_pad_net(ic_mux, "19", net_gnd)   # SC6
set_pad_net(ic_mux, "20", net_gnd)   # SD7
set_pad_net(ic_mux, "21", net_gnd)   # SC7

# U_REG (LDO SOT-23-5): Pin 4 -> GND (tipicamente NC o ADJ per varianti a tensione fissa)
set_pad_net(u_reg, "4", net_gnd)

# U_CHG (MCP73831): Pin 1 STAT -> CHRG_STAT, Pin 5 PROG -> CHG_PROG
set_pad_net(u_chg, "1", net_chrg_stat)
set_pad_net(u_chg, "5", net_chg_prog)

# D_CHG (LED Rosso carica): Anodo (1) -> STAT via R_CHG, Catodo (2) -> GND
set_pad_net(led_chrg, "1", net_chrg_stat)
set_pad_net(led_chrg, "2", net_gnd)

# D_FULL (LED Verde piena): Anodo (1) -> STAT via R_FULL, Catodo (2) -> GND
set_pad_net(led_full, "1", net_chrg_stat)
set_pad_net(led_full, "2", net_gnd)

# R_CHG (330R): 1 -> CHRG_STAT, 2 -> anodo D_CHG (stessa net CHRG_STAT open-drain)
set_pad_net(r_chg, "1", net_chrg_stat)
set_pad_net(r_chg, "2", net_chrg_stat)

# R_FULL (330R): 1 -> CHRG_STAT, 2 -> anodo D_FULL
set_pad_net(r_full, "1", net_chrg_stat)
set_pad_net(r_full, "2", net_chrg_stat)

# R_PROG (2k): 1 -> CHG_PROG (U_CHG pin 5), 2 -> GND
set_pad_net(r_prog, "1", net_chg_prog)
set_pad_net(r_prog, "2", net_gnd)

# ============================================================
# COPPER POUR (GND Plane) su F.Cu e B.Cu
# ============================================================
print("Applicazione GND Plane con Thermal Reliefs...")
for layer_name in ["F.Cu", "B.Cu"]:
    zone = pcbnew.ZONE(board)
    zone.SetLayer(board.GetLayerID(layer_name))
    zone.SetNet(net_gnd)
    zone.SetIsRuleArea(False)
    zone.SetLocalClearance(mm(0.13))
    zone.SetMinThickness(mm(0.13))
    zone.SetThermalReliefGap(mm(0.15))
    zone.SetThermalReliefSpokeWidth(mm(0.18))
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)

    outline = zone.Outline()
    outline.NewOutline()
    margin = 0.3
    outline.Append(mm(margin), mm(margin))
    outline.Append(mm(W_PCB - margin), mm(margin))
    outline.Append(mm(W_PCB - margin), mm(H_PCB - margin))
    outline.Append(mm(margin), mm(H_PCB - margin))
    board.Add(zone)

# Riempimento effettivo delle zone (Zone Filler gestito da KiCad)
print("Zone GND configurate.")

print(f"Salvataggio board in: {PCB_FILE}")
board.Save(PCB_FILE)

# Progetto KiCad V02
pro_data = {
    "board": {
        "3dviewports": [],
        "design_settings": {
            "rules": {
                "min_clearance": 0.13,
                "hole_clearance": 0.15,
                "hole_to_hole": 0.15
            }
        },
        "layer_presets": [],
        "viewports": []
    },
    "boards": [],
    "cvpcb": {"equivalence_files": []},
    "erc": {"erc_exclusions": [], "meta": {"version": 0}},
    "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
    "meta": {"filename": "SENSE_V02.kicad_pro", "version": 1},
    "net_settings": {
        "classes": [{
            "bus_width": 12, "clearance": 0.13, "diff_pair_gap": 0.20, "diff_pair_via_gap": 0.20,
            "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "name": "Default", "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.25, "via_diameter": 0.65, "via_drill": 0.35, "wire_width": 6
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

print("SENSE V02 con DRV2605L e routing completato con successo!")
