from pathlib import Path
import hashlib,json,zipfile
ROOT=Path(__file__).resolve().parents[1]
files=sorted(p for p in ROOT.rglob('*') if p.is_file() and not any(x in p.parts for x in ['__pycache__','mplconfig','python_deps']))
hashes={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.name!='SHA256SUMS.json'}
(ROOT/'SHA256SUMS.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8')
archive=ROOT.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in files:z.write(p,ROOT.name+'/'+str(p.relative_to(ROOT)).replace('\\','/'))
with zipfile.ZipFile(archive) as z:
    bad=z.testzip()
    if bad:raise ValueError('ZIP CRC mismatch: '+bad)
    for rel,digest in hashes.items():
        if hashlib.sha256(z.read(ROOT.name+'/'+rel)).hexdigest()!=digest:raise ValueError('Archive hash mismatch: '+rel)
    summary={'files':len(z.namelist()),'crc_check':'passed','sha256_contents':'passed',
             'archive_bytes':archive.stat().st_size,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
             'uncompressed_bytes':sum(i.file_size for i in z.infolist())}
archive.with_suffix('.zip.verify.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary))
