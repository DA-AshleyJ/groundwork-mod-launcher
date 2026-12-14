"""Create only a private, local Class 66 installation from the player's Steam copy."""
import hashlib, json, os, shutil, sys, tempfile
from pathlib import Path
import diesel_builder as lb, ctypes
assets=Path(__file__).parent/'assets'
profile='gws-map-bd6644000002'
def digest(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def prepare(game):
 stock=game/'game.exe'
 if digest(stock)!='42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f':
  raise ValueError('Beckdale Rail requires Groundwork Simulator Steam 0.1.4.10.')
 parent=Path(os.environ['LOCALAPPDATA'])/'GroundworkLauncher'
 parent.mkdir(exist_ok=True,parents=True)
 out=parent/'Beckdale Rail BDR 64018'
 path=ctypes.create_unicode_buffer(32768)
 if ctypes.windll.shell32.SHGetFolderPathW(None,26,None,0,path)!=0:raise ValueError('Cannot locate your save folder.')
 cfg=Path(path.value)/profile/profile/'config'
 cfg.mkdir(exist_ok=True,parents=True)
 setting=cfg/'settings.ron'
 if not setting.exists():
  template=Path(path.value)/'groundwork-simulator/groundwork-simulator/config/settings.ron'
  if not template.exists():raise ValueError('Start the Steam game once to create your display and audio settings.')
  settings=template.read_text().replace('steam_cloud: true','steam_cloud: false')
  if 'steam_cloud: false' not in settings:raise ValueError('Cannot prepare separate save settings.')
  with setting.open('x',encoding='utf8') as f:f.write(settings)
 if 'steam_cloud: false' not in setting.read_text():raise ValueError('Beckdale Rail needs Steam Cloud off in its separate profile.')
 upgrading=out.exists()
 if upgrading:
  for k in ['RailDriver.dll','assets/maps/main-map.groundwork-simulator-map']:
   if digest(out/k)!=digest(assets/('stations.bdmap' if '/' in k else k)):raise ValueError('Rail files differ from the installed fleet. Please check the installation.')
  # The previous fictional fleet used the same directory and rail assets.
  # Upgrade that exact generated image only, keeping the original for rollback.
  exe=out/'Beckdale Freight.exe'
  old_hash=digest(exe)
  if old_hash!='68ba8f1a895584cf2a8c7f34259fd3b09fa605dc782e751571a7ec830fe464a7':
   receipt=json.loads(exe.with_suffix('.json').read_text())
   if receipt.get('named_runtime_sha256')!=old_hash:
    raise ValueError('Unrecognised Beckdale Rail runtime. Existing files have been preserved.')
   return
 with tempfile.TemporaryDirectory(dir=parent) as tmp:
  dest=Path(tmp)/'Rail';dest.mkdir()
  payload={b'models/bd066.glb':lb.check_glb((assets/'consist.glb').read_bytes())}
  for key,f in zip(('01','02','03','part-01'),('load','unload','board','stop')):
   payload[('models/map/megacity/megacity-vehicles-train-'+key+'.glb').encode()]=lb.check_glb((assets/(f+'-map.glb')).read_bytes())
  for tex in ['T_MegaCity_01','T_MegaCity_02','T_JC_LowPolyCars_01']:payload[('textures/map/megacity/'+tex+'.png').encode()]=(assets/'freight.png').read_bytes()
  lb.build(stock,dest/'Beckdale Freight.exe',profile,payload)
  receipt=dest/'Beckdale Freight.json'
  data=json.loads(receipt.read_text())
  data['named_runtime_sha256']=digest(dest/'Beckdale Freight.exe')
  receipt.write_text(json.dumps(data,indent=2))
  if upgrading:
   if digest(exe)!=old_hash:raise ValueError('Rail runtime changed during the update.')
   for name in ('Beckdale Freight.exe','Beckdale Freight.json','README.txt'):
    old=out/name
    backup=old.with_suffix(old.suffix+'.before-names')
    if not backup.exists():os.link(old,backup)
   shutil.copyfile(assets/'README.txt',dest/'README.txt')
   for name in ('Beckdale Freight.json','README.txt','Beckdale Freight.exe'):
    os.replace(dest/name,out/name)
   return
  for f in ('dxcompiler.dll','dxil.dll','steam_api64.dll','default.ron','model-textures.packaged.json'):
   shutil.copyfile(game/f,dest/f)
  for folder in ['assets','shaders']:
   for f in (game/folder).rglob('*'):
    if not f.is_file() or (game/'assets/maps') in f.parents:continue
    d=dest/f.relative_to(game);d.parent.mkdir(exist_ok=True,parents=True)
    if f.suffix=='.pak':
     try:os.link(f,d);continue
     except OSError:pass
    shutil.copyfile(f,d)
  (dest/'assets/maps').mkdir(exist_ok=True)
  shutil.copyfile(assets/'stations.bdmap',dest/'assets/maps/main-map.groundwork-simulator-map')
  for k in ['RailDriver.dll','README.txt','Line guide.svg','Class 66 audio.txt']:shutil.copyfile(assets/k,dest/k)
  (dest/'save-profile.txt').write_text(profile)
  (dest/'steam_appid.txt').write_text('5306540')
  dest.rename(out)
if __name__=='__main__':prepare(Path(sys.argv[1]))


