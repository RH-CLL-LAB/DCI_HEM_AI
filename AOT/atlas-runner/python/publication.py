import hashlib, json, os, re, tempfile, zipfile
from pathlib import Path

def publication_outcomes(summary):
    outcomes={phase:'unknown' for phase in ('collection','interpretation')}
    for phase in outcomes:
        values=[row.get('value') for row in summary if row.get('metric')==phase+'_status']
        if len(values)==1 and values[0] in ('complete','partial','failed','not_started','running'):outcomes[phase]=values[0]
    outcomes['website']='complete'
    return outcomes

def public_manifest(stage, build_id, run_id, policy, terminology, summary=()):
    files=[]
    for path in sorted(stage.rglob('*')):
        if path.is_symlink(): raise ValueError('Unsafe public linked asset')
        if path.is_file():
            data=path.read_bytes()
            files.append(dict(path=path.relative_to(stage).as_posix(),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    outcomes=publication_outcomes(summary)
    manifest=dict(schema_version=1,build_id=build_id,run_id=run_id,state='complete' if all(v=='complete' for v in outcomes.values()) else 'partial',outcomes=outcomes,privacy_policy_version=policy,terminology=terminology,files=files)
    (stage/'public-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    validate_site(stage)
    return manifest

def validate_site(site):
    site=Path(site); raw=(site/'public-manifest.json').read_bytes(); manifest=json.loads(raw)
    names=set()
    for item in manifest['files']:
        name=item['path']
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_./-]+',name) or name.startswith('/') or '..' in name.split('/') or name in names or name=='public-manifest.json': raise ValueError('Unsafe public asset name')
        names.add(name);path=site/name
        if any(p.is_symlink() for p in [path,*path.parents]): raise ValueError('Unsafe public linked asset')
        data=path.read_bytes()
        if len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256']: raise ValueError('Public asset checksum mismatch; rebuild from retained outputs')
    actual={p.relative_to(site).as_posix() for p in site.rglob('*') if p.is_file()}
    if actual!=names|{'public-manifest.json'}:raise ValueError('Unexpected public assets; rebuild from retained outputs')
    return manifest,raw

def package_site(site, destination=None):
    site=Path(site);manifest,raw=validate_site(site)
    destination=Path(destination) if destination else site.with_suffix('.zip')
    if destination.is_symlink():raise ValueError('Unsafe ZIP destination')
    fd,staged=tempfile.mkstemp(prefix='.atlas-zip-',suffix='.zip',dir=destination.parent);os.close(fd)
    try:
        with zipfile.ZipFile(staged,'w',zipfile.ZIP_DEFLATED) as z:
            for item in manifest['files']:z.write(site/item['path'],item['path'])
            z.writestr('public-manifest.json',raw)
        with zipfile.ZipFile(staged) as z:
            if len(z.namelist())!=len(set(z.namelist())) or set(z.namelist())!={f['path'] for f in manifest['files']}|{'public-manifest.json'}:raise ValueError('ZIP allowlist mismatch')
            for item in manifest['files']:
                data=z.read(item['path'])
                if len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('ZIP checksum mismatch')
            if z.read('public-manifest.json')!=raw:raise ValueError('ZIP manifest mismatch')
        os.replace(staged,destination)
        return destination
    finally:
        if os.path.exists(staged):os.unlink(staged)

