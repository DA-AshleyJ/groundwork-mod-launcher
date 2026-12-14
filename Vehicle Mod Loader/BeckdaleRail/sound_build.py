from pathlib import Path
import wave,io
here=Path(__file__).parent/'assets'
def add_bank(aliases,payloads):
 from diesel_dispatch import private_key,JD_SLOTS
 stock={i:pair[1] for i,pair in JD_SLOTS.items()}
 stock[0]=b'audio/excavator/idle-loop.wav'
 stock[1]=b'audio/vehicles/dz-51/engine-load-loop.wav'
 keys={}
 for cue,path in stock.items():
  name='Quiet66' # The train DLL plays all three takes. Never double them in the native bank.
  data=(here/(name+'.wav')).read_bytes()
  with wave.open(io.BytesIO(data)) as track:
   assert (track.getnchannels(),track.getframerate(),track.getsampwidth())==(1,48000,2)
   pcm=track.readframes(track.getnframes())
   assert len(pcm)==track.getnframes()*2 and track.getnframes()>=48000
   assert not any(pcm)
  key=private_key(cue,path,'bd66')
  assert len(key)==len(path) and key not in payloads and key not in aliases
  aliases[key]=path
  payloads[key]=data
  keys[cue]=key
 assert set(keys)=={0,1,2,3,4,6}
 return keys
