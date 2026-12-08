import pcbnew
import math

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"

GAP_S = 0.06
GAP_P = 0.15
EDGE_MIN = 0.15
MIN_PIECE = 0.30
SAMPLE = 0.05

MM = pcbnew.ToMM
IU = pcbnew.FromMM


def mm(v):
    return MM(v)


def pt_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def segs_intersect(a1, a2, b1, b2):
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    d1 = cross(b1, b2, a1)
    d2 = cross(b1, b2, a2)
    d3 = cross(a1, a2, b1)
    d4 = cross(a1, a2, b2)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


def seg_seg_dist(a1, a2, b1, b2):
    if segs_intersect(a1, a2, b1, b2):
        return 0.0
    return min(
        pt_seg_dist(a1[0], a1[1], b1[0], b1[1], b2[0], b2[1]),
        pt_seg_dist(a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]),
        pt_seg_dist(b1[0], b1[1], a1[0], a1[1], a2[0], a2[1]),
        pt_seg_dist(b2[0], b2[1], a1[0], a1[1], a2[0], a2[1]),
    )


def pt_rect_dist(px, py, r):
    x0, y0, x1, y1 = r
    if x0 <= px <= x1 and y0 <= py <= y1:
        return 0.0
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def seg_rect_dist(a, b, r):
    x0, y0, x1, y1 = r
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        if seg_seg_dist(a, b, corners[i], corners[(i + 1) % 4]) == 0.0:
            return 0.0
    if pt_rect_dist(a[0], a[1], r) == 0.0 or pt_rect_dist(b[0], b[1], r) == 0.0:
        return 0.0
    return min(pt_rect_dist(a[0], a[1], r), pt_rect_dist(b[0], b[1], r),
               min(seg_seg_dist(a, b, corners[i], corners[(i + 1) % 4]) for i in range(4)))


def rect_rect_dist(r1, r2):
    ax0, ay0, ax1, ay1 = r1
    bx0, by0, bx1, by1 = r2
    dx = max(bx0 - ax1, 0.0, ax0 - bx1)
    dy = max(by0 - ay1, 0.0, ay0 - by1)
    return math.hypot(dx, dy)


def bbox_tuple(bb):
    try:
        return (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))
    except AttributeError:
        x, y = mm(bb.GetX()), mm(bb.GetY())
        return (x, y, x + mm(bb.GetWidth()), y + mm(bb.GetHeight()))


def shape_prims(sh):
    st = sh.GetShape()
    w = mm(sh.GetWidth())
    prims = []
    if st == pcbnew.SHAPE_T_SEGMENT:
        s, e = sh.GetStart(), sh.GetEnd()
        prims.append(('seg', (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), w))
    elif st == pcbnew.SHAPE_T_RECTANGLE:
        s, e = sh.GetStart(), sh.GetEnd()
        prims.append(('rect', (min(mm(s.x), mm(e.x)), min(mm(s.y), mm(e.y)),
                               max(mm(s.x), mm(e.x)), max(mm(s.y), mm(e.y)))))
    elif st == pcbnew.SHAPE_T_CIRCLE:
        c = sh.GetCenter()
        r = mm(sh.GetRadius())
        cx, cy = mm(c.x), mm(c.y)
        n = 32
        for i in range(n):
            a0 = 2 * math.pi * i / n
            a1 = 2 * math.pi * (i + 1) / n
            prims.append(('seg', (cx + r * math.cos(a0), cy + r * math.sin(a0)),
                          (cx + r * math.cos(a1), cy + r * math.sin(a1)), w))
    elif st == pcbnew.SHAPE_T_ARC:
        s, e, c = sh.GetStart(), sh.GetEnd(), sh.GetCenter()
        cx, cy, r = mm(c.x), mm(c.y), mm(sh.GetRadius())
        a0 = math.atan2(mm(s.y) - cy, mm(s.x) - cx)
        a1 = math.atan2(mm(e.y) - cy, mm(e.x) - cx)
        da = a1 - a0
        while da > math.pi:
            da -= 2 * math.pi
        while da < -math.pi:
            da += 2 * math.pi
        n = max(4, int(abs(da) / (math.pi / 16)))
        for i in range(n):
            t0 = a0 + da * i / n
            t1 = a0 + da * (i + 1) / n
            prims.append(('seg', (cx + r * math.cos(t0), cy + r * math.sin(t0)),
                          (cx + r * math.cos(t1), cy + r * math.sin(t1)), w))
    else:
        prims.append(('rect', bbox_tuple(sh.GetBoundingBox())))
    return prims


def prim_point_dist(prim, px, py):
    if prim[0] == 'seg':
        return pt_seg_dist(px, py, prim[1][0], prim[1][1], prim[2][0], prim[2][1]) - prim[3] / 2
    return pt_rect_dist(px, py, prim[1])


def rect_prims_dist(rect, prim):
    if prim[0] == 'seg':
        return seg_rect_dist(prim[1], prim[2], rect) - prim[3] / 2
    return rect_rect_dist(rect, prim[1])


b = pcbnew.LoadBoard(PCB)
SILK = (pcbnew.F_SilkS, pcbnew.B_SilkS)

texts = [d for d in b.GetDrawings() if d.GetClass() == 'PCB_TEXT' and d.GetLayer() in SILK and d.IsVisible()]

# Special case: 'MCP73831' cannot fit above U_CHG at 0.8mm (pads+polygon+IN:5V).
# Relocate below the resistor row (free band y45.4..46.9).
for t in texts:
    if t.GetText() == 'MCP73831' and mm(t.GetPosition().y) < 43.0:
        t.SetPosition(pcbnew.VECTOR2I(IU(7.5), IU(46.15)))
        print("relocated MCP73831 -> (7.5,46.15)")

board_shapes = [d for d in b.GetDrawings() if d.GetClass() == 'PCB_SHAPE' and d.GetLayer() in SILK]
fp_shapes = []
for fp in b.GetFootprints():
    for g in fp.GraphicalItems():
        if g.GetClass() == 'PCB_SHAPE' and g.GetLayer() in SILK:
            fp_shapes.append((fp, g))
pads = []
for fp in b.GetFootprints():
    for pd in fp.Pads():
        pads.append((fp, pd, bbox_tuple(pd.GetBoundingBox())))
edge_prims = []
for d in b.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and d.GetClass() == 'PCB_SHAPE':
        edge_prims.extend(shape_prims(d))
for fp in b.GetFootprints():
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.Edge_Cuts and g.GetClass() == 'PCB_SHAPE':
            edge_prims.extend(shape_prims(g))


def tb(t):
    return bbox_tuple(t.GetBoundingBox())


def fp_prims_list():
    out = []
    for fp in b.GetFootprints():
        for g in fp.GraphicalItems():
            if g.GetClass() == 'PCB_SHAPE' and g.GetLayer() in SILK:
                for pr in shape_prims(g):
                    out.append((fp, g, pr, g.GetShape() == pcbnew.SHAPE_T_SEGMENT))
    return out


def board_prims_list():
    out = []
    for sh in b.GetDrawings():
        if sh.GetClass() == 'PCB_SHAPE' and sh.GetLayer() in SILK:
            for pr in shape_prims(sh):
                out.append((sh, pr, sh.GetShape() == pcbnew.SHAPE_T_SEGMENT))
    return out


FP_PR = fp_prims_list()
BD_PR = board_prims_list()

# ------------------------------------------------- diagnostics
print("=== text conflicts (before fix2 moves) ===")
for t in texts:
    rect = tb(t)
    desc = []
    for fp, pd, bb in pads:
        if rect_rect_dist(rect, bb) < GAP_P:
            desc.append("PAD %s-%s" % (fp.GetReference(), pd.GetNumber()))
    for t2 in texts:
        if t2 is t:
            continue
        if rect_rect_dist(rect, tb(t2)) < GAP_S:
            desc.append("TEXT '%s'" % t2.GetText())
    nline = 0
    for fp, g, pr, seg in FP_PR:
        if rect_prims_dist(rect, pr) < GAP_S:
            nline += 1
    for sh, pr, seg in BD_PR:
        if rect_prims_dist(rect, pr) < GAP_S:
            nline += 1
    if nline:
        desc.append("LINES x%d" % nline)
    if desc:
        print("%-20s %s" % (t.GetText(), ", ".join(desc)))

# ------------------------------------------------- stage A: move texts (lines are trimmable -> ignored; circles/non-seg fp -> hard)


def hard_obstacles():
    out = []
    for fp, g, pr, seg in FP_PR:
        if not seg:
            out.append((pr, GAP_S))
    for fp, pd, bb in pads:
        out.append((('rect', bb), GAP_P))
    return out


HARD = hard_obstacles()


def clear_hard(rect, skip_text):
    for pr, need in HARD:
        if rect_prims_dist(rect, pr) < need:
            return False
    for pr in edge_prims:
        if rect_prims_dist(rect, pr) < EDGE_MIN:
            return False
    for t2 in texts:
        if t2 is skip_text:
            continue
        if rect_rect_dist(rect, tb(t2)) < GAP_S:
            return False
    return True


def text_hard_conflicts(t):
    rect = tb(t)
    out = []
    for fp, pd, bb in pads:
        if rect_rect_dist(rect, bb) < GAP_P:
            out.append((('rect', bb), 'PAD %s-%s' % (fp.GetReference(), pd.GetNumber())))
    for fp, g, pr, seg in FP_PR:
        if not seg and rect_prims_dist(rect, pr) < GAP_S:
            out.append((pr, 'FPSHAPE %s' % fp.GetReference()))
    for pr in edge_prims:
        if rect_prims_dist(rect, pr) < EDGE_MIN:
            out.append((pr, 'EDGE'))
    for t2 in texts:
        if t2 is t:
            continue
        if rect_rect_dist(rect, tb(t2)) < GAP_S:
            out.append((('rect', tb(t2)), "TEXT '%s'" % t2.GetText()))
    return out


def move_text(t):
    rect0 = tb(t)
    conflicts = text_hard_conflicts(t)
    if not conflicts:
        return True
    cx, cy = (rect0[0] + rect0[2]) / 2, (rect0[1] + rect0[3]) / 2
    base = set()
    for pr, _ in conflicts:
        if pr[0] == 'seg':
            ox, oy = (pr[1][0] + pr[2][0]) / 2, (pr[1][1] + pr[2][1]) / 2
        else:
            ox, oy = (pr[1][0] + pr[1][2]) / 2, (pr[1][1] + pr[1][3]) / 2
        d = math.hypot(cx - ox, cy - oy)
        if d > 1e-6:
            base.add(round(math.atan2(cy - oy, cx - ox), 3))
    angles = set(base)
    for i in range(32):
        angles.add(round(i * math.pi / 16, 3))
    angles = sorted(angles)
    for mag in (0.1, 0.2, 0.3, 0.4, 0.5, 0.65, 0.8, 1.0, 1.2, 1.4, 1.6, 1.9, 2.2, 2.6, 3.0):
        for a in angles:
            dx, dy = mag * math.cos(a), mag * math.sin(a)
            rect = (rect0[0] + dx, rect0[1] + dy, rect0[2] + dx, rect0[3] + dy)
            if clear_hard(rect, t):
                t.Move(pcbnew.VECTOR2I(IU(dx), IU(dy)))
                return True
    return False


for _ in range(4):
    pending = [(len(text_hard_conflicts(t)), t) for t in texts]
    pending = [(n, t) for n, t in pending if n]
    if not pending:
        break
    pending.sort(key=lambda x: -x[0])
    for _, t in pending:
        if not move_text(t):
            print("!! STUCK:", t.GetText(), [d for _, d in text_hard_conflicts(t)])

# ------------------------------------------------- stage B: trim board lines AND fp segments vs final text rects

def trim_shape_against(sh, parent, obstacles, gap):
    """Trim a SEGMENT shape against obstacles; returns True if modified."""
    if sh.GetShape() != pcbnew.SHAPE_T_SEGMENT:
        return False
    s, e = sh.GetStart(), sh.GetEnd()
    p1, p2 = (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y))
    w = mm(sh.GetWidth())
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if L == 0:
        return False
    thr = w / 2 + gap
    n = max(2, int(L / SAMPLE) + 1)
    mask = []
    for i in range(n):
        tt = i / (n - 1)
        px = p1[0] + (p2[0] - p1[0]) * tt
        py = p1[1] + (p2[1] - p1[1]) * tt
        for ob in obstacles:
            if prim_point_dist(ob, px, py) < thr:
                mask.append((max(0.0, tt - SAMPLE / L), min(1.0, tt + SAMPLE / L)))
                break
    if not mask:
        return False
    mask.sort()
    merged = [list(mask[0])]
    for a, bb in mask[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], bb)
        else:
            merged.append([a, bb])
    pieces = []
    cursor = 0.0
    for a, bb in merged:
        if a - cursor > 1e-9:
            pieces.append((cursor, a))
        cursor = max(cursor, bb)
    if 1.0 - cursor > 1e-9:
        pieces.append((cursor, 1.0))
    keep = [(a, bb) for a, bb in pieces if (bb - a) * L >= MIN_PIECE]
    layer = sh.GetLayer()
    width_iu = sh.GetWidth()
    if parent is None:
        b.Remove(sh)
        adder = b.Add
        ctor = lambda: pcbnew.PCB_SHAPE(b)
    else:
        parent.Remove(sh)
        adder = parent.Add
        ctor = lambda: pcbnew.PCB_SHAPE(parent)
    for a, bb in keep:
        ns = ctor()
        ns.SetShape(pcbnew.SHAPE_T_SEGMENT)
        ns.SetStart(pcbnew.VECTOR2I(IU(p1[0] + (p2[0] - p1[0]) * a), IU(p1[1] + (p2[1] - p1[1]) * a)))
        ns.SetEnd(pcbnew.VECTOR2I(IU(p1[0] + (p2[0] - p1[0]) * bb), IU(p1[1] + (p2[1] - p1[1]) * bb)))
        ns.SetLayer(layer)
        ns.SetWidth(width_iu)
        adder(ns)
    return True


text_rect_obs = [(('rect', tb(t)),) for t in texts]
text_obs = [('rect', tb(t)) for t in texts]

trimmed_bd = 0
trimmed_fp = 0
for sh in list(b.GetDrawings()):
    if sh.GetClass() == 'PCB_SHAPE' and sh.GetLayer() in SILK:
        if trim_shape_against(sh, None, text_obs, GAP_S):
            trimmed_bd += 1
for fp, g in list(fp_shapes):
    if trim_shape_against(g, fp, text_obs, GAP_S):
        trimmed_fp += 1
print("trimmed board segs vs texts:", trimmed_bd, " fp segs vs texts:", trimmed_fp)

# ------------------------------------------------- report
left = 0
for t in texts:
    cf = text_hard_conflicts(t)
    # line conflicts are OK only if line is a segment (trimmable) - check anyway
    rect = tb(t)
    seg_conf = 0
    for fp, g, pr, seg in fp_prims_list():
        if rect_prims_dist(rect, pr) < GAP_S:
            seg_conf += 1
    for sh, pr, seg in board_prims_list():
        if rect_prims_dist(rect, pr) < GAP_S:
            seg_conf += 1
    if cf or seg_conf:
        left += 1
        print("!! residual:", t.GetText(), "hard=", [d for _, d in cf], "lines=", seg_conf)
print("residual texts:", left)

pcbnew.SaveBoard(PCB, b)
print("saved")
