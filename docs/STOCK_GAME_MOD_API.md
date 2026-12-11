# Native mod support inside Groundwork

Status: **future game feature, not implemented in Steam 0.1.4.10 build 27121279**. The intended end state has **no external launcher**. A player starts the normal Steam game, manages mods in Groundwork's own UI, selects them for a save, and plays through the unchanged `game.exe`.

## Current boundary

The installed Steam `game.exe` has SHA-256 `42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f`. Our transitional launcher validates `.gwsvehicle`, `.gwsmod` and map packages and copies them into a `Mods` folder. Its drag-and-drop route also accepts an outer ZIP containing these package files. Installing a package there does not register a vehicle in the stock game.

Today `Store.PrepareVehicles` calls `runtime_entry.py` and `vehicle_runtime.prepare_shared`. `Steam01410/fleet_runtime_01410.prepare` passes selected model and rig data to `build_playthrough_models.build` and selected native adapter flags to `assemble_qa.assemble`. The resulting executable and sidecars are selection-specific. `Store.PrepareCurrentMap` and `Store.PrepareControlDial` have separate routes. These are temporary compatibility methods, not part of the intended final player experience.

A read-only string check of the copied stock executable found no `.gwsvehicle`, `.gwsmod` or `Mods/` registration strings. This cannot prove that no undocumented loader exists. The developer's [public roadmap](https://groundworksimulator.com/) places modding support and Map Studio in a later full-release update. No supported stock-game interface for our package contracts was verified.

## Game-owned workflow and interface

1. **In-game Mods screen.** Groundwork presents an accessible Mods screen from its own main menu. Players drag package files or an outer ZIP into the game, or choose a file. The screen shows name, source, version, required dependencies, enabled state, updates, errors and removal. It warns before disabling a package required by a save. Groundwork owns the mod library and selection; Steam remains the way to start the game.
2. **Package contract and safe import.** Groundwork publishes a versioned package schema and can either accept our existing package formats or provide a documented converter. It validates archive paths, member sizes, content hashes, IDs, dependencies and game/API compatibility before atomically installing anything. An outer ZIP contains packages only. Sealed package handling is defined separately from Groundwork's stock `assets.pak`. A ZIP never grants permission to execute an arbitrary DLL.
3. **Registration before world load.** The game's asset and content registries load external models, materials, textures, audio, rigs, maps and placeables by stable IDs. The machine and dealer registries accept new vehicle types and offers before a save spawns them. Adding another `.pak` search path by itself does not provide these registrations.
4. **Supported machine behaviour.** The game exposes declarative components or a documented, versioned extension API for wheels/tracks, joints, hydraulics, PTO, hooklift, trailers, attachments, cab cameras, lights and input actions. Groundwork remains responsible for simulation and compatibility checks. Any code extension needs an explicit trust policy and safe capability boundary.
5. **Save and co-op contracts.** Saves persist stable package, machine, dealer and map-object identities. Before loading, the game reports missing or changed packages and preserves published IDs, trailer links and attachments. If modded co-op is supported, host and clients compare game build, package IDs, hashes and API versions before joining; otherwise the game gives a clear unsupported-session error.
6. **Authoring and update boundary.** The developer documents sample packages, schema migrations, game build/API compatibility and a way for creators to test registration failures. Groundwork updates must identify which mod API versions remain supported.

## Retirement of the transitional launcher

Our existing packages are inputs for compatibility testing, not a demand that the game adopt their files unchanged. Once the game's own format and in-game Mods screen are ready, convert or import the packages, migrate saved identities deliberately, and test each machine and map through the stock game. The external launcher and private executable builds can then be retired for supported game versions. Keep the prior launcher and matching runtime only as a rollback path for existing modded saves until migration has passed.

Acceptance uses the unchanged Steam executable and a disposable save: install from the in-game Mods screen, see a new dealer offer, buy and deliver the machine, use its unique controls, save, close and reopen with ownership and attachments intact. Repeat for a map and a sealed package. Check keyboard, controller and multiplayer separately where supported. **None of these checks has yet passed through a stock-game mod interface.**
