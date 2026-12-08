import json
from collections import Counter, defaultdict

with open('SENSE_V02_drc_clean.json', encoding='utf-8') as f:
    data = json.load(f)

viol = data.get('violations', [])
unconn = data.get('unconnected_items', [])

print('=== VIOLAZIONI PER TIPO ===')
type_count = Counter(v['type'] for v in viol)
for t, c in type_count.most_common():
    print(f'  {c:4d}x  {t}')

print(f'\n=== ELEMENTI NON CONNESSI ({len(unconn)}) ===')
for u in unconn:
    items = u.get('items', [])
    desc = ' <-> '.join(i.get('description', '?') for i in items)
    print(f"  {u.get('net', '')}: {desc}")

print('\n=== VIOLAZIONI REALI (esclusi testi e serigrafia) ===')
for v in viol:
    if v['type'] not in ('text_height', 'silk_overlap', 'silk_over_copper'):
        items = v.get('items', [])
        desc  = ' | '.join(i.get('description', '?') for i in items)
        print(f"  [{v['type']}] {v.get('description','')}  =>  {desc}")
