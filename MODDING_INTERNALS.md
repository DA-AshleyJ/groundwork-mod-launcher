# Groundwork modding internals

**Historical refactor record.** The comparisons below describe the named source snapshots. For current supported features and release downloads, see the [repository README](README.md).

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
| Volvo EC950EL | The catalogue and the versioned dealer table register this machine. The reader requires the EC950EL JSON rig. The fleet stage emits assets/rigs/v0950.rig.ron, stages the optional display adapter and passes the validated rig to the model builder. Its numbered dealer ID is separate from the EC530EL's. |
| Scania G500 XT 6x4 | `fleet_runtime_01410.prepare` requires a rig and `scania_cab_placements` reads the driver camera from it. Wheelbase, axle physics, shaft and wheel binding have separate versioned modules. |
| MAN TGS Hooklift | `vehicle_man.py` extracts drawbar assets. The 0.1.4.10 builder requires the drawbar, light layout and hook-motion track. `man_drag_actuator_01410.py` and `man_truck_hooklift_01410.py` provide machine-specific integration. |
| UK Aggregate Tipper | `vehicle_tipper.validate_cargo_pair` checks the PTO dependency. The fleet stage includes the PTO configuration and tipper bed, visual and walk components. Preserve trailer IDs and saved links across reloads. |

A rig supplies the local frames, model parts and pivots needed by its supported adapter. For excavators see `excavator_rig.py`, `ec530_rig.py` and `Steam01410/ec950_rig_01410.py`; the package path and runtime select which data are consumed. Pin travel, cylinder alignment under load, ground contact, fill/unload and hitch release each need a game test. For keyboard, gamepad and joystick regressions, compare stock and private runtime on the same Steam build, profile settings and device. `tools/Compare-GroundworkControllers.ps1` is a diagnostic entry point. The base-game combined bucket attach/detach binding and launcher-layer audio are independent test variables.

## Dealer and save lifecycle

`runtime/vehicle_dealer_ids.py` reserves L120H ID 28, Scania 24, EC530EL 3, EC950EL 4, Dunfell Q52 12 and UK tipper 0xfe. The Q52 uses the `dunfell-q52` package ID and WL-98C native kind 29. It can be enabled alongside the L120H. `loader_offers` reserves published IDs before allocating local loader slots. A dealer ID is separate from a package ID and the machine's native type. `Steam01410/dealer_catalogue_01410.py` prepares game-side offers. Purchase, spawn and delivery are separate checkpoints after a valid offer appears.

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
| EC530EL and EC950EL | The original checkpoint rejected both archives. The refactor now validates the unchanged release archives and accepts them through the packaged launcher's import path. See the excavator checks below. | Driving, sound mixer, actual delivery and in-game save reload. |
| Trailer save and profile | Copied slot 09 from a tipper profile. A fresh Store accepted the recorded trailer selection and rejected its removal. Save bytes compared equal after the test. | The contents of the slot were never loaded by the game. |
| Maps and placement | Authoring checks on copied High Fell, Blackridge, Quarry Site Office, Aggregate Bay and Gold Cleanup packages. Staged camera output matched the original byte for byte. | In-world placement, collisions and stock-versus-modded controls. |
| Package formats | Plain and sealed starter loader validated to the same logical digest. Control Dial and Groundwork PTO packages passed authoring checks. | Live downloads, self-update, uninstall, legacy versions and other equipment. |
| Multiplayer and separate work | No online session. The crane and Volvo tasks were inspected only as separate workstreams. | Host, join, synchronisation, controller hardware and full game launch timing. |

**Matched measurements.** Each scenery sample started a new Python process with the same import alias required by the original source entry point, physical stock map, tree metadata and output path. Each series started with an empty application cache. Times in milliseconds were 939, 869, 831 on the checkpoint and 859, 313, 271 after the change. OS caches were not flushed. All results were 888,536 bytes with SHA-256 `8801b8e391d9a3ba5ab4ed449e70dcbb909ddf902c67b7d4d1983315e5e27d93`. A warm call was also exercised with generation forbidden. Tests covered concurrent publication, a corrupt record, a change to only the tree metadata, a failed regeneration retaining the prior output, and the explicit uncached fallback.

On the copied L120H package and Steam input, the Preview 25 packaged helper took 16.59 s cold and 3.55 s warm to prepare the fleet. The staged refactor at 360d2e8 took 13.17 s and 3.05 s. These are two distinct branches and single runs. They do not isolate a speedup from this refactor. At 6fd0c7f the frozen helper failed its Control Dial import and the Windows launcher failed compilation; there is no unmodified packaged cold/warm baseline.

**Return to the previous runtime.** This work did not replace the installed launcher. For an excavator regression, return to the prior working launcher/runtime pair with the original profile and matching package set. Keep the corresponding shared.json, save receipt and numbered slot together. Do not overwrite the live slot with QA copies. For scenery-only diagnosis set `GROUNDWORK_DISABLE_SCENERY_CACHE=1` in the launcher's environment. To inspect the exact original source while retaining the refactor and crane work, use `git worktree add --detach /srv/groundwork/work/launcher-checkpoint-review checkpoint/launcher-refactor-20261211` with an unused destination. The checkpoint has known build failures; it is a source rollback reference, not a replacement for the prior working binary.

### Excavator compatibility follow-up on Steam build 27121279

The checkpoint allowed tractor.rig.ron as the only rig member and paired the EX-76 runtime exclusively with the EC530EL ID. Commit 0921c3d ports the published Preview 25 contract. An EX-76 package may carry the single root member excavator.rig.json for either supported Volvo ID. EC950EL requires it. EC530EL retains the older rigless variant. The named member has a 64 KiB limit, must match the manifest path, size and SHA-256, and must pass the corresponding ec530_rig.read_ec530_rig or excavator_rig.read_rig schema check. The archive member set and sealed-envelope reader continue to enforce their existing checks.

The fleet passes each validated rig to its matching 0.1.4.10 model and dealer adapter. A rig can change pin spacing, the cab view and display selection. The EC950EL also emits a private assets/rigs/v0950.rig.ron. The versioned excavator display, lights and controller come from committed c6f96f8. The launcher selects local vehicle settings for either excavator and applies Preview 25's EC950EL content-hash compatibility mapping when deriving a 0.1.4.10 map-save profile.

| Unchanged release archive | SHA-256 | Packaged launcher checks |
|---|---|---|
| Volvo EC530EL | 7b9bd9ee281705e8b31478b286b36cc093f0eda343025c3a81d706f242f720a7 | Import retained exact archive bytes. Individual and combined preparations succeeded. |
| Volvo EC950EL | 2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6 | Import retained exact archive bytes. Individual and combined preparations succeeded. |

A Windows harness invoked Store.Import and Store.PrepareVehicles in the built Groundwork Mod Launcher.exe with private home, game-copy and save roots. The second combined preparation returned the same executable. Its SHA-256 matched a separate Preview 25 preparation at 404cdff933b04f4ae0911143f418f95d098d69e8c5f1270c2bd643fb86e1aafa. The save-profile file, generated EC950 rig and camera scenery matched byte for byte. The rebuilt controller DLL had an identical code section, but the DLL files differed in timestamp and read-only data. Audio mixer behaviour remains unverified. The old and current EC950 package hashes both produced map-save profile gws-map-1e4f1b0d8a1f in both launcher assemblies on the same map input.

Run Steam01410/tests/verify_excavator_packages.py with a directory containing both release archives. It accepts the valid rigs and old rigless EC530EL variant, and rejects undeclared members, an unexpected subdirectory, changed payload digest, invalid rig schema and rigless EC950EL. Independently sealed copies validated with an explicitly isolated QA key directory. The sealed EC950EL failed with an empty key directory. A direct EC950EL controller test exercised grade and stick inputs, and the released GLB and rig passed the lift, stick and bucket linkage travel checks.

A seven-package private runtime containing both excavators, L120H, Scania, MAN, UK tipper and PTO passed dealer preview lookup, purchase dispatch, separate excavator delivery and ownership, trailer delivery and ownership, PTO phase and hooklift emulation. Both excavators also passed their individual dealer tests. These tests stop before game startup. A separate crane launcher and game were running, so real driving, device bindings, audio, terrain interaction, multiplayer and in-game save reload remain outstanding.

For a source comparison immediately before this compatibility change, create a fresh detached worktree at 0190902. That revision reproduces the reader rejection. For play, the previously installed launcher and its matching runtime remain the fallback. This verification did not install a launcher, publish an update or open a live save.

### Final catalogue and launcher acceptance

All ten Preview 25 catalogue IDs were matched to unchanged local fixtures by their published package SHA-256 or logical content SHA-256. The two protected add-ons use sealed envelopes. In an isolated launcher home with a temporary game folder, both the rebuilt Preview 25 and refactor launcher imported each of the ten fixtures byte for byte, saved the selection, and loaded all ten entries with a fresh Store. `GitHubCatalogue.InstallOrder` placed Groundwork PTO before MAN and UK tipper. The same Store rejected an invalid package, blocked removal of PTO while dependants were enabled, archived PTO after they were disabled, then reimported it and reloaded all ten entries. This exercises package installation into the temporary Mods folder and the non-destructive removal path. Permanent deletion, download and update remain untested. The test fixtures were local copies. It did not contact GitHub.

| Catalogue entry | Package acceptance | Private runtime or adapter check | In-game check |
|---|---|---|---|
| Volvo L120H | Pass in both launchers | 0.1.4.10 build and warm reuse pass; fleet regression pass | Not run |
| Volvo EC530EL | Pass in both launchers | Individual and combined build, dealer emulation pass | Not run |
| Volvo EC950EL | Pass in both launchers | Individual and combined build, dealer emulation, rig linkage and grade/stick adapter checks pass | Not run |
| Scania G500 XT 6x4 | Pass in both launchers | Combined fleet build and wheelbase fixture pass | Not run |
| MAN TGS Hooklift | Pass in both launchers | Combined fleet, PTO and hooklift emulation pass | Not run |
| UK Aggregate Tipper | Pass in both launchers | Combined fleet, trailer offer and PTO emulation pass; copied save receipt reload pass | Not run |
| Groundwork PTO | Pass in both launchers | Dependency order and protected removal pass | Not run |
| Groundwork Control Dial | Pass in both launchers | Packaged launcher prepared a private 223,732,736-byte executable through `Store.PrepareControlDial` at a 122-character path | Not run |
| Blackridge Quarry | Pass in both launchers | Refactor Store prepared a private map runtime | Not run |
| High Fell Quarries v7 | Pass in both launchers | Refactor Store prepared a private map runtime | Not run |

The first Control Dial `Store.PrepareControlDial` acceptance call failed because its deeply nested Windows QA path exceeded the legacy path limit. A focused retry used a fresh short disposable root and isolated settings, package-key, save and runtime paths. The packaged launcher imported the unchanged fixture and prepared a private 223,732,736-byte executable at a 122-character path. The game was not started. Long Windows paths remain a route limitation. An existing 0.1.4.8 compatibility path and matching executable hash were found, but no private 0.1.4.8 launch or behaviour test was performed. Multiplayer remains limited to the launcher's existing beta route and was not exercised.

The acceptance run discovered no new duplication suitable for a small safe install refactor. `Store.Import` and `ArchiveMod` already share package inspection and the Mods directory checks, while `GitHubCatalogue.InstallOrder` owns the download dependency traversal. This pass made no further source changes. A crane launcher and a shared game instance were active during the checks. The acceptance run used only copied game input, temporary profiles and a private runtime library.

### Launcher appearance follow-up

The WinForms launcher retains its dark industrial palette and existing navigation. The later appearance pass softens the background colours and rounds the action buttons, category controls, search surround, library and detail surfaces, image previews, session setup and package cards. The Play to Mods to Refresh interaction, busy state, persisted library and invalid window size feedback passed after the style changes. A private Windows build succeeded. The launcher was not installed or shown over the active crane game for visual sign-off.

### Drag and drop package intake on the isolated branch

**Verified in source and private launcher QA.** `Launcher.PackageDragEnter` and `PackageDragDrop` accept file drops from the Play or Mods view and route them to the existing `ImportFiles` path. The install picker uses the same path. A direct drop accepts `.gwsvehicle`, `.gwsmod`, `.groundwork-simulator-map` or an outer ZIP containing those packages; it does not accept loose executables or scripts. The Mods tab displays the result. Import still copies accepted packages into the configured game's `Mods` folder, and the selected game session still uses the established private runtime rather than a stock executable with dynamic plugins.

`Store.ExtractPackageBundle` stages outer ZIP members under the launcher's private home, allowing only safe paths and recognised Groundwork package filenames. It rejects duplicate filenames, more than 64 archive members or 32 packages, entries over 256 MiB and total uncompressed contents over 512 MiB. `Store.StagePackageBundle` validates every extracted package and rejects duplicate category/ID keys before any package is copied into `Mods`. Vehicle packages use the existing runtime reader; map and add-on archives now also pass `modkit.check` whenever the picker, drop or folder refresh inspects their contents. Unchanged known files on refresh retain the existing size-and-time fast path. `Store.Import` retains its hash check and temporary-copy publication. The existing PTO dependency and saved enable-state rules still apply after import. A ZIP with a copy error after validation can leave earlier successfully imported packages; the result dialog names each failed member. Archive validation establishes structure and integrity, not the publisher's identity or the safety of executable code in an untrusted package.

The private Windows launcher compiled from this branch. A hidden WinForms harness started on Play, dropped three unchanged package formats both directly and from a nested-folder ZIP, then observed the Mods view, byte-identical installed files, persisted library entries and the UK tipper disabled without PTO. Tests rejected a loose EXE drop, unsafe paths in an inner package and outer ZIP, an extra EXE in an outer ZIP, duplicate mod IDs and a malformed inner package before installation. All ten unchanged Preview 25 catalogue fixtures passed the bundled authoring checker. These checks did not start the game or exercise an actual File Explorer drag gesture; no launcher was installed or published.

The future target is Groundwork's own in-game Mods screen and an untouched Steam executable, with no external launcher. See [native mod support requirements](docs/STOCK_GAME_MOD_API.md). No game-side registration interface was verified in build 27121279.
