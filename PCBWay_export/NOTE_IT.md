# SENSE V02 - Note di ordine e montaggio (IT)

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
