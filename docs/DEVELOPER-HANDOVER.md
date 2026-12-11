# Groundwork Simulator modding: developer handover

**Historical snapshot:** taken before Preview 26 publication on 11 December 2026, Europe/London. For current downloads, package inventory and coverage, see the [Preview 26 release notes](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-26) and [current mod guides](mods/README.md). Treat the candidate paths and next steps below as an integration record. **Audience:** an experienced developer taking over the Groundwork Mod Launcher, its native vehicle adapters and the mod catalogue. **Status rule:** this document distinguishes the public release, maintained source, isolated test builds and proposed fixes. Recheck GitHub, Steam, Git status and the running game before acting; none of the dated hashes below implies that the same binary is still installed.

## 1. What this project is

Groundwork Simulator is the game developed by XYZ STUDIO. The Groundwork Mod Launcher is a separate, Ashley-led Windows application and modding toolchain. It reads a player's own Steam installation, validates mod packages, prepares version-specific game sessions, stages native vehicle and equipment adapters, manages per-session saves, and offers a catalogue of GitHub-hosted mods. The public release is a **standalone Windows x64 app**; players do not need Python. Developers use Python, C/C++, C# and asset tools to build and test it.

This is an agent-orchestrated project. The game has no general public vehicle SDK in the checked builds, so vehicles such as the Volvo excavators and MAN Hooklift use carefully version-pinned native adapters. A valid archive or Blender rig is only one layer: the game's constructor, collision, work solver, controls, dealer, save format and render path must each be checked in the running build.

The FS25 Volvo EC530EL and EC950EL donor comes from the [Mod Network listing](https://mod-network.com/en/fs25-mods/detail/104394/volvo-ec530el-amp-ec950el-v1000), credited there to FS Miner and CYSG. The ports are attributed as FS25-to-Groundwork conversions in the launcher docs. Other asset credits and licences are in the repo's `CREDITS.md`. Preserve original donor archives and their hashes; never assume an online video's availability grants redistribution of its audio.

## 2. Authority, locations and safe working rules

The **maintained source** is `/srv/groundwork/source/groundwork-mod-launcher` on the project's development host. Generated builds, release candidates and QA live under `/srv/groundwork/work`. A Windows network mount of that host is not an independent source checkout. Prefer SSH for Linux operations. The laptop's working directories and the user's Steam installation are separate from the maintained source. Host access details and credentials belong in the private project instructions, not this public handover.

At this snapshot the maintained checkout is on `crane/dr64-adapter` at local commit `6fd0c7ff8b29406d02c99fc89fa4fa328966884f` with many modified and untracked crane and launcher files. **Do not reset, pull across, clean or build a release from that dirty tree.** Cut a sibling worktree from the verified public tag or an explicit integration commit; keep each candidate's build and QA output under `/srv/groundwork/work`. Concurrent agents must not edit the same files or launch competing game sessions on the laptop.

Read in this order for an operational task:

1. `/srv/groundwork/source/groundwork-mod-launcher/AGENTS.md` and `CLAUDE.md`, the local `groundwork-development` skill and its references, and `groundwork-vehicle-porting` for a vehicle.
2. `/srv/groundwork/work/release-process/CURRENT.md` for the relevant issue, then its named QA receipt.
3. `/srv/groundwork/work/release-process/RUNBOOK.md` and `CHECKER.md` before integration or publication.
4. The current source, public release and exact Steam build. The repo `README.md` and older skill project-state notes contain historical sections; they are useful entry points, not proof of current capability.

The project instructions require one SSH command at a time, a cheap diagnosis before repeated work, preservation of the Playthrough, and confirmation before genuinely destructive operations. Use a disposable numbered save and separate profile with Steam Cloud and autosave off for native QA. Test the exact candidate binary; a green fixture on another build cannot be carried forward. Check C: space before Windows builds (the release runbook targets 15 GB spare; below 8 GB it says stop and resolve storage first). Keep large capture files on dev2.

## 3. Public release versus work in progress

Before Preview 26 was published, GitHub `releases/latest` resolves to [Launcher Preview 25](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-25), released on 8 December from commit `c6f96f8837cb07eb18ff4508fdefb7f4c81f38f4`. The release targets **Steam 0.1.4.10, build 27121279**. The checked `game.exe` SHA-256 is `42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f`. Preview 25 contains ten catalogue mod packages and six launcher/installer/uninstaller/checksum assets, sixteen GitHub assets in the API inventory. Its release notes say package validation, an isolated runtime preparation, and automated dealer/trailer/PTO checks passed; they expressly do not claim physical-controller or multiplayer testing.

The public catalogue is fetched from [`downloads/mod-catalogue.json` on main](https://raw.githubusercontent.com/DA-AshleyJ/groundwork-mod-launcher/main/downloads/mod-catalogue.json), and the launcher checks the GitHub latest release API for launcher updates. At the time of this snapshot it resolved all ten catalogue packages to Preview 25. The launcher verifies download hashes. Do not replace a public catalogue hash or tag based on a local build. Confirm the release asset list and downloaded hashes independently after upload.

There are **private, unshipped** candidate fixes after Preview 25. The Volvo integration source is `/srv/groundwork/work/qa/volvo-integration-preview26` at `5bf2ed01952021fa308f71b6cabc095ee02cbc3c`. It combines a custom Volvo audio route, an EC530EL camera midpoint and an EC950EL tooth-origin correction. Its private combined runtime receipt is available from the project owner (runtime EXE SHA `cd93de41f45adc487d0d6402b9deaa057bd7277fd06d8cddebb093816d326763`; DLL SHA `9ad0fcb5189ccd682b2ee69722e3a9a659323f20657bd6e5334ed25ccf370fd7`). **This is not Preview 26 and has not been published.** See the feature-specific gates below before using it.

The new Windows launcher design has clean source chain `c6f96f8 → e0639a6 → 410cd99 → 4a9a3cc`. A **private source-only integration** merges it with the Volvo candidate at `941b3f0999a225142e4805826f45a909405312cf`; no Windows binary has been built from that merge. The latest *built* designed-launcher kit is `/srv/groundwork/work/releases/windows-ui-20261211-4a9a3cc`, with **seven live journeys and redistribution rights still pending**; the release checker reports eight blockers. It embeds the **same ten package bytes** as Preview 25 and is a UI candidate, **not** a gameplay-fix release. It passed local pointer/focus/resource checks and was installed locally, and Preview 25 was still public at that point. The candidate's `GitHubCatalogue.LauncherPreview` was 25. The later published Preview 26 has its own integrated source and release assets.

## 4. Repository and runtime architecture

The [main GitHub repository](https://github.com/DA-AshleyJ/groundwork-mod-launcher) mirrors the launcher source. Important areas:

| Location in maintained source | Responsibility |
| --- | --- |
| `Vehicle Mod Loader/NativeLauncher/` | C# WinForms standalone launcher, layout, installer/uninstaller, save browser, GitHub catalogue and mod update UI. `GitHubCatalogue.cs` contains the raw catalogue and release API URLs; `GitHubMods.cs` drives install/update/uninstall. |
| `Vehicle Mod Loader/NativeLauncher/runtime_entry.py` | Entry point embedded in the standalone Vehicle Runtime Builder. |
| `Vehicle Mod Loader/Steam01410/` | Steam 0.1.4.10 fleet builder, dealer catalogue, machine-specific native patches, controls and tests. This code is tied to the exact checked game executable. |
| `Vehicle Mod Loader/Steam01410/EC530EL/` | Volvo controller, instrument, audio, mirror/scenery and levelling components. The EC950EL can share selected code but needs exact machine-ID guards. |
| `Vehicle Mod Loader/NativePTO/` and `PTO/` | Shared PTO library, equipment profiles and tipper/cargo support. |
| `Vehicle Mod Loader/vehicle_package.py`, `vehicle_man.py`, `vehicle_tipper.py`, `excavator_rig.py` | Package readers/builders and rig contracts. |
| `runtime/vehicle_dealer_ids.py` | Reserved dealer IDs; this is part of the save contract. |
| `tools/modkit.py`, `tools/convert_assets.py` | Authoritative package validator/packer and asset converters. |
| `MOD-AUTHORING.md`, `docs/INSTALLING-MODS.md`, `docs/mods/` | Developer guide, player install guide and individual mod pages. |
| `downloads/mod-catalogue.json` | GitHub mod list, release tags, SHA-256s and dependencies. |
| `examples/` | Starter archives and source manifests. |
| `build.ps1`, `package-windows.ps1`, `.github/workflows/` | Windows builder, packaging and CI. |

`build.ps1` compiles the native PTO/cargo/Volvo components with Visual Studio C++ x64 tools, bundles the Python runtime builder with PyInstaller, then compiles the C# launcher with the Windows .NET Framework 4.x compiler. Its `-FleetPackagesDirectory` option embeds validated packages into a fleet setup executable; `-ReleaseKeyFile` takes a 32-byte SHA-256-named key for protected packages. Local developer builds require 64-bit Python 3.14 and the recorded requirements; a player's installed EXE does not. The current dirty source includes crane build paths that are **not** proof of public support. A release build must pin a clean worktree, dependencies, package input directory and exact output hashes.

The launcher uses the player's `game.exe` and assets to construct a separate modded runtime. Do not ship stock game binaries as release assets. The same package manifest ID, stable dealer ID, native machine type and rig binding are different identities. A new model can have a valid archive but no dealer offer, or a dealer offer that still spawns a stock model. Validate each layer.

## 5. Package contracts, rigs and shop identities

The authoritative package checker is `tools/modkit.py` (also bundled in the Windows runtime builder). All archives need a root-level UTF-8 `manifest.json`; no extra enclosing folder. It rejects unsafe paths, duplicate names/IDs, malformed JSON, non-finite coordinates, inconsistent hashes and map geometry errors. A successful `check` means the file parses, **not** that the game can drive, dig, tip or save it.

* `.gwsvehicle`: root `manifest.json` and self-contained `model.glb`; optional thumbnail, recognised mono PCM16 48 kHz WAVs, and the adapter-specific authored rig. Keep model, rig, thumbnail and payload hashes in one distributable package. `tt64-tractor` requires `tractor.rig.ron`. The EC950EL `ex76-excavator` profile requires `excavator.rig.json`; the EC530EL uses its existing bindings. The generic `wl19` and `volvo-full-dash` profiles are separate contracts. For the 0.1.4.8 WL-19 loader, exactly fourteen flat sibling mesh roots in the documented order are required; **do not apply this node order to every machine**.
* `.groundwork-simulator-map`: root manifest, `project.json` and the full declared terrain/export entries. Its content hash covers uncompressed declared entry bytes in archive order except the manifest. Changing spawn, terrain or a vehicle reference requires consistent map/project/save references and a repack; do not hand-edit only one JSON value.
* `.gwsmod`: native equipment/runtime packages (MAN, UK trailer, PTO, Control Dial) or placement packages for Items, Production Facilities and Prefabs. Placements need an exact target map slug and valid in-bounds coordinates. A placement of a stock asset is different from custom GLB prop registration.
* Scripts/Tools can be imported as runnable `.exe`, `.cmd`, `.bat` or `.ps1`. A stored `.gwsmod` tool archive is not an automatic game DLL/plugin API.

The stable Steam 0.1.4.10 dealer IDs documented in the source are: MAN Hooklift machine **2**, EC530EL **3**, EC950EL **4**, Scania XT **24**, Volvo L120H **28**; MAN drawbar **251**, MAN flatbed body **252**, MAN tipper body **253**, and UK Aggregate Tipper **254** in equipment. Maps, PTO and Control Dial have package IDs but no dealer offer. Reusing or reordering published IDs can break saves. Run the exact-build `check-vehicle-ids` and dealer fixtures with the entire intended package set and dependencies.

The UK Aggregate Tipper's public catalogue dependency is `groundwork-pto`. The source authoring guide also describes shared PTO staging for MAN. Always inspect the current package manifest and catalogue because these dependency declarations are not identical in every historic build. A protected archive's plaintext `content` identity can differ from its encrypted file SHA; preserve both fields when updating the catalogue.

## 6. The ten Preview 25 packages

The table records the Preview 25 catalogue as checked on 11 December. The per-mod pages linked below are useful operating guides and carry screenshots, but some still refer to older preview numbers and should be checked against the actual release.

| Mod and guide | Public file | Role and important boundary |
| --- | --- | --- |
| [Volvo EC530EL](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/volvo-ec530el.md) | `volvo-ec530el.gwsvehicle` | FS25 donor port on EX-76; tracks, slew, bucket and Dig Assist. Public mirrors/rear screen are simplified. New camera/audio work is private. |
| [Volvo EC950EL](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/volvo-ec950el.md) | `volvo-ec950el.gwsvehicle` | Larger excavator with packaged authored rig and dealer ID 4. Its live tooth cut and p3 linkage remain open despite fixture successes. |
| [Volvo L120H](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/volvo-l120h.md) | `volvo-l120h.gwsvehicle` | Articulated loader on a WL-19-derived runtime. The archive has audio cues; a complete model-specific 0.1.4.10 live audio route is not signed off. |
| [Scania G500 XT 6x4](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/scania-xt-6x4.md) | `scania-xt-6x4.gwsvehicle` | Road tractor and fifth-wheel towing. Loaded coupling has previously lifted/tipped the tractor; static contact fixtures do not close that issue. |
| [MAN TGS Hooklift](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/man-hooklift.md) | `man-hooklift.gwsmod` | Carrier plus separately purchased tipper body, flatbed and drawbar; PTO and radial controls. Complete body cycle/collision/cab proof remains build-specific. |
| [UK Aggregate Tipper](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/uk-aggregate-tipper.md) | `uk-aggregate-tipper.gwsmod` | Trailer for loose material. Preview 25 unifies Equipment PTO and held right-stick bed movement. Needs Groundwork PTO; loaded dynamic and persistence tests remain key gates. |
| [Groundwork PTO](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/groundwork-pto.md) | `groundwork-pto.gwsmod` | Equipment hydraulic control panel/library, with separate MAN/UK profiles. |
| [Groundwork Control Dial](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/groundwork-control-dial.md) | `groundwork-control-dial.gwsmod` | Optional dial icons/highlights; machine equipment actions still depend on native adapters. |
| [Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/blackridge-quarry.md) | `blackridge-quarry.groundwork-simulator-map` | Quarry worksite; Preview 25 includes its diesel-station hotfix. |
| [High Fell Quarries v7](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/high-fell-quarries-v7.md) | `high-fell-quarries-v7.groundwork-simulator-map` | Multi-area quarry map; guide describes a freight-yard diesel station and copying older v7 saves. |

Preview 25 catalogue archive SHA-256s, in the same order, are:

| Package ID | SHA-256 |
| --- | --- |
| `volvo-ec530el` | `7b9bd9ee281705e8b31478b286b36cc093f0eda343025c3a81d706f242f720a7` |
| `volvo-ec950el` | `2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6` |
| `volvo-l120h` | `fa09462adf085257ecdff509b6130492c549b5aa463503d14bf9a9bda1195d82` |
| `scania-xt-6x4` | `ee59f14b6ab535e896bbe01deebf80f8661a144d402ccc47c75244f4ea36c269` |
| `man-hooklift` | `07b6def5806eb712a2180fc77ed2a4d811d662ac41a9917333fa6dd855097ae8` |
| `uk-aggregate-tipper` | `ca2e4ce3516eda8592df9ae9957d0cca11fe60d22d2fcd4e09c61d33b0fd4b71` |
| `groundwork-pto` | `82b6f4011f9cc235832645fcbaf8b9f559b450dd124d435bf95100523123acee` |
| `groundwork-control-dial` | `f010f058a7be2d728691813d7760398b0ba6ccded4c6f2dc8e21614b277cf179` |
| `blackridge-quarry` | `171bd7b55a10dbba3143b3c0c77f4b7e9708d18edfef62c80f9af3a9312354a7` |
| `high-fell-quarries-v7` | `06fb9bd8baeb524b775e8726b644c3561883b3fc85f4221c7b44cff6d77cc017` |

## 7. Player install, updates, uninstall and saves

The current Windows launcher is intended to make installation a one-click action: choose **Mods → GitHub mods**, install or update a listed package, and let the catalogue resolve required downloads. The fleet setup embeds the release package set. A manual import through **Mods → Install from file** remains available. Configure the Steam folder containing `game.exe` once. For play, select a map, the desired **Session mods**, an empty or matching save slot, then launch. Vehicles appear through **Field Journal → Machine Dealer** and must be purchased/delivered; a visible mod in the library alone does not prove dealer registration.

The launcher scans the Steam game's `Mods` folder. A duplicate package ID can leave the wrong file active even if a newer filename is present; use its **Folder issues** report and compare manifest IDs/hashes, not filenames alone. The catalogue's `Update all` and individual update paths are in `GitHubMods.cs`; the launcher update path uses the latest GitHub release API. Verify on the installed launcher that it refreshes at open, recognises the release, validates SHA-256 and retains enabled state; source code alone is not an end-to-end update check.

An existing map save with changed mods must be handled through **Your saves → Use existing save…** and an empty copied slot. The launcher backs up the original and uses a per-map/per-package profile. Reopening a tracked slot with missing or additional package IDs is blocked. Disabling or uninstalling a package does **not** remove its spawned equipment from the original save. The uninstaller moves mod packages to `Uninstalled Mods`; saves keep their mod records and can be reopened after reinstall. The separate requested “remove a mod from a copy of a save” feature must be verified on each machine/body class before being described as a general safe-delete function. Never mutate Ashley's Playthrough for QA.

Joystick/gamepad settings and actual device detection are separate. Preview 14+ inherited configured Steam joystick bindings into new/unconfigured profiles; Preview 16 added machine-specific gamepad binding inheritance. Ashley later reported joysticks working, but do not claim every USB device or external user's calibration is proved. Compare Steam direct launch and launcher profile/device logs if a T16000M or other pair appears “Not connected”. Physical controller use, native injected actions and fixture emulation must be labelled separately.

The co-op setup flow compares staged game, map and mod identities and provides a separate code from Groundwork's lobby code. A local host/guest PTO simulation passed, but a real second Steam account and two-PC modded co-op game remain unverified. MAN bulk cargo is disabled in multiplayer. Treat “in theory co-op” as a compatibility target, not a release claim.

## 8. Vehicle authoring and native behaviour lessons

For an FS25 donor, record the original ZIP SHA-256, CRC, store XML, scene paths and authors. The EC530/EC950 wrapper contains separate FS25 ZIPs, with `530.xml`/`Bucket1.xml` and `ec950.xml`. Use the pinned Blender I3D importer, keep donor files untouched, and resolve named track, hinge, cylinder, camera, light, material and fill references from XML. Blender's import may show placeholder/debug materials; rebuild exportable image-based Principled materials, embed textures in GLB and re-import into a blank scene. Transparent glass needs explicit export alpha handling. FS25 shader effects and LOD behaviour do not transfer automatically.

Model moving assemblies separately at real scale. Origins and local axes must match the **native** joint frames, not only the donor's Blender hierarchy. Measure boom, stick, bucket, four-bar, cylinder barrel/rod and their pin endpoints at both end stops and intermediate poses. A ram that fits at rest may detach at full tuck. Collision must track visible teeth, deck, tyres, tracks, ramp and lights, including invisible inherited stock boxes. Test a carried excavator driving onto and off a flatbed at the back, where invisible stock trailer boxes previously blocked it. Check clearances from exterior and cab.

The game constructor can overwrite authored transforms. The DR-64 crane branch is a documented example: bound wheel/deck node translations are replaced by native joint frames, the wheel visual bind negates the spec, and the mast record is hardcoded. The precise reverse-engineered offsets and safe marker gate are in `groundwork-vehicle-porting/SKILL.md`. Do not transplant DR-64 numbers to EX-76, TT-64 or WL-19. Gate any native patch by exact model/machine identity and preserve stock fallback.

For excavator work, the visible tooth, collision contour, packaged pickup marker, Dig Assist tooth and native terrain query are separate. On Preview 25 EC950EL the five-tooth row measured 2.139 m and the native cut width 2.119 m, so increasing width would not correct early digging. In a same-frame native/RenderDoc measurement, the stock cut query was about **2.341 m toward the cab and 0.955 m below** the rendered centre tooth. During an inward stick stroke that point can cut soil while teeth are visibly clear. The private correction shifts query, terrain edit and credited fill coordinates together to the authored tooth, guarded to the EC950EL. Its first paired frame is within 14.3 mm and a 1,001-pose synthetic transform fixture passes. The native producer has dynamic spatial inputs, so a synthetic fixture and one pose **do not** establish correct onset across curl. Required live proof: zero terrain edit/credit in clear air, positive edit/fill at first visible tooth contact, a second simultaneous rendered/native pose, full tooth-row width, dump and save/reopen. See the [authoring guide](../MOD-AUTHORING.md) for the package contract; the private `groundwork-vehicle-porting` skill holds the current cut lesson.

The EC950EL p3 bucket-cylinder chrome eye has also been measured missing the h1 rocker bore by **1.252 m at mid-curl** and **1.160 m at full tuck**; h1/h2 bores are within about 10 mm. A static mesh offset is not a verified repair: a p3-only native patch changed 0.0 mm in the actual draw, while the game normalises the active chrome geometry. Locate and bind the actual per-frame endpoint writer before claiming connected linkage. Evidence is `/srv/groundwork/work/qa/ec950-full-linkage-20261209/private-gpu-capture`.

For fill systems, FS25 capacity/fill XML is source data only. In Groundwork, prove real terrain pickup, cavity display, amount/capacity, weight where supported, unload target and persistence. A bucket monitor number rising is not proof that tooth contact is correct. The tipper's cargo/load/collision and raised-bed physical stability require loaded travel, coupling, turning, reversing and brake tests; a native fixture can pass while a Scania remains visibly lifted by its trailer.

For audio, archive WAVs are not automatically active routes. The Volvo private candidate suppresses six stock continuous excavator cues only for the two exact runtime-spawn Volvo IDs and synthesises custom engine/hydraulic/slew/track layers; stock EX-76 remains unchanged. Eight cue-guard cases, route/mute fixtures and a 180-second loop-seam check passed. Actual in-game listening, game master mute/output switching and machine switching have not. Ashley explicitly excluded bucket impact from the custom-sound requirement; two shared impact one-shots remain stock. The locally supplied EC950 cab MP3 was used in a private audio candidate; resolve its redistribution licence before any public asset inclusion, regardless of whether the video was described as free to view.

For cameras and mirrors, separate a main-camera view switch from a true second view on an in-cab display. The current Volvo CPU sidecar can draw simplified scenery, but does not show all buildings, terrain detail, fences, players and vehicles. The crane's native camera cycle changes the **main** game camera and therefore shows the full scene in the main viewport; it does not demonstrate a concurrent mirror/reverse monitor render target. The attempted far-terrain improvement is private and incomplete. Do not publish it as a full mirror fix or claim 60 FPS without a representative measured run. A real solution needs a second engine camera/render target and proper material/scene layers, or a supported game mod API; verify that path on the exact build before integration.

## 9. Private candidates and open gates at the snapshot

These are pointers for developers, not install instructions for players:

| Area | Current evidence | What remains |
| --- | --- | --- |
| EC950 tooth cut | Private QA receipt available from the project owner. Source commit `5bf2ed0`; candidate EXE `6f3be342…` and DLL `9ad0fcb5…`. Separate instrumented EXE/DLL `c029c814…`/`6d81c6e6…`. Original isolated slot hash `27663c15…` unchanged. | Second simultaneous query/render pose; clear-air zero cut/credit; first-tooth positive cut/fill. A short autoscoop increased bucket fill from about 1.27 to 2.3 m³, but the witness began too late and **did not** prove onset. Do not deploy this as a fix. |
| EC950 linkage | `/srv/groundwork/work/qa/ec950-full-linkage-20261209/private-gpu-capture` and `CURRENT.md`. | Native per-frame p3 endpoint binding, full curl/dump visual proof, self-collision and save/reopen. Prior mesh-only candidate was rejected by owner screenshots. |
| Volvo audio + EC530 eye | Private QA receipt available from the project owner; private EC530 package `8cd7f74be7916940781a3ad3b8e8e0e88793281eded38df2e9b2fe49952d9fdb`. | Audible EC530/EC950/stock comparison, master mute, pause, output and vehicle switch; cab-eye visual framing; asset rights. |
| Volvo mirrors/rear screen | Private partial sidecar work, not in public catalogue. | Full-scene second render target with materials, buildings, vegetation, fences, vehicles and players at acceptable measured FPS. |
| MAN hooklift | Multiple named private receipts in `CURRENT.md`, including the matched arm/track, hook mouth, body latch and PTO/input work. | Exact assembled cab and full load/transport/set-down/re-engage/tip/reopen player journey. Preserve flatbed rear ramp and check invisible rear collision. |
| Scania + UK tipper | `/srv/groundwork/work/qa/scania-uk-load-01410.KFmz9s` and later private candidates; Preview 25 contains UK PTO UI change. | Loaded coupling, tyre contact, stable turns/reverse/braking, steering lock radial action, ram and rear-light collision, discharge and reload. Ashley reported continued tractor lifting in a saved pose; do not dismiss with static fixtures. |
| Volvo L120H sound | `/srv/groundwork/work/qa/l120h-audio-routing-qa-20261208`. | In-game model-specific idle/load/hydraulic listening and controls. Thirteen archive cues exist; only four private routed loops were checked. |
| Liebherr LTM 1050 crane | Separate private crane branch, installer and receipts under `/srv/groundwork/work/liebherr-ltm1050-20261210`. | Hosted CI, physical controller, rated load and donor distribution permission; do not merge its dirty source into a general public fleet by accident. |
| Windows launcher design | Built UI-only source at `4a9a3cc`; private source-only UI+Volvo merge at `941b3f0`; UI-only kit `/srv/groundwork/work/releases/windows-ui-20261211-4a9a3cc`. It embeds the ten unchanged Preview 25 packages. | Seven live journeys plus redistribution rights remain. The release checker exits 1 with eight blockers. Do not publish this as a fleet gameplay update. |

The isolated game probe was stopped because its supposedly hidden window became the OS foreground window while Ashley was unavailable to test. No user save was changed, and no private Groundwork game process remained at that checkpoint. Do not silently retry the same launch/focus sequence. Use a changed, guarded method or arrange a live test window.

## 10. How to finish and publish a release

1. Confirm the actual current Steam build and `game.exe` hash, GitHub latest tag/assets, maintained Git branch/status, running processes and disk space. Record the release base and every package SHA before touching source.
2. Pick a finite release scope and isolate it in a clean worktree. Do not merge all private patches merely because they apply. Keep the crane branch, Volvo experiments and public baseline separate until each candidate meets its player journey.
3. Build the intended launcher with the exact mod package set. Validate every archive with `modkit.py` or the bundled authoring checker, verify stable dealer IDs and dependencies, then run native fixture suites against the exact installer-built runtime.
4. Run each relevant **live** journey in a disposable, Cloud-off save with the same candidate bytes: import/update in the newly designed UI, dealer purchase/delivery, controls and work action, save/reopen, and stock fallback. For a changed UI also test normal and reduced-motion operation where applicable. Do not let a synthetic input stand in for a claimed physical-controller pass.
5. Preserve evidence as a short receipt with candidate/build/package hashes, operator, date, scenario, observable result and failures. Update the matching row in `CURRENT.md`. If any binary changes, invalidate affected live evidence.
6. Create the versioned candidate directory and expected asset-name list. Generate the artifact manifest with `make_artifact_manifest.py`, then run `check_release_gate.py` on its `release-gate.json`. The checker validates integrity/completeness, not the truth of a human attestation. Its exit 1 is a hold. Core gates cannot be excluded by relabelling them “prototype”.
7. Stage the deployment kit and verify source, installer, packages, catalogue, checksum files and rollback hashes. Publish the actual GitHub release only after gates pass. Independently re-fetch the release asset inventory and SHA-256s, then test update and install from the published URLs in a fresh launcher profile. Keep Preview 25 available as rollback until the new release works.
8. Update `README.md`, `docs/INSTALLING-MODS.md`, per-mod pages/screenshots, `CREDITS.md` and the catalogue together. The redesigned-launcher branch has a revised README with current download names, while the older maintained crane checkout still has stale Preview 6 language. Review the exact release branch before copying either version. Mod pages may mention Preview 21/22 features as history. Ensure the one-click path and actual release asset names are accurate.

Release tooling and contract files: `/srv/groundwork/work/release-process/RUNBOOK.md`, `CHECKER.md`, `candidate-template/`, `make_artifact_manifest.py`, `check_release_gate.py`, and `preview25-expected-asset-names.txt`. Preview 25 network baseline is `/srv/groundwork/work/releases/preview25`. The reproducible Preview 25 package/build audit is under `/srv/groundwork/work/releases/preview25/qa-20261208-audio-animation`. The current post-Preview-25 [fix and gate audit](PREVIEW26-FIX-AUDIT.md) inventories each private candidate and the exact new UI kit hashes.

## 11. Fast source and evidence index

* [Public Preview 25](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-25), [public catalogue](https://raw.githubusercontent.com/DA-AshleyJ/groundwork-mod-launcher/main/downloads/mod-catalogue.json), [GitHub source](https://github.com/DA-AshleyJ/groundwork-mod-launcher), [mod guides index](https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/mods/README.md).
* Maintained source: `/srv/groundwork/source/groundwork-mod-launcher`; public-facing authoring guide: `MOD-AUTHORING.md`; install guide: `docs/INSTALLING-MODS.md`; package and dealer contracts: `tools/modkit.py` and `runtime/vehicle_dealer_ids.py`.
* Current work ledger: `/srv/groundwork/work/release-process/CURRENT.md`. Read a single relevant row and its linked receipt before investigating; it contains both successes and rejected candidates. See the accompanying [post-Preview-25 integration audit](PREVIEW26-FIX-AUDIT.md) for the exact candidate matrix.
* Private Codex skills: `groundwork-development` with workflow, vehicle-type and GitHub-repository references; vehicle ports also use `groundwork-vehicle-porting`. Ask the project owner for the skill source when joining the internal workspace.
* Volvo donor/port history: `/srv/groundwork/work/volvo-ec530el-ec950el/README.md` and its per-model folders. Treat its early “next vehicle pack” and private runtime statements as historical.
* EC950 cut proof: private Windows QA receipt from the project owner and `/srv/groundwork/work/qa/ec950-p3-endpoint-probe-20261210`. EC950 linkage GPU captures: `/srv/groundwork/work/qa/ec950-full-linkage-20261209/private-gpu-capture`.
* Volvo audio/integration: private Windows QA receipt from the project owner and `/srv/groundwork/work/qa/volvo-integration-preview26`.
* New Windows UI candidate: `/srv/groundwork/work/windows-launcher-ui-20261211`. Crane private QA: `/srv/groundwork/work/liebherr-ltm1050-20261210`.

## 12. Next steps recorded in the snapshot

The latest owner request is to put the **verified** new fixes into the newly designed launcher and upload the resulting release to GitHub. Start by freezing an integration manifest from the separate UI, Volvo, MAN, Scania/tipper and crane candidates. Each entry needs a source commit, package/runtime hashes and a pass/fail live gate. Do not turn “all new fixes” into an untested merge of every private artifact.

The most immediate gameplay defect is EC950EL premature digging: get a simultaneous second native query/rendered-tooth pose and a recorded slow approach that shows zero edit/credit until tooth contact. Then finish the p3 linkage through its active per-frame writer. The new Volvo audio needs a live listening/mute/switch check; the full-scene mirrors/reverse camera still lack a proved second render target. The Scania/trailer loaded lift and MAN complete body cycle are separate blockers. Once the chosen release scope passes, build the designed launcher with all ten current package IDs, run the release checker, upload the exact verified assets and catalogue, and test the published updater on a clean profile.

This handover is deliberately more conservative than the marketing wording in older README sections. Preserve the user's save, the known-good Preview 25 release and the evidence chain while closing each issue.
