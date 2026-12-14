"""Build a standard map with data-only rail assets. The launcher owns the native driver."""
import hashlib, json, sys, zipfile
from pathlib import Path

models = ('consist.glb','load-map.glb','unload-map.glb','board-map.glb','stop-map.glb','freight.png')
def pack(source, target):
    with zipfile.ZipFile(source/'stations.bdmap') as base:
        manifest=json.loads(base.read('manifest.json'))
        manifest['description']='Drive BDR 64018 with four hoppers. Load at Stone Sidings and Reed Bank. Deliver to Beck Mill and East Works.'
        manifest['railVersion']=1
        entries={n:base.read(n) for n in base.namelist() if n!='manifest.json'}
    entries.update({'rail/'+name:(source/name).read_bytes() for name in models+('Line guide.svg','Class 66 audio.txt','README.txt')})
    digest=hashlib.sha256()
    for data in entries.values(): digest.update(data)
    manifest['contentHash']=digest.hexdigest()
    with zipfile.ZipFile(target,'w') as out:
        for name,data in [('manifest.json',json.dumps(manifest).encode()),*entries.items()]:
            out.writestr(zipfile.ZipInfo(name,(2026,12,14,0,0,0)),data,zipfile.ZIP_DEFLATED)

if __name__=='__main__':
    pack(Path(__file__).parent/'assets',Path(sys.argv[1]))
