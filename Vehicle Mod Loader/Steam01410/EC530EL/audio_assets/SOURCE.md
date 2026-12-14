# Dunfell X54 and X96 excavator recordings

Both 24-second, 48 kHz mono PCM16 engine loops come from the supplied [Volvo EC950 In Cab View](https://www.youtube.com/watch?v=8gVmJEHhDU0) MP3 by Awesome Earthmovers. The video describes an EC950F. The input SHA-256 is `63be15b218f305e86fa8696fcca3a280003d9136550a865b587d09f07c314286`. The project owner confirmed redistribution rights for this source on 11 December 2026.

Idle uses the steadier passage starting at 345 seconds played at 78% speed. This approximates idle from a working engine. The work passage starts at 60 seconds. Each includes higher-frequency sound from the original MP3. A two-second overlap closes each loop. The mixer has no synthesised engine, hydraulic or track sounds.

Use Python 3, NumPy, SciPy and FFmpeg to regenerate the two files in `Vehicle Mod Loader/Steam01410/EC530EL/audio_assets`. The first argument is the source MP3. The second is the output directory.

```text
python tools/prepare_volvo_engine.py "Volvo EC950 In Cab View - Awesome Earthmovers.mp3" "Vehicle Mod Loader/Steam01410/EC530EL/audio_assets"
```

## Optional local recordings

The following inputs are for local builds with separately supplied recordings. No downloaded third-party tracks or exterior recordings are included in Git. Provide the source MP3s with the matching flags when running the script above. Redistribution of these sources requires separate clearance.

- `--inspection` uses [Manheim Australia's EC950EL](https://www.youtube.com/watch?v=XZMg6SzpLzY) at 22 seconds for the exterior idle layer and 84 seconds for travel. The travel recording is filtered to reduce the continuous motor behind the treads.
- `--working` uses [letsdig18's EC950F](https://www.youtube.com/watch?v=ztr5yZUVtBo) at 2031 seconds for the working motor outside.
- `--loading` uses [EC950F loading A60H dump trucks](https://www.youtube.com/watch?v=jMIuXtiNibE) at 165 seconds for additional exterior sound.

The resource compiler includes the tracks when `ec950_tracks.pcm` exists and the exterior layer when both `ec950_exterior_idle.pcm` and `ec950_exterior_work.pcm` exist. Start with a clean output directory for a base-only build. Both models use the same recordings with a faster playback rate for the X54. Actual tread speed controls the travel layer, including counter-rotation. Camera changes crossfade the engine mix over 100 milliseconds.
