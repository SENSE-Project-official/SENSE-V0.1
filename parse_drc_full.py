import json
with open('SENSE_V02_drc.json', encoding='utf-8') as f:
    data = json.load(f)

viol = data.get('violations', [])

print('=== TUTTI I CORTOCIRCUITI ===')
for v in viol:
    if v['type'] == 'shorting_items':
        items = v.get('items', [])
        desc = ' | '.join(i.get('description','?') for i in items)
        vdesc = v.get('description', '')
        print(f'  {vdesc}  =>  {desc}')

print()
print('=== TUTTI GLI INCROCI DI PISTE ===')
for v in viol:
    if v['type'] == 'tracks_crossing':
        items = v.get('items', [])
        desc = ' | '.join(i.get('description','?') for i in items)
        print(f'  {desc}')

print()
print('=== TUTTI I NON CONNESSI ===')
for u in data.get('unconnected_items', []):
    items = u.get('items', [])
    desc = ' <-> '.join(i.get('description','?') for i in items)
    print(f'  {desc}')
