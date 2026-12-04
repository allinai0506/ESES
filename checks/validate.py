from pathlib import Path
import json
import re

root = Path(__file__).resolve().parents[1]
idx = json.loads((root / 'index.json').read_text(encoding='utf-8'))
ids = [r['id'] for r in idx['rules']]
if len(ids) != 18 or len(set(ids)) != 18:
    raise SystemExit('invalid rule IDs')
for r in idx['rules']:
    for p in (root / r['path'], root / 'CONSTITUTION.md'):
        if r['id'] not in p.read_text(encoding='utf-8'):
            raise SystemExit('missing rule: ' + r['id'])
for route in idx['routing']:
    if not set(route['rules']) <= set(ids):
        raise SystemExit('invalid routing')
for folder, count in [('standards', 6), ('profiles', 3), ('guides', 5)]:
    paths = list((root / folder).glob('*.md'))
    if len(paths) != count:
        raise SystemExit('invalid file count: ' + folder)
    for p in paths:
        if not set(re.findall(r'ESES-[A-Z]+-\d{3}', p.read_text(encoding='utf-8'))) <= set(ids):
            raise SystemExit('invalid reference: ' + str(p))
if (root / 'skills').exists():
    raise SystemExit('legacy skills directory must not be distributed')
print('PASS: 18 rules, 6 standards, 3 profiles, 5 reference guides; structure only.')
