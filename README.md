# Groundwork Mod Launcher

[Published release notes](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) list the current downloads, known issues and verification coverage.

A Windows x64 launcher for Groundwork Simulator mods. The current fleet targets the Windows Steam 0.1.4.10 build. It prepares separate game sessions from your own Steam installation; no Python installation is needed to run the launcher.

[Download the latest release](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) · [Installation and controls](docs/INSTALLING-MODS.md) · [Mod authoring](MOD-AUTHORING.md) · [Credits](CREDITS.md)

## Launcher language

Choose a language below the settings button in the left sidebar. The launcher switches immediately and remembers the choice on this PC. You can change it before choosing a game folder. The launcher, Mod Studio and map editor share the selection. This setting does not change Groundwork’s language, save files, mod names or text supplied by mod authors.

## Install and play

Run [Groundwork-Mod-Launcher-Fleet-Setup.exe](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe). It installs the launcher as a Windows app, creates a Start menu entry and registers an uninstaller under **Settings → Apps → Installed apps**. The uninstaller leaves Groundwork, saves, backups and launcher settings in place; deleting installed and cached mod packages is a separate option.

If you already have the launcher, run the new fleet setup to install changed package revisions. It keeps each mod's enabled state and retains earlier archive files for rollback. In **Launcher settings**, select the Steam folder containing game.exe if automatic detection misses it.

In **Play**, use **Change map** to choose MAIN MAP v2 or an installed map, select the session mods and an empty save slot, then choose **Play solo**. Buy enabled vehicles from **Field Journal → Machine Dealer**. For an existing save, use **Your saves → Use existing save…**; the launcher backs up the source before making a copy. Resume with the same map and mod selection.

[Groundwork-Mod-Launcher-GitHub-Windows-x64.exe](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe) is the standalone launcher without the bundled fleet. **GitHub mods** installs published packages and required dependencies. **Install from file** and drag and drop accept Groundwork packages or a ZIP containing package files. The launcher checks archives before importing them.

For a fault report, use **Launcher settings → Open logs**. Logs are stored under %LOCALAPPDATA%\GroundworkLauncher\Logs and include launcher and runtime-builder errors. The launcher keeps one current and one previous bounded log file.

## Fleet packages

The fleet setup includes twelve packages.

- **Vehicles:** [John Deere 50G](docs/mods/johndeere50g.md), Volvo L120H, Volvo EC530EL, Volvo EC950EL, Scania G500 XT 6x4 and Liebherr LTM 1050.
- **Equipment and tools:** MAN TGS Hooklift, UK Aggregate Tipper, Groundwork PTO and Groundwork Control Dial.
- **Maps:** Blackridge Quarry and High Fell Quarries v7.

The MAN package includes its tipper body, flatbed body and drawbar. Groundwork PTO is required for the UK Aggregate Tipper; Control Dial is optional. [Per-mod controls and dependencies](docs/mods/README.md) cover the packages individually.

## Co-op and current limits

**Play → Online co-op** guides Host and Join. The launcher compares setup codes for the prepared files; Groundwork supplies a separate lobby code to connect players. Packages are not sent between players. A two-player live session with this combined release is still unverified.

Archive checks, native fixtures and launcher UI checks do not establish every live game behaviour. The exact combined release still needs gameplay checks for purchase, controls, work interaction, sale and save/reopen across the fleet. Known open items include EC950EL dig and dump behaviour on slopes, loaded Scania and tipper dynamics, the MAN's full hooklift cycle, excavator audio under game volume controls and the Liebherr's rated-load and physical controller behaviour. See each [mod guide](docs/mods/README.md) for its controls; do not use an earlier preview's result as proof of this build.

## Build a vehicle mod

**Build mod…** accepts a GLB, map export or placement manifest. For a vehicle, choose a stock vehicle type to use its mesh names, rig and controls. **Match nodes → Explore 3D** shows a selectable point-cloud view of the GLB. Review or change the proposed node assignments; the builder renames nodes in the package copy and leaves the source file alone. The 0.1.4.10 stock Motor Grader is available as a vehicle type. Stock-rig GLBs may be up to 160 MiB; the WL-19 limit remains 128 MiB.

A grader GLB with generic node names is not one of the eleven release packages. Its parts still need manual assignment, followed by a live rig and control check. [Authoring reference](MOD-AUTHORING.md) and [modding internals](MODDING_INTERNALS.md) describe the package and runtime contracts.

## Download starter packages

The [starter examples](examples/starters/) include a loader, a map, three placements and a Windows script. Read the [authoring guide](MOD-AUTHORING.md) before using the examples. The Starter Loader is a Steam 0.1.4.8 rig example. Preview 27's current Steam 0.1.4.10 fleet uses the supported vehicle types and adapters.

## Source build

Use 64-bit Python 3.14, .NET Framework 4.x and Visual Studio C++ x64 build tools with [pinned requirements](requirements-build.txt). The [build script](build.ps1) creates a standalone launcher. Its FleetPackagesDirectory option validates and embeds the selected package archives and builds the uninstaller. The optional ReleaseKeyFile bundles a release key into the runtime builder; anyone with that build can retrieve the key. Source modules are in [Vehicle Mod Loader](Vehicle%20Mod%20Loader/), [runtime](runtime/) and [tools](tools/).

The [VirusTotal report](docs/VIRUSTOTAL-RESULTS.md) describes earlier files by exact hash; it is not a scan claim for this release.
