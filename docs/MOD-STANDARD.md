# Groundwork Mod Standard v1

Use this checklist for a new catalogue mod or an update. Use matching launcher and package versions. The examples use Launcher Preview 48 and Steam 0.1.4.10. A published guide describes what players can do. It does not certify that every check below has passed.

[Build a package](../MOD-AUTHORING.md) · [Trailer rigs and IDs](TRAILERS.md) · [Player guides](mods/README.md) · [Catalogue](../downloads/mod-catalogue.json)

## Keep the same mod recognisable

- Use a fictional make and model for fleet vehicles. Match the model badge, library title, thumbnail, dealer listing, delivery and Owned Fleet entry. Frame the complete machine in its working colours. Describe its job, compatible equipment and any limitations in plain UK English.
- Keep the published ID, category, filename, guide URL and map slug across updates. For example, **Dunfell Q19** still ships as `volvo-l120h.gwsvehicle`. Keep original authors, licences and asset sources in [Credits](../CREDITS.md). Retain the original files, hashes and redistribution evidence.
- Give each new mod its own ID. Record package versions independently of launcher previews. Update catalogue dependencies, release notes and SHA-256 for the exact distributed file. Preserve the archive format version unless the format changes.
- For a dealer vehicle, check the [ID registry](../runtime/vehicle_dealer_ids.py) before assigning an offer. Record the package ID, dealer category and offer ID, native kind and spawned instance separately. Two purchases must resolve to the right instances wherever multiple purchases are supported.

## Make controls predictable

Reuse the game action and the player's binding for the same job in the same mode. Show the action name beside the default key. Check remapped keys and each supported input device. When changing mode, release the previous action and check that returning to drive restores steering.

- **Excavators** use **V** for travel or digging. In digging mode, **W/S** move the stick out or in, **A/D** slew, **I/K** lower or raise the boom and **J/L** curl or empty.
- **Loaders** use **I/K** to lower or raise the arms and **J/L** to curl or empty. Test the level command against the cutting edge.
- **PTO equipment** uses the Equipment dial and the active panel. **I/K** raise or lower the UK tipper. Its controller uses the right stick up or down. The Tarwick uses the left stick right or left. Keep those profiles distinct and show which body is selected.
- **Special functions** belong in the individual guide. State the mode, binding, visible feedback and how to cancel. Check for conflicts with travel, cab controls and attached equipment.

## Check every machine

1. Measure wheelbase or track footprint, ground contact, mass and capacity against the intended machine. Use metres, tonnes and m³. State any inherited handling or estimated payload.
2. Exercise the full steering and working range under load. Watch pivots, pins, ram ends, hoses, wheels, tracks and collision surfaces from the cab and outside. Check compound movements at both limits.
3. Test fitted equipment during a job. Compare instruments with actual motion and load. Move another vehicle through the mirrors and camera view. Check lights, wipers and animations. Listen for idle, travel, hydraulic work and a clean return to idle in both views.
4. Confirm that the tool changes the game world. Compare what leaves the source, what the machine carries and what arrives at the destination. Record any loss, spill or reset separately.

## Run the class test

Use a disposable numbered save. Repeat the relevant job after closing and reopening the game with the same selection.

- **Tracked and wheeled excavators** — cut, collect, slew and empty into a tipper. Check track direction or front steering after slewing. Where fitted, change the bucket, centre the tiltrotator and recall grade and angle. [W14 example](mods/volvo-ewr130e.md)
- **Wheel loaders** — enter a pile with a level edge, curl, reverse, articulate under load and empty over a sidewall. Compare bucket volume with any cab estimate. [Q52 example](mods/dunfell-q52.md)
- **Tractors and low loaders** — hitch, turn under load, reverse, release and recouple. Check steering lock, ramps, extensions and restraints. Record what resets on restart. [Redmere example](mods/dada-low-loader.md)
- **Tippers and hooklifts** — load, drive, raise, hold, discharge and lower. Set down and recover each detachable body. Switch between truck and drawbar and check that only the selected arm moves. [Tarwick example](mods/man-hooklift.md)
- **Mobile cranes** — change cab, extend, pay out, attach a supported object, hoist, slew, place and release. Return to drive. Verify instrument readings separately before claiming a rated load. [C54 example](mods/liebherr-ltm1050.md)
- **Maps** — check a fresh spawn, route to work, refuelling, delivery space, a complete job and the map name on reopening. Test an older save copy on an update. [Beckdale example](mods/beckdale.md)
- **Scenery and placements** — compare the same location enabled and disabled. Check scale, terrain contact, collision and any existing interaction such as collecting stone. Check combinations and memory use. [Fell Stone example](mods/fell-stone.md)
- **Tools and controls** — test with and without the intended equipment, switch targets, disengage and disable. Check that normal controls return. [PTO example](mods/groundwork-pto.md)

For a new class, define a complete first job and a visible success condition before listing it.

## Record the result

1. **Package** — follow the [release checks](../MOD-AUTHORING.md#author-and-validate-a-release). Run `tools/modkit.py check` on each archive and [check vehicle IDs](../MOD-AUTHORING.md#reserve-and-check-shop-ids) on the vehicle set with its dependencies. Compare the files to the catalogue. Keep unsupported Studio projects as drafts.
2. **Launcher** — import the actual distribution file, check its name, image and dependencies, toggle it and restart. Test the intended combination in the packaged launcher. Record any incompatible selection.
3. **Gameplay** — use a private runtime with Cloud off. For dealer items, buy, inspect delivery, operate, save and reopen. Check Owned Fleet. Where supported, sell one empty item, check the balance and reopen to confirm only that item was removed. Keep the original playthrough untouched.
4. **Evidence** — record the game build, launcher and package versions, file hashes, selection, input device, steps, expected and observed results and evidence location. Mark each check **passed**, **failed**, **pending** or **not applicable** with a reason. Keep automated results separate from play tests. Recheck affected results when the files change. Any release exception belongs to that candidate alone.

## Write the player guide

Use `docs/mods/<catalogue-id>.md` and link it from the [index](mods/README.md). Keep the display name in the heading and the exact package filename in the setup line. Include a screenshot, required packages or equipment, one short job with a visible result, and a save or restart note. Put known losses and workarounds before the player risks progress. Link back to setup and the index. Keep test evidence in the release record.
