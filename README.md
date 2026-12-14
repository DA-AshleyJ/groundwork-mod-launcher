# Groundwork Mod Launcher

Run vehicle, equipment, scenery and map mods in Groundwork Simulator on Windows x64. The launcher builds a separate session from your Steam 0.1.4.10 installation. No Python setup is needed to play.

Preview 50 adds optional stone, flat and standard buckets for the [Dunfell W14](docs/mods/volvo-ewr130e.md). Select **Include** under **Tiltrotator** before buying or hiring a new W14. Existing machines keep their current equipment.

Preview 49 lets you hire, buy and operate the [Fellward FW30X](docs/mods/fellward-f30x.md) and [FW46X](docs/mods/fellward-f46x.md) alongside the Dunfell X54, X96 and the rest of your fleet. The two crawlers and the [Dunfell Q52](docs/mods/dunfell-q52.md) feature models by **United Ore (Max)**.

Use **Play normal save…** to continue a MAIN MAP v2 slot with mods and reopen it in Steam. See [save protection and recovery](docs/INSTALLING-MODS.md#continue-the-same-slot-in-steam). Machine Transport now uses dealer names. The X54, X96, W14 and Q19 have individual bucket capacities.

Preview 47 makes Beckdale Rail an optional download in GitHub Mods. Preview 46 added the Dunfell Q52 quarry loader, [nine revised vehicle packages](downloads/fictional-fleet/README.md) and a new Beckdale Rail livery.


[Download fleet setup](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe) · [Release notes](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) · [Installation](docs/INSTALLING-MODS.md) · [Mod gallery and guides](docs/mods/README.md) · [Credits](CREDITS.md)

[![The nine revised fleet models and Beckdale Rail 64018](docs/mod-screenshots/fictional-fleet.jpg)](docs/mods/README.md)

## Hand rake

Tick **Rake** on Play, then choose **Play solo** or **Online co-op**. Equip the rake and press **Home**. Use up and down to select speed or size, left and right to adjust it, and Home to close. The square ranges from 0.75 m to 6 m. Reset to stock restores the standard width and speed. Settings are kept in `%LOCALAPPDATA%\GroundworkLauncher\rake_mod.ini`.

For co-op, both players need the same launcher build, map, packages and Rake selection. Compare the setup codes and agree the speed and size separately. Live two-player terrain changes remain unverified. The launcher prepares a separate game executable and leaves Steam files alone. Allow enough free space for one more copy of your session executable.

## Find your mod

The [latest Windows release](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) includes Fleet Setup with 21 packages. Beckdale Rail is the 22nd mod and downloads separately through GitHub Mods. The smaller GitHub edition lets you choose individual downloads.

### Scenery

[Fell Grass](docs/mods/fell-grass.md) · [Fell Stone 4K](docs/mods/fell-stone.md) · [Fell Woodland](docs/mods/fell-woodland.md)

Enable any combination under **Prefabs**. The 4K boulder pack is the largest download.

### Excavators and loaders

- [Fellward F06](docs/mods/johndeere50g.md) — Dig beside a wall or cut a narrow trench.
- [Fellward FW30X](docs/mods/fellward-f30x.md) — Use the articulated bucket and cab display.
- [Fellward FW46X](docs/mods/fellward-f46x.md) — Load trucks alongside the FW30X and Dunfell excavators.
- [Dunfell X54](docs/mods/volvo-ec530el.md) — Set a target grade and recall a bucket angle.
- [Dunfell X96](docs/mods/volvo-ec950el.md) — Cut a wide face and watch the bucket load from the cab.
- [Dunfell W14](docs/mods/volvo-ewr130e.md) — Steer on tyres and grade with the tiltrotator. Buy it separately from the EX-25.
- [Dunfell Q52](docs/mods/dunfell-q52.md) — Check the load and rear camera from the cab.
- [Dunfell Q19](docs/mods/volvo-l120h.md) — Fill a tipper from a stockpile.

### Haulage and lifting

- [Rookden R48 6x4](docs/mods/scania-xt-6x4.md) — Line up the fifth wheel and couple a semi-trailer.
- [UK Aggregate Tipper](docs/mods/uk-aggregate-tipper.md) — Collect loose soil and discharge it using Groundwork PTO.
- [Redmere Low Loader](docs/mods/dada-low-loader.md) — Extend the deck, set its width and lock the trailer steering.
- [Tarwick Hooklift](docs/mods/man-hooklift.md) — Swap bodies, tip material and operate the drawbar.
- [Cragmere C54](docs/mods/liebherr-ltm1050.md) — Move a load using the telescopic boom and winch.

### Controls and hydraulics

- [Cab Camera](docs/CAB-CAMERA.md) — Press **Shift+C** in cab view to adjust your seat position and field of view. Press **Enter** to save a profile for that model.
- [Groundwork PTO](docs/mods/groundwork-pto.md) — Raise and lower the UK tipper. The Tarwick includes its own controls.
- [Groundwork Control Dial](docs/mods/groundwork-control-dial.md) — Change the icons and highlight the selected action.

### Worksites

- [Beckdale Rail](docs/mods/beckdale-stations.md) — Drive BDR 64018 and move 280 tonnes of stone between four stations. Optional download for Preview 47 and later.
- [Beckdale](docs/mods/beckdale.md) — Haul paydirt to a lakeside wash plant and work the valley’s quarry, clay pit and sand bank.
- [Blackridge Quarry](docs/mods/blackridge-quarry.md) — Run short hauls between stepped quarry benches.
- [High Fell Quarries v7](docs/mods/high-fell-quarries-v7.md) — Follow the reservoir roads between four quarries.

## What changed in Preview 40

Fleet Setup now includes [Beckdale](docs/mods/beckdale.md). Choose **Play → Change map → Beckdale** and start in an empty slot. The first job takes you from the garage to the lakeside wash yard. The [field map](docs/mod-screenshots/beckdale.png) shows the three filling stations and the routes to the other workings.

If you already installed Beckdale from **GitHub mods**, the same map and saves carry over.

## What changed in Preview 39

- **Redmere Low Loader** wheel contact now follows the ramps and sliding deck. Park the Cragmere with all six tyres on the flat section, apply its parking brake, then select **Secure · release cargo** from the tractor. The deck stays locked while cargo is secured.
- **Manage space** in the launcher shows storage use and lets you review old builds and backups before removing them.

[Preview 39 testing and known limitations](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-39)

## What changed in Preview 38

- **Dunfell excavators** use recorded idle and working sounds. Both cabs show nearby vehicles in the mirrors and rear camera. The X96 also has a full Grade control monitor, revised lift rams, bucket contact and soil placement. The W14 gets its own **Wheeled Excavator** entry alongside the original EX-25.
- **Loading and haulage** updates cover the Q19 engine, Rookden 6×4 steering and V8 sound, UK tipper bed, Tarwick bodies and extendable Redmere trailer.
- **Launcher** changes include Steam build diagnostics. This build also includes the two-setup runtime cache, Mod Studio, language selection, Fellward sound and earlier crane and Tarwick fixes.

[See the live checks still outstanding and known save issues](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-38).

## Launcher language

Choose a language below the settings button in the left sidebar. The launcher switches immediately and remembers the choice on this PC. You can change it before choosing a game folder. The launcher, Mod Studio and map editor share the selection. This setting does not change Groundwork’s language, save files, mod names or text supplied by mod authors.

## Install and play

Run [Groundwork-Mod-Launcher-Fleet-Setup.exe](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe). It installs the launcher as a Windows app, creates a Start menu entry and registers an uninstaller under **Settings → Apps → Installed apps**. The uninstaller leaves Groundwork, saves, backups and launcher settings in place. Deleting installed and cached mod packages is a separate option.

If you already have the launcher, run the new fleet setup to install changed package revisions. It keeps each mod's enabled state and saves. In **Launcher settings**, select the Steam folder containing game.exe if automatic detection misses it.

In **Play**, use **Change map** to choose MAIN MAP v2 or an installed map, select the session mods and an empty save slot, then choose **Play solo**. Buy enabled vehicles from **Field Journal → Machine Dealer**. To continue a normal game with mods, choose **Play normal save…** and check the slot number before starting.

[Groundwork-Mod-Launcher-GitHub-Windows-x64.exe](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe) is the standalone launcher without the bundled fleet. **GitHub mods** installs published packages and required dependencies. **Install from file** and drag and drop accept Groundwork packages or a ZIP containing package files. The launcher checks archives before importing them.

For a fault report, use **Launcher settings → Open logs**. Logs are stored under %LOCALAPPDATA%\GroundworkLauncher\Logs and include launcher and runtime-builder errors. The launcher keeps one current and one previous bounded log file.

## Saves and co-op

On Steam 0.1.4.10, choose **MAIN MAP v2** and select your vehicle or scenery mods without any map changes. Choose **Play normal save…** in Play or Your saves. Pick an existing save and select **Play and update slot**. Keep the launcher open, save in that slot and quit Groundwork. Wait for **Normal game updated** before starting Groundwork through Steam. Load the same slot there. Vehicles use their standard models without the mods.

The launcher backs up the selected slot under `%LOCALAPPDATA%\GroundworkLauncher\Save Backups` and runs a private session with Cloud off. It checks the new checkpoint before updating the original. If the game crashes, the original changes during play or the checkpoint needs separate cargo data, the launcher keeps the session for recovery. Empty the mod tipper before saving.

For a separate playthrough, use **Your saves → Copy a save…**. Custom maps, map placements and co-op stay separate from this solo workflow.

**Play → Online co-op** guides the host and joining players through setup. Compare the launcher setup codes, then use Groundwork’s separate lobby code to connect. Install matching packages on each PC. The launcher does not send mods between players.

Empty the UK tipper before saving. A loaded trailer can reopen without its soil. Keep a separate save for a new combination of vehicles. See the [release notes](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) for live checks and known issues on the published build.

## Build a vehicle mod

Start with the [Groundwork Mod Standard v1](docs/MOD-STANDARD.md) for shared controls, naming, save compatibility and the first job to test for each class.

**Build mod…** accepts a GLB, map export or placement manifest. For a vehicle, choose a stock vehicle type to use its mesh names, rig and controls. **Match nodes → Explore 3D** shows a selectable point-cloud view of the GLB. Review or change the proposed node assignments; the builder renames nodes in the package copy and leaves the source file alone. The 0.1.4.10 stock Motor Grader is available as a vehicle type. Stock-rig GLBs may be up to 160 MiB; the WL-19 limit remains 128 MiB.

A grader GLB with generic node names is not part of the fleet. Its parts still need manual assignment, followed by a live rig and control check. [Authoring reference](MOD-AUTHORING.md) and [modding internals](MODDING_INTERNALS.md) describe the package and runtime contracts.

## Download starter packages

The [starter examples](examples/starters/) include a loader, a map, three placements and a Windows script. Read the [authoring guide](MOD-AUTHORING.md) before using the examples. The Starter Loader is a Steam 0.1.4.8 rig example. Use the current Steam 0.1.4.10 vehicle types when building a new mod.

## Source build

Use 64-bit Python 3.14, .NET Framework 4.x and Visual Studio C++ x64 build tools with [pinned requirements](requirements-build.txt). The [build script](build.ps1) creates a standalone launcher. Its FleetPackagesDirectory option validates and embeds the selected package archives and builds the uninstaller. The optional ReleaseKeyFile bundles a release key into the runtime builder. Anyone with that build can retrieve the key. Source modules are in [Vehicle Mod Loader](Vehicle%20Mod%20Loader/), [runtime](runtime/) and [tools](tools/).

The [VirusTotal report](docs/VIRUSTOTAL-RESULTS.md) describes earlier files by exact hash. It is not a scan claim for this release.

[Trailer and body adapters](docs/TRAILERS.md)

## Beckdale Rail

Install **Beckdale Rail** in **GitHub Mods**, enable it in **Mod Library** and select it under **Play** with Steam running and Groundwork Simulator 0.1.4.10 selected. The launcher builds a local copy using your installed game. The locomotive, four hoppers, track and stations come in one map download. Choose Easy slot 3 to continue your existing journey. Disabling the map hides it from Play and keeps your saves. The route is solo only. The native driver stays in the launcher. See the [driving guide](Vehicle%20Mod%20Loader/BeckdaleRail/assets/README.txt) and [route diagram](Vehicle%20Mod%20Loader/BeckdaleRail/assets/Line%20guide.svg).
