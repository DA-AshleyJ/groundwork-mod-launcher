# Building Groundwork trailers and hooklift bodies

This guide covers the Steam 0.1.4.10 adapters. Check the current
[dealer ID assignments](../runtime/vehicle_dealer_ids.py) and
[trailer offers](../Vehicle%20Mod%20Loader/Steam01410/uk_tipper_dealer_01410.py)
before allocating any new equipment.

## Existing trailer offers — do not reuse these IDs

Trailer/equipment dealer, category 2 (stock row 22). Source:
`Vehicle Mod Loader/Steam01410/uk_tipper_dealer_01410.py`
(`TrailerOffer(kind, token, stock_kind, slug, title, description, preview)`),
mirrored in `runtime/vehicle_dealer_ids.py`.

- UK Aggregate Tipper — dealer `0xFE` (254), token `0x81`, stock_kind `1`
  (platform trailer), slug `aggregate-tipper`, preview `gwm02`.
  Runtime identity: `runtime-aggregate-tipper-<n>`.
- Tarwick Hooklift Tipper Body — dealer `0xFD` (253), token `0x90`, stock_kind `0`
  (low-loader), slug `man-hooklift-tipper`, preview `gwm05`,
  legacy alias `runtime-low-loader-0`. Singleton checkout.
- Tarwick Hooklift Flatbed Body — dealer `0xFC` (252), token `0x91`, stock_kind `0`,
  slug `man-hooklift-flatbed`, preview `gwm06`, legacy alias
  `runtime-low-loader-1`.
- Tarwick Hooklift Drawbar — dealer `0xFB` (251), token `0x92`, stock_kind `1`,
  slug `man-hooklift-drawbar`, preview `gwm07`, legacy aliases
  `man-hooklift-drag-0`, `runtime-platform-trailer-3`. Singleton checkout.
- Tarwick Dropside, Mesh Cage and Bolster Bed use dealer IDs 0xFA, 0xF9
  and 0xF8, tokens 0x93, 0x94 and 0x95 and previews gwm12 through gwm14.
- Redmere Low Loader uses dealer ID 0xF6, token 0x97, stock kind 1,
  slug `dada-low-loader` and preview gwm16.

## Save compatibility

- Dealer IDs are a save contract. Pick a permanent `mod_id` and a dealer ID
  unique in the trailer category, keep both across releases, never reorder or
  reuse a published ID. Changing the offer layout changes save-profile
  identity (`dealer_save_profile` in `runtime/vehicle_dealer_ids.py`).
- Identity resolution: native slug is formatted as
  `runtime-<slug>-<digits>`; the installer matches record length
  (`prefix+1` … `prefix+20`), all-digit suffix, and the legacy aliases above.
- Only the identity allocator gets the custom token. Native physics/visual
  construction still receives the normal stock kind (`stock_kind` above) —
  see `install_trailers` delivery routing in `uk_tipper_dealer_01410.py`.
  A new trailer therefore reuses stock platform-trailer or low-loader physics
  unless a new native adapter is implemented; it does not get new physics by
  shipping a GLB alone.
- Trailer geometry and ownership stay independent from the towing vehicle:
  drawbar eye/kingpin, hitch point, articulation, suspension, axles, brakes,
  lamps and collision must align attached and detached. Test hitching,
  turning clearance, trailer pitch, axle behaviour, uncoupling on level
  ground and a slope, and loaded securement through driving and reload.

## Package shapes

UK Aggregate Tipper (`.gwsmod`, in `downloads/`):

- `manifest.json`: `{"format":"groundwork-mod","version":1,
  "mod_id":"uk-aggregate-tipper","name":"UK Aggregate Tipper",
  "category":"Vehicles","runtime_role":"aggregate-tipper",
  "requires":["groundwork-pto"]}` — platform trailer physics.
- Archive entries: `manifest.json`, `patch.json`, `patch-data.bin`,
  `tipper-preview.pak`. Built with
  `python 'Vehicle Mod Loader/vehicle_tipper.py' pack-rig uk-tipper-base.gwsmod tipper.rig.json uk-aggregate-tipper.gwsmod`
  (older packages fall back to the adapter's built-in cargo/hoist calibration).
- The `vehicle_tipper.py` package reader checks manifest, files and hashes.
  GitHub catalogue installs Groundwork PTO alongside it; both vehicles in one
  Steam 0.1.4.10 session share one staged PTO library.

Tarwick drawbar/bodies:

- `python 'Vehicle Mod Loader/vehicle_man.py' pack-hook-rig man-with-drawbar.gwsmod hook-motion.bin man-hooklift.gwsmod`
  embeds `carrier/hook-motion.bin`.

Generic vehicle packages (`.gwsvehicle`): root `manifest.json` + `model.glb`,
flat archive, embedded textures, optional `thumbnail.png`, named mono PCM16
48 kHz WAV clips and adapter rig. `mod_id`: 1–64 chars, lower-case letters,
digits, hyphens, underscores, starting with a letter or digit. 128 MiB GLB
limit. Validate with `tools/modkit.py` (`pack-vehicle`, `check`).

## Stock rig contracts (measured, metres)

From the stock runtime rigs (`platform-trailer.rig.ron`, `low-loader.rig.ron`).
Author donor meshes in model space to these pivots; put each moving part's
origin at its measured pivot (kingpin, ramp hinge, landing gear, axles).

Platform trailer (`models/platform-trailer.glb`):

- Required nodes: `Platform_Trailer`, `Platform_Trailer_Kingpin`,
  `Platform_Trailer_Ramp_L`, `Platform_Trailer_Ramp_R`,
  `Platform_Trailer_Landing_Leg`, `Platform_Trailer_Wheels_FL/FR/ML/MR/RL/RR`.
- Pivots: kingpin `(0, 1.228, 5.278)`, ramp-hinge `(0, 0.653, -6.192)`,
  landing-leg `(0, 0, 2.916)`, axles z `-1.493 / -2.772 / -4.039`, y `0.399`.
- Measurements: empty 8200 kg, payload 28000 kg, load 2.45 × 8.97 m,
  deck top 0.930 m, wheel radius 0.399 m, half-track 1.058 m,
  ramp deployed pitch 0.2059 rad, stowed 1.7767 rad, landing travel 0.42 m.
- Collision: deck, gooseneck, left/right edge proxies (see rig file).

Low loader / lowboy (`models/low-loader.glb`):

- Required nodes: `Lowboy_Trailer`, `Lowboy_Trailer_Gooseneck`,
  `Lowboy_Trailer_Ramp`, `Lowboy_Trailer_Foot`, `Lowboy_Trailer_Panels_L/R`,
  `Lowboy_Trailer_Wheels_FL/FR/ML/MR/RL/RR`.
- Pivots: kingpin `(0, 1.16, 6.679)`, deck-latch `(0, 0.43, 4.20)`,
  ramp `(0, 0.43, 4.34)`, landing-foot `(0, 0.18, 4.08)`,
  side extensions x `±1.44`, axles z `-5.11 / -6.53 / -7.94`, y `0.56`.
- Measurements: empty 11500 kg, payload 45000 kg, load 3.56 × 7.4 m,
  deck loading drop 0.31 m, uncoupled front support lift 0.20 m.
- Cameras for both: chase `(8.8, 5.2, -15.0)`, hitch `(2.4, 2.8, 2.8)`.

Lights (`trailer-lights.json`): kinds `TailBrake`, `FrontMarker`,
`SideMarker`, `Beacon`; mounts `Body`/`Gooseneck`; each entry carries a
measured `position`, `yaw_degrees` and the GLB `surface` it sits on. Place
lenses at the model's reflector positions and verify alignment in the
rendered runtime, not from a state trace.

## PTO profiles for trailers

- UK trailer: `Vehicle Mod Loader/NativePTO/Tipper PTO.ini` — `[Keys]` =
  supported actions on the hitched TT-66, `[Panel]` = placement/layout.
- Tarwick bodies: `Vehicle Mod Loader/NativePTO/Hooklift PTO.ini` —
  `[Platforms]`/`[BodyCapabilities]` keyed by native spawn ID; capability
  bits `1` tipping, `2` tailgate, `4` cargo securement (tipper body `3`,
  flatbed `4`).
- `[Engine]` raise/hold/lower targets: 600–1,800 RPM. Relaunch to apply.
- A profile only captions/routes an existing adapter. To add a supported
  trailer/body, implement its adapter first, then a profile with matching
  IDs/actions; keep the selected control group separate from mapped keys.

Key adapter sources in `Vehicle Mod Loader/Steam01410/`:
`uk_tipper_dealer_01410.py`, `man_drawbar_01410.py`,
`drawbar_motion_01410.py`, `drawbar_calibration_01410.py`,
`drawbar_steering_01410.py`, `drawbar_lights_01410.py`,
`man_drag_equipment_01410.py`, `man_drag_actuator_01410.py`,
`preserve_mod_hitches.py`, `preserve_mod_restraints.py`,
`vehicle_tipper.py`, `vehicle_man.py`.

## Validation sequence

Use the [Mod Standard v1 class tests](MOD-STANDARD.md#run-the-class-test) and the [full catalogue ID check](../MOD-AUTHORING.md#reserve-and-check-shop-ids). Test the loaded and empty states separately. Record any reset or loss on reopening in the player guide. See the [UK tipper](mods/uk-aggregate-tipper.md) and [Redmere](mods/dada-low-loader.md) for existing limits.

Archive/fixture gates (necessary, not sufficient):

```powershell
$env:PYTHONPATH = "$PWD;$PWD\Vehicle Mod Loader;$PWD\Vehicle Mod Loader\Steam01410"
python tools/modkit.py check-vehicle-ids --game-version 0.1.4.10 <fleet .gwsmod/.gwsvehicle files>
python 'Vehicle Mod Loader/Steam01410/tests/verify_dealer_01410.py' $runtime --trailers-only
python 'Vehicle Mod Loader/Steam01410/tests/verify_man_drawbar_pto_01410.py' ...
python 'Vehicle Mod Loader/Steam01410/tests/verify_drawbar_hitch_input_01410.py' ...
python 'Vehicle Mod Loader/Steam01410/tests/verify_tipper_steering_01410.py' ...
```

(`verify_dealer_01410.py` runs against a prepared Steam 0.1.4.10 executable
via Unicorn — no game/save needed. Requires the dev requirements.)

Live gates, separate from the fixtures, on an isolated runtime and a
disposable save — never the user's Playthrough:

1. Buy the offer: delivery, correct name in dealer and in
   Field Journal → Machine Dealer → Owned Fleet after reload (no
   placeholder such as "Removed vehicle").
2. Hitch/couple and uncouple; steering both ways; ramps, landing gear and
   tipper raise/hold/lower through full travel; pin/ram endpoints stay
   connected, no chassis/cab collision.
3. Load cargo: capacity, mass effect, discharge point, tailgate, cargo
   stays secured and attached through lifting, set-down and pickup.
4. Detached trailer stays where placed and survives save/reload.
5. Sell path: park, leave, empty, release attachments; confirm Sell is
   offered, amount credited, exactly that trailer removed, unrelated
   vehicles intact after save and reopen through Play solo.

Report each gate separately: source imported, geometry/rig checked, adapter
tested, runtime loaded, dealer purchase/delivery, physical controls, work
interaction, save/reload. Keep donor provenance/licence, record FS25 ZIP
hashes, and leave original ZIPs untouched. FS25 fill XML is source data, not
a Groundwork runtime contract.
