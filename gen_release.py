import csv, io, os

OUT = r"C:\Users\giuse\Desktop\SENSE V01\PCBWay_export"

# ---------------- CPL (pick & place, solo SMD) ----------------
with open(os.path.join(OUT, "pos_raw.csv"), newline="") as f:
    rows = list(csv.DictReader(f))

with open(os.path.join(OUT, "CPL_PCBWay.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in rows:
        w.writerow([r["Ref"], r["PosX"], r["PosY"],
                    r["Side"].capitalize(), r["Rot"]])

# ---------------- BOM ----------------
BOM = [
    # Comment, Designators, Footprint, Qty, Mount, MPN, Manufacturer
    ("Cap 100nF 50V X7R 0805", "C1", "C_0805_2012Metric", 1, "SMD",
     "CL21B104KBCNNNC", "Samsung"),
    ("Cap 100nF 50V X7R 0603", "C_BAT", "C_0603_1608Metric", 1, "SMD",
     "CL10B104KB8NNNC", "Samsung"),
    ("Cap 1uF 10V X5R 0805", "C_REG, C_VDD", "C_0805_2012Metric", 2, "SMD",
     "CL21A105KAQNNNE", "Samsung"),
    ("LED red 0805 (charge)", "D_CHG", "LED_0805_2012Metric", 1, "SMD",
     "LTST-C170KRKT", "Lite-On"),
    ("LED green 0805 (full)", "D_FULL", "LED_0805_2012Metric", 1, "SMD",
     "LTST-C170KGKT", "Lite-On"),
    ("I2C multiplexer 8-ch, TSSOP-24", "IC1", "TSSOP-24_4.4x7.8mm_P0.65mm", 1, "SMD",
     "TCA9548APWR", "Texas Instruments"),
    ("Res 100k 1% 0603", "R_BAT1, R_BAT2", "R_0603_1608Metric", 2, "SMD",
     "RC0603FR-07100KL", "Yageo"),
    ("Res 330R 1% 0805", "R_CHG, R_FULL", "R_0805_2012Metric", 2, "SMD",
     "RC0805FR-07330RL", "Yageo"),
    ("Res 2k 1% 0805 (charge current set)", "R_PROG", "R_0805_2012Metric", 1, "SMD",
     "RC0805FR-072KL", "Yageo"),
    ("Slide switch SPDT SMD (PCM12)", "SW_PWR", "SW_SPDT_PCM12", 1, "SMD",
     "PCM12SMTR", "C&K"),
    ("Li-Po charger 4.2V SOT-23-5 (MUST be -2 suffix = 4.2V)", "U_CHG", "SOT-23-5", 1, "SMD",
     "MCP73831T-2ACI/OT", "Microchip"),
    ("Haptic driver VSSOP-10 (DGS)", "U_HAP", "MSOP-10_3x3mm_P0.5mm", 1, "SMD",
     "DRV2605LDGSR", "Texas Instruments"),
    ("LDO 3.3V 600mA SOT-23-5 (pin4=NC tied to GND on PCB; NO ADJ versions)", "U_REG", "SOT-23-5", 1, "SMD",
     "AP2112K-3.3TRG1", "Diodes Incorporated"),
    ("Conn JST-PH 2P vertical (BAT+ = pin 1)", "J_BAT", "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", 1, "THT",
     "B2B-PH-K-S(LF)(SN)", "JST"),
    ("Pin header 1x02 2.54mm vertical", "J_MOT, J_SPK", "PinHeader_1x02_P2.54mm_Vertical", 2, "THT",
     "TSW-102-07-G-S", "Samtec"),
    ("Pin header 1x03 2.54mm vertical", "J_MIC", "PinHeader_1x03_P2.54mm_Vertical", 1, "THT",
     "TSW-103-07-G-S", "Samtec"),
    ("Pin header 1x04 2.54mm vertical", "J_BTN, J_CAM, J_OLED, J_SHT, J_SGP", "PinHeader_1x04_P2.54mm_Vertical", 5, "THT",
     "TSW-104-07-G-S", "Samtec"),
    ("Pin header 1x06 2.54mm vertical", "J_IMU", "PinHeader_1x06_P2.54mm_Vertical", 1, "THT",
     "TSW-106-07-G-S", "Samtec"),
    ("Pin header 2x04 2.54mm vertical", "J_PWR", "PinHeader_2x04_P2.54mm_Vertical", 1, "THT",
     "TSW-204-07-G-D", "Samtec"),
    ("Pin header 2x05 2.54mm vertical", "J_UNO", "PinHeader_2x05_P2.54mm_Vertical", 1, "THT",
     "TSW-210-07-G-D", "Samtec"),
    ("Pin header 1x01 2.54mm vertical (VBAT sense -> Arduino A1)", "J_VBAT", "PinHeader_1x01_P2.54mm_Vertical", 1, "THT",
     "TSW-101-07-G-S", "Samtec"),
]

with open(os.path.join(OUT, "BOM_PCBWay.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "Quantity", "Mount Type",
                "Manufacturer Part Number", "Manufacturer"])
    for row in BOM:
        w.writerow(row)

smd_qty = sum(r[3] for r in BOM if r[4] == "SMD")
tht_qty = sum(r[3] for r in BOM if r[4] == "THT")
print(f"BOM: {len(BOM)} righe, {smd_qty} SMD + {tht_qty} THT = {smd_qty+tht_qty} componenti")
print(f"CPL: {len(rows)} righe SMD")

# ---------------- Note di montaggio (EN, per PCBWay) ----------------
notes = """SENSE V02 - ASSEMBLY NOTES (PCBWay)
===================================

PCB FABRICATION
- Size: 76 x 56 mm, 2 layers, FR-4 1.6 mm, 1 oz copper.
- Min track/spacing on board: 0.20 mm; copper pour pullback 0.25 mm around
  SMD pads (solder-mask dams >= 0.19 mm everywhere); 2 GND stitching vias added
  (IC1 corner, top area) to keep pour islands connected.
- Min via drill: 0.35 mm.
- Recommended: Lead-free HASL or ENIG, green solder mask, white silkscreen.
- Files: gerber/ = RS-274X (Protel extensions) + Excellon drill (mm, PTH and NPTH separate) + drill maps (PDF).
- Components are on the TOP side ONLY. The bottom paste layer is empty: TOP STENCIL ONLY.

ASSEMBLY
- SMT (top side, 16 parts): see CPL_PCBWay.csv.
- THT (13 parts): J_BAT, J_BTN, J_CAM, J_IMU, J_MIC, J_MOT, J_OLED, J_PWR,
  J_SGP, J_SHT, J_SPK, J_UNO, J_VBAT. FULL TURNKEY: mount ALL THT parts too.
  The customer supplies NOTHING (no consigned parts).
- External modules (Arduino, OLED, sensors, buttons) are NOT part of this
  assembly: they plug into the headers later. Do NOT source them.
- NO DNP: populate every BOM line.

POLARITY / ORIENTATION (CRITICAL)
1) LEDS D_CHG (red) and D_FULL (green), 0805:
   the CATHODE (stripe) of the LED goes to PAD 1 = the side of the footprint
   outline marked with the silk line.
2) U_CHG = MCP73831, SOT-23-5, pin 1 per silkscreen dot.
   ORDERING: must be the 4.2V version -> MCP73831T-2ACI/OT ("-2" suffix).
3) U_REG = 3.3V LDO, SOT-23-5, pin 1 per silkscreen.
   NOTE: pin 4 of this footprint is connected to GND on the PCB.
   Use a fixed 3.3V LDO whose pin 4 is NC (no internal connection),
   e.g. AP2112K-3.3TRG1. Do NOT use adjustable (ADJ) variants.
4) IC1 = TCA9548A (TSSOP-24) and U_HAP = DRV2605L (VSSOP-10 DGS):
   pin 1 per silkscreen dot.
5) SW_PWR = PCM12 slide switch: place as per footprint outline.
6) J_BAT (JST-PH 2P vertical, THT): pin 1 = BAT+ (plus sign on silkscreen).

CHARGE CURRENT
- R_PROG = 2k sets Icharge = 1000V / 2k = 500 mA on U_CHG.
  OK for Li-Po cells >= 500 mAh. For smaller cells, replace R_PROG with
  4.7k (~210 mA) or 10k (~100 mA).

FILES
- gerber/ .............. fabrication data
- BOM_PCBWay.csv ....... bill of materials (Comment, Designator, Footprint, Quantity + extras)
- CPL_PCBWay.csv ....... pick & place, SMD only, top side, mm
- NOTE_IT.md ........... Italian notes for the customer

Generated from KiCad 10. DRC: 0 errors / 0 warnings / 0 unconnected.
"""
with open(os.path.join(OUT, "ASSEMBLY_NOTES.txt"), "w", encoding="utf-8") as f:
    f.write(notes)

# ---------------- Note IT ----------------
it = """# SENSE V02 - Note di ordine e montaggio (IT)

## Ordine su PCBWay
1. Carica `SENSE_V02_Gerber.zip` nel campo Gerber del sito.
2. Specifiche PCB: **76x56 mm, 2 layer, FR-4 1.6mm, 1oz**, verniciatura
   **HASL lead-free** (o ENIG), solder mask **verde**, serigrafia **bianca**.
3. Montaggio SMT (opzionale): carica `BOM_PCBWay.csv` + `CPL_PCBWay.csv`.
   - SMT = 16 componenti lato top (già nel CPL).
   - THT (13: tutti i connettori + J_BAT) → se non ordini il montaggio THT,
     li saldi tu col ferro; sono facilissimi.
4. Se ordini solo la PCB nuda: tutti i pezzi li saldi a mano (i SMD 0603/0805
   si saldano bene con pinza e stagno, tranne TSSOP-24/VSSOP-10 che vogliono
   un po' di pazienza o uno stencil/aria calda).

## Parti critiche - controlla prima dell'ordine
- **U_CHG**: deve essere **MCP73831T-2ACI/OT** — il suffisso **-2 = 4.2V**.
  Versioni -1/-3/-4 sono 4.35/4.40/4.50V e non vanno bene per LiPo classico.
- **U_REG**: LDO 3.3V con **pin 4 = NC** (es. **AP2112K-3.3TRG1**).
  Sulla scheda il pin 4 e' collegato a GND: non usare varianti ADJ.
- **LED D_CHG/D_FULL**: catodo (striscia) sul **pad 1** (lato linea silk).
- **J_BAT**: pin 1 = **+ batteria** (segno + in silk).
- **R_PROG = 2k → corrente di carica 500 mA** (I = 1000V/R).
  Va bene per batterie >= 500 mAh; per batterie piu' piccole usa 4.7k (~210mA)
  o 10k (~100mA) — puoi sostituire il resistore anche dopo.

## Dopo il montaggio - collaudo rapido
1. Visiva polarita' LED, IC, LDO.
2. Applica 5V sul pin +5V di J_UNO, senza batteria: entrambi gli LED devono
   essere spenti; misura +3V3 = 3.3V ±5%.
3. Multimetro a continuita': in una posizione SW_PWR deve esserci continuita'
   tra pad 1 J_BAT (VBAT) e pin 1 U_REG (V_SYS) = posizione **ON** (a sinistra).
   Se continua l'altra posizione, i silk ON/OFF sono scambiati (scrivimi,
   si corregge per il prossimo lotto).
4. Collega batteria LiPo su J_BAT (col filo + sul segno +): LED CHG rosso
   acceso durante la carica, spento a carica completa; LED FULL verde acceso
   a carica completa.
5. Filo da **J_VBAT al pin A1** dell'Arduino (GND e' gia' comune) per la
   misura tensione batteria: `vbat = analogRead(A1) * (5.0/1023.0) * 2.0`.

## Moduli esterni (non in BOM, si saldano/giustano sulle testate)
LSM6DSO (J_IMU), SHT41 (J_SHT), SGP41 (J_SGP), OLED (J_OLED), microfono
(J_MIC), USB camera (J_CAM), bottoni (J_BTN), speaker (J_SPK), LRA (J_MOT),
Arduino Nano/UNO Q (J_UNO), batteria LiPo JST-PH (J_BAT).
"""
with open(os.path.join(OUT, "NOTE_IT.md"), "w", encoding="utf-8") as f:
    f.write(it)

print("file scritti:", sorted(os.listdir(OUT)))
