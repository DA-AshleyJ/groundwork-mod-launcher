# Loading launcher mods in the untouched Steam game

Status: **blocked on a game-side mod interface** for Groundwork Simulator 0.1.4.10, Steam build 27121279. This note defines the smallest interface that would let the current launcher install packages and then start the unmodified Steam `game.exe`. It does not claim that the interface exists today.

## Verified boundary

The installed Steam `game.exe` has SHA-256 `42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f`. In the isolated launcher branch, `Store.Import` validates and copies `.gwsvehicle`, `.gwsmod` and map packages into the configured game's `Mods` folder. `Launcher.PackageDragDrop` also accepts an outer ZIP containing those package files. Installation does not register a vehicle in the stock game.

For selected vehicle sessions, `Store.PrepareVehicles` calls `runtime_entry.py` and `vehicle_runtime.prepare_shared`. On build 27121279, `Steam01410/fleet_runtime_01410.prepare` passes selected model and rig data into `build_playthrough_models.build` and selected native adapter flags into `assemble_qa.assemble`. The resulting executable and sidecars are specific to that selection and save profile. `Store.PrepareCurrentMap` and `Store.PrepareControlDial` have separate preparation routes. Clearing session mods already starts the stock executable, without those added machines.

A read-only string check on the copied stock executable found no `.gwsvehicle`, `.gwsmod` or `Mods/` registration strings. That check cannot prove that no undocumented loader exists. The developer's [public roadmap](https://groundworksimulator.com/) places modding support and Map Studio in a later full-release update; no current supported interface for our package contracts was verified.

## Minimum game-owned interface

1. **Discovery and validation.** At startup, the game accepts a versioned session manifest from the launcher or scans a documented mod directory. It reports supported schema and game build, package IDs, versions, dependency failures and user-readable errors. The launcher remains responsible for download, ZIP intake, dependency ordering and package integrity.
2. **Content registration.** Before dealer and world content load, the game registers external models, textures, audio, rigs, maps and placeables by stable IDs. A package can add a new vehicle without changing `game.exe` or `assets.pak`. The game documents size, path and format limits.
3. **Machine behaviour.** The game exposes supported hooks or declarative components for machine type, wheels/tracks, joints, hydraulics, PTO, hooklift, trailers, attachments, cab cameras, lights and input actions. The game owns simulation and validates adapter compatibility. Arbitrary native code is not loaded merely because a ZIP was dropped onto the launcher.
4. **Dealer and save identity.** The game accepts stable dealer IDs and package IDs, persists those identities in purchased and spawned machines, and reports missing or changed packages before a slot loads. It preserves trailer links and map placement IDs across reloads. Existing published IDs must remain reserved.
5. **Co-op boundary.** If modded multiplayer is supported, host and client compare game build, package IDs, content hashes and adapter versions before joining. Otherwise the game rejects a modded online session clearly.
6. **Package protection.** The game and launcher agree on a safe way to hand over validated content from sealed packages. Package protection is distinct from the game's stock `assets.pak`; keys and executable payloads must not be accepted from arbitrary ZIP entries.

A possible launch contract is `game.exe --mod-session <validated-session.json>`, where the path and JSON schema are supplied by the game developer. This is a **proposal**, not a working command.

## Launcher migration when that interface exists

Keep the current softened Play and Mods UI and its drag-and-drop installer. At Play, validate the selected package set and dependencies, write the game-defined session manifest atomically, then start the verified stock `game.exe` with the documented launch option. Use the game's responses to show registration and save errors. Keep current version-specific private runtimes available only as an explicit compatibility route for game builds without the new interface; do not present stock launch as modded until a stock-game acceptance test passes.

Acceptance requires the unchanged Steam executable hash and a fresh disposable profile: install by drag-and-drop, see the added machine in the stock game's dealer, buy and deliver it, exercise its unique controls, save, close, reopen and retain ownership and attachments. Repeat with a map and a sealed package. Test keyboard, controller and multiplayer separately where supported. These checks have **not** been performed through a stock mod interface.
