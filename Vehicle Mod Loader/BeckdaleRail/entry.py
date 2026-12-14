"""Create only a private, local Class 66 installation from the player's Steam copy."""
import hashlib, os, shutil, sys, tempfile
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
 if out.exists():
  for k in ['RailDriver.dll','assets/maps/main-map.groundwork-simulator-map']:
   if digest(out/k)!=digest(assets/('stations.bdmap' if '/' in k else k)):raise ValueError('Rail files differ from the installed fleet. Please check the installation.')
  return
 with tempfile.TemporaryDirectory(dir=parent) as tmp:
  dest=Path(tmp)/'Rail';dest.mkdir()
  payload={b'models/bd066.glb':lb.check_glb((assets/'consist.glb').read_bytes())}
  for key,f in zip(('01','02','03','part-01'),('load','unload','board','stop')):
   payload[('models/map/megacity/megacity-vehicles-train-'+key+'.glb').encode()]=lb.check_glb((assets/(f+'-map.glb')).read_bytes())
  for tex in ['T_MegaCity_01','T_MegaCity_02','T_JC_LowPolyCars_01']:payload[('textures/map/megacity/'+tex+'.png').encode()]=(assets/'freight.png').read_bytes()
  lb.build(stock,dest/'Beckdale Freight.exe',profile,payload)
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


