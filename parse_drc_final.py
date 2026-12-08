import json
from collections import Counter, defaultdict

with open('SENSE_V02_drc_final.json', encoding='utf-8') as f:
    data = json.load(f)

viol = data.get('violations', [])
unconn = data.get('unconnected_items', [])

print('=== VIOLAZIONI PER TIPO ===')
type_count = Counter(v['type'] for v in viol)
for t, c in type_count.most_common():
    print(f'  {c:4d}x  {t}')

print(f'\n=== ELEMENTI NON CONNESSI ({len(unconn)}) ===')
nc_nets = defaultdict(list)
for u in unconn:
    try:
        items = u.get('items', [])
        desc = ' <-> '.join(i.get('description', '?') for i in items)
        nc_nets[u.get('net', '')].append(desc)
    except Exception:
        pass

for net, items in sorted(nc_nets.items()):
    print(f'  NET [{net}]:  {len(items)} ratsnest')
    for it in items[:3]:
        print(f'    {it}')

print('\n=== PRIME 15 VIOLAZIONI CRITICHE DETTAGLIO ===')
for v in viol:
    if v['type'] not in ('text_height', 'solder_mask_bridge', 'silk_overlap', 'silk_over_copper', 'courtyards_overlap'):
        items = v.get('items', [])
        desc  = ' | '.join(i.get('description', '?') for i in items)
        print(f"  [{v['type']}] {v.get('description','')}  =>  {desc}")
