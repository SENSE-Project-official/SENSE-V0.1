import pcbnew
import math

PCB = r"C:\Users\giuse\Desktop\SENSE V01\SENSE_V02.kicad_pcb"

GAP_S = 0.06    # silk-to-silk (rule is 0, small safety margin)
GAP_P = 0.15    # silk-to-pad copper (mask expansion margin)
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


def shape_prims(sh, parent):
    """Normalize a PCB_SHAPE into analysis primitives:
    ('seg', a, b, width) or ('rect', rect)."""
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
        n = 24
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
        n = max(4, int(abs(da) / (math.pi / 12)))
        for i in range(n):
            t0 = a0 + da * i / n
            t1 = a0 + da * (i + 1) / n
            prims.append(('seg', (cx + r * math.cos(t0), cy + r * math.sin(t0)),
                          (cx + r * math.cos(t1), cy + r * math.sin(t1)), w))
    else:
        bb = bbox_tuple(sh.GetBoundingBox())
        prims.append(('rect', bb))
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

# ---------------------------------------------------------------- collect
texts = []
for d in b.GetDrawings():
    if d.GetClass() == 'PCB_TEXT' and d.GetLayer() in SILK:
        texts.append(d)

board_shapes = [d for d in b.GetDrawings()
                if d.GetClass() == 'PCB_SHAPE' and d.GetLayer() in SILK]

fp_shapes = []
for fp in b.GetFootprints():
    for g in fp.GraphicalItems():
        if g.GetClass() == 'PCB_SHAPE' and g.GetLayer() in SILK:
            fp_shapes.append((fp, g))

pads = []
for fp in b.GetFootprints():
    for pd in fp.Pads():
        bb = bbox_tuple(pd.GetBoundingBox())
        pads.append((fp, pd, bb))

edge_prims = []
for d in b.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and d.GetClass() == 'PCB_SHAPE':
        edge_prims.extend(shape_prims(d, b))
for fp in b.GetFootprints():
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.Edge_Cuts and g.GetClass() == 'PCB_SHAPE':
            edge_prims.extend(shape_prims(g, fp))

# ---------------------------------------------------------------- stage 1: enlarge texts
enlarged = 0
for t in texts:
    sz = mm(t.GetTextSize().y)
    if sz < 0.8 - 1e-9:
        th = mm(t.GetTextThickness())
        ratio = th / sz if sz else 0.15
        t.SetTextSize(pcbnew.VECTOR2I(IU(0.8), IU(0.8)))
        t.SetTextThickness(IU(max(0.08, min(0.16, ratio * 0.8))))
        enlarged += 1
print("texts enlarged:", enlarged)

# refresh text bboxes
def tb(t):
    return bbox_tuple(t.GetBoundingBox())

# ---------------------------------------------------------------- helpers: obstacle set

def board_segs():
    out = []
    for sh in board_shapes:
        if sh.GetShape() == pcbnew.SHAPE_T_SEGMENT:
            s, e = sh.GetStart(), sh.GetEnd()
            out.append((sh, (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), mm(sh.GetWidth())))
        else:
            out.append((sh, None, None, mm(sh.GetWidth())))
    return out

fp_prims_all = []
for fp, g in fp_shapes:
    for pr in shape_prims(g, fp):
        fp_prims_all.append((fp, g, pr))

# non-text obstacles for line trimming
def line_obstacles():
    obs = []  # prim-like entries ('seg', a, b, w) or ('rect', rect)
    for fp, g, pr in fp_prims_all:
        obs.append(pr)
    for fp, pd, bb in pads:
        obs.append(('rect', bb))
    return obs

# ---------------------------------------------------------------- stage 2: trim board lines vs fp/pads/other board lines

def trim_interval_mask(p1, p2, thr, obstacles):
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if L == 0:
        return []
    n = max(2, int(L / SAMPLE) + 1)
    mask = []
    for i in range(n):
        t = i / (n - 1)
        px = p1[0] + (p2[0] - p1[0]) * t
        py = p1[1] + (p2[1] - p1[1]) * t
        for ob in obstacles:
            if prim_point_dist(ob, px, py) < thr:
                mask.append((max(0.0, t - SAMPLE / L), min(1.0, t + SAMPLE / L)))
                break
    if not mask:
        return []
    mask.sort()
    merged = [list(mask[0])]
    for a, bb in mask[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], bb)
        else:
            merged.append([a, bb])
    return merged


obs = line_obstacles()
trimmed = 0
dropped = 0
for sh in list(board_shapes):
    if sh.GetShape() != pcbnew.SHAPE_T_SEGMENT:
        continue
    s, e = sh.GetStart(), sh.GetEnd()
    p1, p2 = (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y))
    w = mm(sh.GetWidth())
    # board-board: skip self, only vs other board lines
    local = list(obs)
    for sh2 in board_shapes:
        if sh2 is sh:
            continue
        local.extend(shape_prims(sh2, b))
    merged = trim_interval_mask(p1, p2, w / 2 + GAP_S, local)
    if not merged:
        continue
    # complement pieces
    pieces = []
    cursor = 0.0
    for a, bb in merged:
        if a - cursor > 1e-9:
            pieces.append((cursor, a))
        cursor = max(cursor, bb)
    if 1.0 - cursor > 1e-9:
        pieces.append((cursor, 1.0))
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    keep = [(a, bb) for a, bb in pieces if (bb - a) * L >= MIN_PIECE]
    layer = sh.GetLayer()
    width_iu = sh.GetWidth()
    b.Remove(sh)
    trimmed += 1
    if not keep:
        dropped += 1
    for a, bb in keep:
        ns = pcbnew.PCB_SHAPE(b)
        ns.SetShape(pcbnew.SHAPE_T_SEGMENT)
        ns.SetStart(pcbnew.VECTOR2I(IU(p1[0] + (p2[0] - p1[0]) * a), IU(p1[1] + (p2[1] - p1[1]) * a)))
        ns.SetEnd(pcbnew.VECTOR2I(IU(p1[0] + (p2[0] - p1[0]) * bb), IU(p1[1] + (p2[1] - p1[1]) * bb)))
        ns.SetLayer(layer)
        ns.SetWidth(width_iu)
        b.Add(ns)
print("board lines trimmed:", trimmed, "dropped:", dropped)

# rebuild obstacle geometry after trim
fp_prims_all = []
for fp, g in fp_shapes:
    for pr in shape_prims(g, fp):
        fp_prims_all.append((fp, g, pr))
board_prims_all = []
for sh in b.GetDrawings():
    if sh.GetClass() == 'PCB_SHAPE' and sh.GetLayer() in SILK:
        for pr in shape_prims(sh, b):
            board_prims_all.append((sh, pr))

# ---------------------------------------------------------------- stage 3: move texts

def text_conflicts(t, own):
    rect = tb(t)
    cx = (rect[0] + rect[2]) / 2
    cy = (rect[1] + rect[3]) / 2
    out = []
    for (fp, g, pr) in fp_prims_all:
        if rect_prims_dist(rect, pr) < GAP_S:
            out.append((pr, g))
    for (sh, pr) in board_prims_all:
        if rect_prims_dist(rect, pr) < GAP_S:
            out.append((pr, sh))
    for (fp, pd, bb) in pads:
        if rect_rect_dist(rect, bb) < GAP_P:
            out.append((('rect', bb), pd))
    for t2 in texts:
        if t2 is t or not t2.IsVisible():
            continue
        if rect_rect_dist(rect, tb(t2)) < GAP_S:
            out.append((('rect', tb(t2)), t2))
    for pr in edge_prims:
        if rect_prims_dist(rect, pr) < EDGE_MIN:
            out.append((pr, None))
    return out, (cx, cy)


def rect_clear(rect, skip_text):
    for (fp, g, pr) in fp_prims_all:
        if rect_prims_dist(rect, pr) < GAP_S:
            return False
    for (sh, pr) in board_prims_all:
        if rect_prims_dist(rect, pr) < GAP_S:
            return False
    for (fp, pd, bb) in pads:
        if rect_rect_dist(rect, bb) < GAP_P:
            return False
    for t2 in texts:
        if t2 is skip_text or not t2.IsVisible():
            continue
        if rect_rect_dist(rect, tb(t2)) < GAP_S:
            return False
    for pr in edge_prims:
        if rect_prims_dist(rect, pr) < EDGE_MIN:
            return False
    return True


def move_text(t):
    rect0 = tb(t)
    conflicts, (cx, cy) = text_conflicts(t, t)
    if not conflicts:
        return True
    base = []
    for pr, _ in conflicts:
        if pr[0] == 'seg':
            ox, oy = (pr[1][0] + pr[2][0]) / 2, (pr[1][1] + pr[2][1]) / 2
        else:
            ox, oy = (pr[1][0] + pr[1][2]) / 2, (pr[1][1] + pr[1][3]) / 2
        d = math.hypot(cx - ox, cy - oy)
        if d > 1e-6:
            base.append(math.atan2(cy - oy, cx - ox))
    angles = set(base)
    for i in range(16):
        angles.add(i * math.pi / 8)
    angles = sorted(angles)
    w0, h0 = rect0[2] - rect0[0], rect0[3] - rect0[1]
    for mag in (0.15, 0.25, 0.35, 0.5, 0.65, 0.8, 1.0, 1.25, 1.5, 1.8):
        for a in angles:
            dx, dy = mag * math.cos(a), mag * math.sin(a)
            rect = (rect0[0] + dx, rect0[1] + dy, rect0[2] + dx, rect0[3] + dy)
            if rect_clear(rect, t):
                t.Move(pcbnew.VECTOR2I(IU(dx), IU(dy)))
                return True
    return False


# process texts: most-conflicted first, iterate
for _ in range(3):
    pending = []
    for t in texts:
        if not t.IsVisible():
            continue
        cf, _ = text_conflicts(t, t)
        if cf:
            pending.append((len(cf), t))
    if not pending:
        break
    pending.sort(key=lambda x: -x[0])
    for _, t in pending:
        ok = move_text(t)
        if not ok:
            print("!! could not place text:", t.GetText(), tb(t))

# final report
left = 0
for t in texts:
    if not t.IsVisible():
        continue
    cf, _ = text_conflicts(t, t)
    if cf:
        left += 1
        print("!! residual text conflict:", t.GetText(), "@", tb(t), "n=", len(cf))
print("residual text conflicts:", left)

pcbnew.SaveBoard(PCB, b)
print("saved")
