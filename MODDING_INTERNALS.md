# Groundwork modding internals

This guide describes the committed crane/dr64-adapter baseline at 6fd0c7f and the changes on the isolated launcher refactor branch. Preview 25 (c6f96f8) is a separate line of development. The two commits share ancestor a8d1e49. A catalogue listing, archive checksum or successful build does not establish an in-game capability.

## From package to game

```text
WinForms Launcher      Store.Import -> installed package and settings
  Launch               worksite + selected packages + slot
    stock              existing game.exe
    legacy map         configured compatibility installation
    private map        Store.PrepareCurrentMap -> staged map and ordered placements
    vehicles           Store.PrepareVehicles -> runtime_entry.py -> vehicle_runtime.prepare_shared
                           checked game identity -> version-specific builder -> private executable
    combined session   vehicle runtime -> copy into map stage -> worksite resources
  save check           shared.json profile + slot receipt -> launch with session arguments
Game                   reads assets, map, rig, sidecars and profile; runs physics, dealer and input
```

**Verified in source.** Start with `Vehicle Mod Loader/NativeLauncher/Launcher.cs` for the worksite selection, `CompatibleGame`, `PrepareCurrentMap`, `PrepareVehicles` and `InitialiseSessionSettings`. Map packages use the existing map runtime or an isolated session, depending on route. Placement overlays are selected by map slug and sorted by category then ID. The order matters when generating a combined map. `MapPlacements.cs` reads the placement package. Selecting a map, adding a placed stock entity, and installing a new vehicle are three distinct operations.

For example, `examples/starters/starter-worksite.groundwork-simulator-map` is a map archive. For camera scenery, `camera_scenery_01410.bake` follows the archive manifest to the project JSON and height grid, looks up recognised entity types, and applies position, heading, scale and elevation. Its output begins with `GWSRCN01`, the format version and the number of fixed-size records. It represents objects in the camera view. It does not register new terrain collision.

## Vehicle package, registration and native behaviour

`Vehicle Mod Loader/vehicle_package.py` implements `pack_vehicle`, `vehicle_payloads` and `read_package`. A vehicle package carries a manifest and a GLB. Runtime-specific validation also checks declared rig, artwork and audio entries. Inspect the starter loader with the builder's `--project . --validate examples/starters/starter-loader.gwsvehicle` command. It returns ID `starter-loader` and content SHA-256 `3c3d8fe6254fb1e7d69e20ee65e86043dd2f2014d7fcb7921f0f50d21ba7e741`. A separately sealed copy returned the same logical digest. `package_protection.py` handles the protected envelope and key selection. Use the key directory override for disposable authoring tests.

A manifest's runtime selects a supported integration. It cannot define arbitrary machine physics. The fleet builder checks the selected vehicle IDs, package combinations, rigs and required native files before assembly. `Steam01410/build_playthrough_models.py` handles model payloads; `Steam01410/assemble_qa.py` composes the checked build with equipment-specific adapters. `runtime/steam_01410_layout.py` records Steam build 27121279 and verifies the input image before isolating its save profile. This is a game-update boundary. Retain the separate legacy builders and compatibility seeds when working on a newer game.

| Equipment | Source contract and limitation |
|---|---|
| Volvo L120H | The loader package selects the loader integration. Optional dash, lights, model and audio routing are separate from its underlying hydraulic behaviour. See `runtime/build_volvo_override.py` and `Steam01410/volvo_dash_01410.py`. |
| Volvo EC530EL | `vehicle_package.py` pairs the EX-76 runtime with the EC530EL ID. `Steam01410/EC530EL/runtime_live.py` connects levelling and cab textures; `mirror_bridge.py` supplies the camera bridge. Geometry alone cannot exercise levelling or bucket controls. |
| Volvo EC950EL | The catalogue and `runtime/vehicle_dealer_ids.py` include it. The checked branch's fleet allowlist excludes its ID. `excavator_rig.read_rig` and EC950 assets in the tree do not prove it can launch. Integration must reconcile the released fleet and newer Volvo work. |
| Scania G500 XT 6x4 | `fleet_runtime_01410.prepare` requires a rig and `scania_cab_placements` reads the driver camera from it. Wheelbase, axle physics, shaft and wheel binding have separate versioned modules. |
| MAN TGS Hooklift | `vehicle_man.py` extracts drawbar assets. The 0.1.4.10 builder requires the drawbar, light layout and hook-motion track. `man_drag_actuator_01410.py` and `man_truck_hooklift_01410.py` provide machine-specific integration. |
| UK Aggregate Tipper | `vehicle_tipper.validate_cargo_pair` checks the PTO dependency. The fleet stage includes the PTO configuration and tipper bed, visual and walk components. Preserve trailer IDs and saved links across reloads. |

A rig supplies the local frames, model parts and pivots needed by its supported adapter. For excavators see `excavator_rig.py`, `ec530_rig.py` and `Steam01410/ec950_rig_01410.py`; the package path and runtime select which data are consumed. Pin travel, cylinder alignment under load, ground contact, fill/unload and hitch release each need a game test. For keyboard, gamepad and joystick regressions, compare stock and private runtime on the same Steam build, profile settings and device. `tools/Compare-GroundworkControllers.ps1` is a diagnostic entry point. The base-game combined bucket attach/detach binding and launcher-layer audio are independent test variables.

## Dealer and save lifecycle

`runtime/vehicle_dealer_ids.py` reserves L120H ID 28, Scania 24, EC530EL 3, EC950EL 4 and UK tipper 0xfe. `loader_offers` reserves published IDs before allocating local loader slots. A dealer ID is separate from a package ID and the machine's native type. `Steam01410/dealer_catalogue_01410.py` prepares game-side offers. Purchase, spawn and delivery are separate checkpoints after a valid offer appears.

```text
enabled package IDs -> fleet_save_profile -> shared.json save_profile
profile + slot -> slot-NN.groundwork-simulator
               -> slot-NN.groundwork-simulator.launcher-mods.json
fresh launcher -> CheckVehicleSave -> compare category:ID keys -> allow or report mismatch
```

`fleet_save_profile` sorts distinct mod IDs before hashing. For the PTO and UK tipper selection, either order returned `gws-map-25f6e0d91116`. `Store.RecordVehicleSave` writes the selection receipt; `CheckVehicleSave` detects both missing and newly added packages. A copied numbered trailer-profile save was used to exercise these methods with a new Store. The save bytes survived and removing the trailer from the selection was rejected. Game-side trailer references and hydraulic state still need a driving and reload test.

## Cache and extension boundary

The existing fleet runtime identity and receipt remain responsible for the executable, sidecars and package selection. Its stock asset pack stamp uses size and time. Do not interpret that stamp as a cryptographic integrity check. The new shared function `Steam01410/camera_scenery_01410.worksite_scenery` caches only the scenery layer common to fleet and map staging. The generation inputs are the 0.1.4.10 build and generator version, complete staged map bytes, and the existence and bytes of both tree metadata files. Package ordering, controls, profiles and dealer IDs do not enter the scenery algorithm; their effects on the staged map do enter its hash. Bump the generator version after changing dimensions, palettes or format. The legacy `bake` function remains the reference implementation.

Cache records bind their input key to an output checksum. Readers also check magic, count, version and expected payload length. A writer publishes a single record by same-directory replacement. Concurrent misses may duplicate computation. Unwritable caches permit uncached generation, and maps over 64 MiB take the original streaming path. Set `GROUNDWORK_DISABLE_SCENERY_CACHE=1` before launching to force generation. Cache files are private derivatives under the runtime library's Camera scenery folder. No eviction policy is implemented.

For a new vehicle, first extend a supported package contract with a specific validated rig and stable ID. Add a version-scoped adapter only for behaviour the game cannot already express. Keep native input verification and existing failure behaviour inside that adapter. The existing package reader and the versioned fleet assembly boundary are the narrow extension points. No general third-party binary plugin interface was verified.

## Provenance and verification limits

The evidence here comes from the named source functions, package fixtures and local checks. The original reverse-engineering method for individual native adapter locations was not established. Existing tests in `Steam01410/tests` record intended dealer, PTO, steering, linkage and hitch cases. Their presence is not a fresh pass. Preview 25 and the optional sound preview are independent release comparators. Audio mixer behaviour, other equipment and maps, Steam updates, online play, hardware bindings, actual delivery and game save reload require separate runtime verification. Never migrate a user's only save to establish parity.

## Existing adapter API, rig example and rollback

The repository already includes a cooperative Windows x64 C ABI under `Vehicle Mod Loader/Mod API`. The owning runtime must load the adapter. Its README and `groundwork_mod_api.h` describe a per-truck context with stable entity identity, measured arm and tip phases, body ownership, support and lock state. `gws_hooklift_tick_v1` consumes a versioned snapshot and input and returns the proposed control output. The checked-in DLL test passed input arbitration, tilt, drop/pickup, body detection and telescope on Windows. Installing a stored Scripts / Tools package alone does not activate an adapter.

For a concrete excavator example, `excavator_rig.read_rig` requires upper, boom, stick and tool pivot vectors. It checks the distances between pivots and compares the inside bucket width against the full width. It reads rocker and dogbone linkage pins and hydraulic cylinder endpoints. That validation says a rig can be interpreted. Only the assembled matching game adapter can show whether its attachment geometry, cylinders, contact and tool controls agree throughout travel.

`vehicle_runtime.shared_runtime_folder` hashes the existing sorted-key JSON using the historical 24-character directory prefix. Arrays preserve their order. Each builder still determines which inputs belong in its record. The 0.1.4.8 dealer and 0.1.4.10 fleet builders share `stage_stock_files` for required files, optional shaders and stock assets. The legacy MAN path still treats shaders as required. Existing valid runtime folders and save profile identities stay usable. The fleet validator rejects a changed full-runtime executable; automatic repair in this branch applies to the scenery derivative only.

### Local parity matrix

The comparison used a private Windows QA directory, physical copies of the Steam inputs and copied packages. The verified stock executable hash was `42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f`. Preview 25 was rebuilt locally from c6f96f8 as a comparator. Its package acceptance is a separate result.

| Area | Observed on GSUK-AJ-01 | Outstanding |
|---|---|---|
| Desktop launcher | Full Windows build succeeded. The WinForms Play → Mods → Refresh interaction showed the busy cursor, disabled launch, persisted a map to a disposable configuration and restored controls. Invalid typed window size produced an actionable footer. | Installed entry point and real game launch. |
| L120H | Packaged helper validated the copied package, built from copied Steam files and reused the same runtime on repeat. | Hydraulic controls, dash, audio volume and gameplay. |
| Scania, MAN, UK tipper and PTO | Built all four together. Existing emulation tests passed all four trailer offers, ordering, owned counts and delivery, PTO phase/hitch gating, and hooklift control selection. Stock wheelbase adapter fixture passed ten cases. Missing PTO produced the dependency message. | Physical purchase, delivery, steering, hooklift, trailers, real keyboard/controller/joystick and force/contact under load. |
| EC530EL and EC950EL | Both copied packages failed on the branch with unexpected excavator.rig.json. The locally rebuilt Preview 25 helper accepted the same files. | Release blocker. Reconcile package reader, fleet assembly, rig and native adapters together before enabling these packages. Test bucket controls, sound and save reload on the same build. |
| Trailer save and profile | Copied slot 09 from a tipper profile. A fresh Store accepted the recorded trailer selection and rejected its removal. Save bytes compared equal after the test. | The contents of the slot were never loaded by the game. |
| Maps and placement | Authoring checks on copied High Fell, Blackridge, Quarry Site Office, Aggregate Bay and Gold Cleanup packages. Staged camera output matched the original byte for byte. | In-world placement, collisions and stock-versus-modded controls. |
| Package formats | Plain and sealed starter loader validated to the same logical digest. Control Dial and Groundwork PTO packages passed authoring checks. | Live downloads, self-update, uninstall, legacy versions and other equipment. |
| Multiplayer and separate work | No online session. The crane and Volvo tasks were inspected only as separate workstreams. | Host, join, synchronisation, controller hardware and full game launch timing. |

**Matched measurements.** Each scenery sample started a new Python process with the same import alias required by the original source entry point, physical stock map, tree metadata and output path. Each series started with an empty application cache. Times in milliseconds were 939, 869, 831 on the checkpoint and 859, 313, 271 after the change. OS caches were not flushed. All results were 888,536 bytes with SHA-256 `8801b8e391d9a3ba5ab4ed449e70dcbb909ddf902c67b7d4d1983315e5e27d93`. A warm call was also exercised with generation forbidden. Tests covered concurrent publication, a corrupt record, a change to only the tree metadata, a failed regeneration retaining the prior output, and the explicit uncached fallback.

On the copied L120H package and Steam input, the Preview 25 packaged helper took 16.59 s cold and 3.55 s warm to prepare the fleet. The staged refactor at 360d2e8 took 13.17 s and 3.05 s. These are two distinct branches and single runs. They do not isolate a speedup from this refactor. At 6fd0c7f the frozen helper failed its Control Dial import and the Windows launcher failed compilation; there is no unmodified packaged cold/warm baseline.

**Return to the previous runtime.** This work did not replace the installed launcher. For the excavators, keep using the prior working launcher/runtime pair with the original profile and matching package set. Keep the corresponding shared.json, save receipt and numbered slot together. Do not overwrite the live slot with QA copies. For scenery-only diagnosis set `GROUNDWORK_DISABLE_SCENERY_CACHE=1` in the launcher's environment. To inspect the exact original source while retaining the refactor and crane work, use `git worktree add --detach /srv/groundwork/work/launcher-checkpoint-review checkpoint/launcher-refactor-20261211` with an unused destination. The checkpoint has known build failures; it is a source rollback reference, not a replacement for the prior working binary.
