from pathlib import Path
import json,re
root=Path(__file__).resolve().parents[1]
idx=json.loads((root/'index.json').read_text())
ids=[x['id'] for x in idx['rules']]
assert len(ids)==len(set(ids))==18
for x in idx['rules']:
    assert x['id'] in (root/x['path']).read_text()
    assert x['id'] in (root/'CONSTITUTION.md').read_text()
assert len(list((root/'standards').glob('*.md')))==6
assert len(list((root/'profiles').glob('*.md')))==3
skills=list((root/'skills').glob('*/SKILL.md'))
assert len(skills)==5
for p in skills:
    s=p.read_text(); assert s.startswith('---\n') and re.search(r'^name: '+re.escape(p.parent.name)+r'$',s,re.M)
    assert set(re.findall(r'ESES-[A-Z]+-\d{3}',s))<=set(ids)
print('PASS: 18 unique rules, 6 standards, 3 profiles, 5 skills; references valid. Structure only.')
