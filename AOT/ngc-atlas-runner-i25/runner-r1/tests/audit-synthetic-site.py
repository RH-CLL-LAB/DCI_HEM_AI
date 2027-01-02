"""Verify the synthetic collection and rebuild archives before opening their local copies."""
from pathlib import Path
import hashlib,json,zipfile,sys
if not __debug__: raise RuntimeError('Run without -O so validation checks remain active')
src=Path(__file__).resolve().parents[1]
synthetic=Path(sys.argv[1]).resolve()
if not synthetic.is_relative_to(src/'.artifact-temp'):raise ValueError('Use a synthetic work folder under .artifact-temp')
after,=(synthetic/'runs').glob('*/site.zip')
kit=synthetic/'verified'
kit.mkdir(exist_ok=True)
r={}
for label,arc in [('collected',synthetic/'collected-site.zip'),('rebuilt',after)]:
    with zipfile.ZipFile(arc) as z:
        names=z.namelist()
        assert len(names)==len(set(names))
        assert not any('..' in name or name.startswith('/') or ':' in name or '\\' in name for name in names)
        def obj(f):return json.loads(z.read(f).decode('utf-8').split(' = ',1)[1].strip().rstrip(';'))
        e=obj('DALYCARE_entry.js')
        assert e['synthetic_validation'] is True
        m=json.loads(z.read('public-manifest.json'))
        assert {f['path'] for f in m['files']}|{'public-manifest.json'}==set(names)
        for f in m['files']:
            b=z.read(f['path'])
            assert hashlib.sha256(b).hexdigest()==f['sha256'] and len(b)==f['bytes'],f
            assert not any(s in b for s in [b'SYNTHETIC_PRIVATE_',b'SYNTHETIC_UNRECOGNISED',b'file:///C:',b'Users\\User\\Documents']),f['path']
        for f in ['atlas-workspace.js','atlas-workspace.css','atlas-evidence.js','atlas-shell.js','atlas-shell.css','atlas-topic.js','atlas-topic.css','atlas-entry.js']:
            assert z.read(f)==(src/'inst/templates'/f).read_bytes()
        assert z.read('DALYCARE_atlas.html')==(src/'inst/templates/DALYCARE_entry.html').read_bytes()
        assert e['outcomes']==m['outcomes']
        d=obj('DALYCARE_directory.js')
        s=obj('DALYCARE_search.js')
        b=json.loads(z.read('loading-budget.json'))
        assert len({i['build_id'] for i in [b,d,s,e,m]})==1
        assert b['limit']==524288 and all(i['bytes']<=b['limit'] for i in b['routes'])
        assert len(d['sources'])==(73 if '--full-map' in sys.argv else 6)
        if label=='collected':before=s['fields']
        else:assert before==s['fields']
        r[label]=dict(build=e['build_id'],archive_sha256=hashlib.sha256(arc.read_bytes()).hexdigest(),assets=len(names),sources=len(d['sources']),fields=len(s['fields']),tables=len(d['tables']),routes=len(b['routes']),peak=max(i['bytes'] for i in b['routes']),workspace={i['route']:i['bytes'] for i in b['routes'] if i['route'] in ['home','research evidence']},state=m['state'],outcomes=m['outcomes'])
        if '--no-extract' not in sys.argv:
            z.extractall(kit/label)
print(json.dumps(r,indent=2))
(kit/'audit.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
