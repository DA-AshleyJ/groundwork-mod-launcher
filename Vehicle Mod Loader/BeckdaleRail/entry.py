"""Create only a private, local Class 66 installation from the player's Steam copy."""
import hashlib, json, os, shutil, sys, tempfile
from pathlib import Path
import diesel_builder as lb, ctypes
assets=Path(__file__).parent/'assets'
profile='gws-map-bd6644000002'
TRANSPORT_BUILD='6f170d1e2b78366c61ac8e1f3281eea881c9a934a0e0ef6dd75c38f300172fe6'
PREVIEW_47_DRIVER='286f33b79655dcdc776ae76542931e4f01f6152922a41a91920e3e64125aa9d2'
def digest(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
import zipfile
from modkit import inspect_map

# These model bytes are tied to the verified Steam runtime image. Map updates
# use the same model set and can be distributed separately from the driver.
models = {'consist.glb': '0cfc5479bf3822a117c326c41e42096c519ee727a88d1b21658f2c4273561f9c', 'load-map.glb': 'efe9573bffb9f006902b07b0368d53fd251d321e05892e2d44831684cade91f1', 'unload-map.glb': '6cfe43437edb951e523722bf9caac779eb496909bb4effc4698885bd1089b980', 'board-map.glb': '6a0934bc2ec963a04c505766825e1a66450c23abbdd7937e2537312741324b6a', 'stop-map.glb': 'c021a764558eb28173303d155d2042a2c793e83845025e7a65399cb112dce63b', 'freight.png': 'a6a026614017fe2361d2095b8cc3232bd5914a6a0ab96a855b6575a814f73d21'}
def prepare(game, package):
 with zipfile.ZipFile(package) as archive:
  inspect_map(archive)
  meta=json.loads(archive.read('manifest.json'))
  if meta['slug']!='beckdale-stations' or meta.get('railVersion')!=1:
   raise ValueError('Install the Beckdale Rail map from GitHub Mods.')
  files={}
  for name,expected in models.items():
   key='rail/'+name
   if key not in archive.namelist() or archive.getinfo(key).file_size>16000000:
    raise ValueError('Missing or oversized train model. Reinstall Beckdale Rail.')
   files[name]=archive.read(key)
   if hashlib.sha256(files[name]).hexdigest()!=expected:
    raise ValueError('Train model differs. Check for launcher and map updates.')
  package_hash=digest(package)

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
 target=Path('assets/maps/main-map.groundwork-simulator-map')
 with tempfile.TemporaryDirectory(dir=parent) as tmp:
  dest=Path(tmp)/'Rail';dest.mkdir()
  (dest/target).parent.mkdir(parents=True)
  shutil.copyfile(package,dest/target)
  if digest(dest/target)!=package_hash:raise ValueError('Rail map changed during preparation.')
  if upgrading:
   exe=out/'Beckdale Freight.exe'
   old_hash=digest(exe)
   if old_hash not in (TRANSPORT_BUILD,'68ba8f1a895584cf2a8c7f34259fd3b09fa605dc782e751571a7ec830fe464a7','ababa19659dad7e5ad6d855f3893f8ccf78a6513cc19199bf9b2b8456636cec9'):
    raise ValueError('Unrecognised rail runtime. Existing files have been preserved.')
   previous=digest(out/target)
   stamp=out/'rail-map.sha256'
   if previous not in (package_hash,'50e3c32fcedee5e2e2356de4debdd0af7b486c4677110deb287e456975fc72cb') and (not stamp.exists() or stamp.read_text()!=previous):
    raise ValueError('Locally modified route preserved. Check your rail map.')
   dll=out/'RailDriver.dll'
   # Preview 47 already has the motion update. Keep its original build.
   if digest(dll) not in (PREVIEW_47_DRIVER,digest(assets/dll.name)):
    if digest(dll)!='b805329ee582aef3ef7229e85bd68e6284f8f3e4c62bc47a661d700306caab1f':
     raise ValueError('Unrecognised rail driver. Existing files have been preserved.')
    shutil.copyfile(assets/dll.name,dest/dll.name)
    if not (out/'RailDriver.before-motion.bak').exists():os.link(dll,out/'RailDriver.before-motion.bak')
    os.replace(dest/dll.name,dll)
   if previous!=package_hash:
    backup=out/('route-'+previous+'.bdmap')
    if not backup.exists():os.link(out/target,backup)
    os.replace(dest/target,out/target)
   stamp.write_text(package_hash)
   if old_hash==TRANSPORT_BUILD:return
  else:
   (dest/'rail-map.sha256').write_text(package_hash)
  payload={b'models/bd066.glb':lb.check_glb(files['consist.glb'])}
  for key,f in zip(('01','02','03','part-01'),('load','unload','board','stop')):
   payload[('models/map/megacity/megacity-vehicles-train-'+key+'.glb').encode()]=lb.check_glb(files[f+'-map.glb'])
  for tex in ['T_MegaCity_01','T_MegaCity_02','T_JC_LowPolyCars_01']:payload[('textures/map/megacity/'+tex+'.png').encode()]=files['freight.png']
  lb.build(stock,dest/'Beckdale Freight.exe',profile,payload)
  if digest(dest/'Beckdale Freight.exe')!=TRANSPORT_BUILD:raise ValueError('Unexpected transport build. Original rail runtime preserved.')
  receipt=dest/'Beckdale Freight.json'
  data=json.loads(receipt.read_text())
  data['named_runtime_sha256']=digest(dest/'Beckdale Freight.exe')
  receipt.write_text(json.dumps(data,indent=2))
  if upgrading:
   if digest(exe)!=old_hash:raise ValueError('Rail runtime changed during the update.')
   for name in ('Beckdale Freight.exe','Beckdale Freight.json','README.txt'):
    old=out/name
    backup=old.with_suffix(old.suffix+'.before-transport-'+old_hash[:12])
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

  for k in ['RailDriver.dll','README.txt','Line guide.svg','Class 66 audio.txt']:shutil.copyfile(assets/k,dest/k)
  (dest/'save-profile.txt').write_text(profile)
  (dest/'steam_appid.txt').write_text('5306540')
  dest.rename(out)
if __name__=='__main__':prepare(Path(sys.argv[1]),Path(sys.argv[2]))
