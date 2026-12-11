# Groundwork Mod Launcher

An agent-orchestrated community project for Groundwork Simulator mods. The standalone launcher runs on Windows x64. It manages map sessions, shared vehicle sessions and on-demand tools.

[One-click fleet setup](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe) · [Individual mod downloads](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) · [Install and play guide](docs/INSTALLING-MODS.md) · [Controls for each mod](docs/mods/README.md)

## Play your first mod

Use the Windows Steam edition of Groundwork Simulator 0.1.4.10 for the current fleet packages.

1. Run **[one-click fleet setup](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe)**. It adds a Start menu shortcut, opens the launcher and imports the eleven bundled packages. If Steam is in a folder setup cannot find, select the folder containing `game.exe` once in **Launcher settings**. No Python installation is required.
2. Open **Play**. Choose **MAIN MAP v2** or a bundled quarry, tick your **Session mods**, select an empty slot and click **Play solo**.
3. In Groundwork, open **Field Journal → Machine Dealer → Machines & Equipment** and order the vehicle you want. The MAN tipper body, flatbed body and drawbar have their own listings.

For individual mods, open **Mods → GitHub mods** in the [standalone launcher](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe). Choose a mod and click **Install**. The GitHub catalogue also installs Groundwork PTO when you select the MAN TGS Hooklift or UK Aggregate Tipper. You can also drop individual Groundwork packages or a ZIP bundle of packages onto the launcher.

Use **Update launcher** as well as **Update installed mods** before starting a session. Vehicle physics, controls and model integration fixes can arrive in the launcher while the source package stays current.

To add mods to an existing **MAIN MAP v2** save, select your mods and open **Your saves → Use existing save…**. Choose the source save and confirm the slot shown for the copy. The launcher backs up the original first. To resume a modded world, select its map and the same session mods. With MAN TGS Hooklift enabled, the launcher opens the Groundwork menu. Choose **New Game** for a new world, or **Load Existing Game** and the slot shown in the launcher to resume.

**Your saves → Copy without mod…** makes a new slot without a supported vehicle mod. See the [save-copy requirements](docs/INSTALLING-MODS.md#copy-a-save-without-a-vehicle-mod).

[Make a mod with the illustrated developer guide](MOD-AUTHORING.md) · [Download working examples](#download-starter-packages)

Developers taking over the project can start with the [developer handover](docs/DEVELOPER-HANDOVER.md) and its [post-Preview-25 fix audit](docs/PREVIEW26-FIX-AUDIT.md). They distinguish released packages from private candidates and list the live checks still required.

## Build locally

1. On Windows, use 64-bit Python 3.14, the .NET Framework 4.x compiler and Visual Studio C++ x64 build tools. Install [the pinned build requirements](requirements-build.txt), or use [the developer requirements](tools/requirements-dev.txt) for the asset converters and dealer tests as well.
2. Run `build.ps1`. The standalone executable is written to `Vehicle Mod Loader/Groundwork Mod Launcher.exe`.
3. Point **Launcher settings** at your own Steam game folder. The launcher builds sessions from that installation.

To build the fleet installer, pass `-FleetPackagesDirectory` to `build.ps1` with release packages named by their mod IDs. The build validates and embeds those files and produces the Windows uninstaller. Use `package-windows.ps1` to create an optional ZIP with the standalone launcher. `package-combined.ps1` builds the legacy Steam 0.1.4.8 combined preview.

To bundle a key for your own public release, pass its absolute path to the build with `-ReleaseKeyFile`. Use the 32-byte, SHA-256-named file emitted by `--generate-package-key`. Anyone with the resulting build can retrieve the bundled key.

Shared runtime builders and adapters live in [`runtime/`](runtime/). The [launcher and native integrations](Vehicle%20Mod%20Loader/) live under `Vehicle Mod Loader/`. Developer utilities and sample packages are in [`tools/`](tools/) and [`examples/`](examples/).

## Install and manage mods

See the [installation and troubleshooting guide](docs/INSTALLING-MODS.md) or [uninstall the Windows launcher](docs/INSTALLING-MODS.md#uninstall-the-windows-launcher).

Set **Steam game folder** in **Launcher settings** to the folder containing Groundwork's `game.exe`. The launcher uses its `Mods` subfolder for all six categories. **Open folder** on the **Mods** tab opens that shared folder.

Use **GitHub mods** to install or update a published package, or **Install from file** to import a file you already have. To remove one, select it and click **Uninstall**. The launcher archives the files and keeps the saves. Reinstall a required mod before reopening a save that uses it. You can also drop packages directly into Mods and press **Refresh**. New game packages found this way start disabled. Imported game packages start enabled unless the mod already has a saved state. Scripts and tools are opened on demand.

The library shows installed, enabled, disabled and on-demand or stored counts. **Folder issues** lists packages that failed validation and files with duplicate mod IDs. If two files have the same ID, the current selection stays active until you import the preferred file. Refresh after removing files from Mods. On the first run after upgrading, the launcher copies registered packages into the new folder and preserves their enabled state and original files.

The bundled Vehicle Runtime Builder can protect a vehicle or runtime add-on. Run it with `--project <project-folder> --generate-package-key`, then with `--project <project-folder> --seal-package <original> <encrypted-copy> --key-file <key-file>`. Keep the original extension on the encrypted copy. Import it normally after installing the matching key in `%LOCALAPPDATA%\GroundworkLauncher\Package Keys`. Distribute keys separately from packages. Plain and encrypted copies of the same content use the same mod and save identity. The running game still needs access to its assets and runtime code.

## Runtime support

- The Steam 0.1.4.10 runtime supports the MAN TGS Hooklift, Volvo L120H, Volvo EC530EL, Volvo EC950EL, Scania G500 XT 6x4 and UK Aggregate Tipper. The launcher stages the dealer entries and runtime files for the selected packages. The UK Aggregate Tipper requires Groundwork PTO. The MAN uses the launcher's shared PTO runtime for hooklift hydraulics. Groundwork Control Dial is optional.
- Steam 0.1.4.8 supports the legacy shared vehicle packages and the optional private live-display template for `volvo-full-dash` packages.
- Maps and placements use the Steam 0.1.4.8 and 0.1.4.10 runtimes. Placement mods create a map variant with its own saves. To keep playing an existing map, use the original map and its placement selection.
- A copied stock-map save can run with stock vehicles in 0.1.4.8. The Volvo L120H falls back to the WL-19 and the UK Aggregate Tipper falls back to the Platform Trailer. [Tested vehicle save compatibility](docs/INSTALLING-MODS.md#play-a-copied-save-with-stock-vehicles)

## Author a mod

Use [**Mods → Build mod…**](MOD-AUTHORING.md#build-and-import-in-the-launcher) to build and import a vehicle GLB, extracted map export or placement manifest. The [CLI developer tools](MOD-AUTHORING.md#developer-tools) also support batch packaging, asset conversion and optional payloads. The [format reference](MOD-AUTHORING.md#file-formats-at-a-glance) lists the required files, vehicle nodes and supported asset IDs.

## Mod guides

Each guide covers installation and how to use the mod.

- **Vehicles and equipment** — [Volvo EC530EL](docs/mods/volvo-ec530el.md), [Volvo EC950EL](docs/mods/volvo-ec950el.md), [Volvo L120H](docs/mods/volvo-l120h.md), [Scania G500 XT 6x4](docs/mods/scania-xt-6x4.md), [MAN TGS Hooklift](docs/mods/man-hooklift.md), [UK Aggregate Tipper](docs/mods/uk-aggregate-tipper.md).
- **Tools and interface** — [Groundwork PTO](docs/mods/groundwork-pto.md), [Groundwork Control Dial](docs/mods/groundwork-control-dial.md).
- **Maps** — [Blackridge Quarry](docs/mods/blackridge-quarry.md), [High Fell Quarries v7](docs/mods/high-fell-quarries-v7.md).

## Download mods

The [current launcher release](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) brings the launcher, mod downloads and install steps together. The [VirusTotal report](docs/VIRUSTOTAL-RESULTS.md) records earlier scans by exact file hash.

[Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-blackridge-quarry) · [High Fell Quarries](https://github.com/DA-AshleyJ/groundwork-high-fell-quarries) · [Volvo L120H](https://github.com/DA-AshleyJ/groundwork-volvo-l120h) · [Volvo EC530EL](https://github.com/DA-AshleyJ/groundwork-volvo-ec530el) · [UK Aggregate Tipper](https://github.com/DA-AshleyJ/groundwork-uk-aggregate-tipper) · [Groundwork PTO source and scan results](https://github.com/DA-AshleyJ/groundwork-pto)

- [Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/blackridge-quarry.groundwork-simulator-map). Map for Steam 0.1.4.10 and 0.1.4.8 through the launcher.

  <img src="docs/mod-screenshots/blackridge-quarry.webp" alt="Blackridge Quarry map overview showing the benches, haul road and settling pond" width="680">

- [High Fell Quarries v7](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/high-fell-quarries-v7.groundwork-simulator-map). Map for Steam 0.1.4.10 and 0.1.4.8 through the launcher.

  <img src="docs/mod-screenshots/high-fell-quarries-v7.webp" alt="High Fell Quarries v7 map overview showing the reservoir and quarry roads" width="680">

- [Volvo L120H](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/volvo-l120h.gwsvehicle). Encrypted package for the 0.1.4.10 launcher. The Volvo has a 9 m³ bucket in the 0.1.4.8 shared runtime. [Earlier plain package](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/Volvo-L120H.gwsvehicle)

  <img src="docs/mod-screenshots/volvo-l120h.jpg" alt="Volvo L120H with its bucket raised beside the haul road in Groundwork Simulator" width="680">

- [Volvo EC530EL](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/volvo-ec530el.gwsvehicle). Ported to Groundwork Simulator from the Farming Simulator 25 mod credited to FS Miner and CYSG. Import it for Steam 0.1.4.10 and buy **Volvo EC530EL** in the Machine Dealer. [Original Farming Simulator 25 mod](https://mod-network.com/en/fs25-mods/detail/104394/volvo-ec530el-amp-ec950el-v1000)
- [Volvo EC950EL](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/volvo-ec950el.gwsvehicle). Preview 22 added Dig Assist status and a continuous engine and hydraulic sound layer. Order **Volvo EC950EL** in the Machine Dealer. The reported early terrain cut, bucket-cylinder linkage and full grade-control travel remain open; later tooth and audio candidates are private pending live checks.
- [Scania G500 XT 6x4](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/scania-xt-6x4.gwsvehicle). Import the vehicle package, select it under **Session mods** and order **Scania G500 XT 6x4** in the Machine Dealer.
- [MAN TGS Hooklift](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/man-hooklift.gwsmod). Includes the tipper body, flatbed body, drawbar and Equipment PTO controls. [MAN dealer instructions](docs/INSTALLING-MODS.md#find-the-man-bodies-and-drawbar)
- [UK Aggregate Tipper](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/uk-aggregate-tipper.gwsmod) and its required [Groundwork PTO](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/groundwork-pto.gwsmod). Encrypted 0.1.4.10 packages. The [controls guide](docs/INSTALLING-MODS.md#use-the-tipper-and-its-pto-together) also documents the 0.1.4.8 cargo preview. The [standalone ZIP](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/UK-Aggregate-Tipper-v2.zip) remains available for legacy standalone saves.
- [Groundwork Control Dial](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/groundwork-control-dial.gwsmod) changes the control dial icons and highlights. Import the encrypted release file under **Scripts / Tools**, or use the [plain package](downloads/groundwork-control-dial.gwsmod?raw=1).

Install the current packages in **Mods → GitHub mods**, or download them together from the current launcher release. The launcher accepts both protected and unencrypted packages.

  <img src="docs/mod-screenshots/uk-aggregate-tipper.jpg" alt="UK Aggregate Tipper hitched to a truck with its tipper bed raised in Groundwork Simulator" width="680">

See the [online setup and test notes](docs/INSTALLING-MODS.md#play-online) for Steam co-op. The [legacy mod release](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/mods-preview-1) includes earlier downloads and compatibility notes.

### Groundwork PTO

Hitch the UK Aggregate Tipper to a compatible tractor, park and open **Equipment** from the towing vehicle. The panel shows the active controls. [Tipper setup and controls](docs/INSTALLING-MODS.md#use-the-tipper-and-its-pto-together)

The Groundwork PTO panel offers Full and Compact layouts. You can configure its scale, position, key bindings and engine RPM targets. [Configuration guide](docs/INSTALLING-MODS.md#configure-the-pto-panel)

**Full layout**

<img src="docs/mod-screenshots/groundwork-pto-full.png" alt="Full PTO panel showing the bed angle, air pressure, hydraulic pressure, oil temperature and five Numpad controls" width="356">

**Compact layout**

<img src="docs/mod-screenshots/groundwork-pto-compact.png" alt="Compact PTO panel showing the bed held at 28.6 degrees and all five Numpad controls" width="356">

## Download starter packages

| Category | Download | What to try |
| --- | --- | --- |
| Vehicles | [Starter Loader](examples/starters/starter-loader.gwsvehicle?raw=1) | Import a small original GLB with all 14 WL-19 parts. |
| Maps | [Starter Worksite](examples/starters/starter-worksite.groundwork-simulator-map?raw=1) | Import a 128 × 128 m gravel yard with an earth bank, player spawn and stock pickup spawn. |
| Items | [Starter Wash Table](examples/starters/starter-wash-table.gwsmod?raw=1) | Add the stock wash table to the main map. |
| Production Facilities | [Starter Trommel](examples/starters/starter-trommel.gwsmod?raw=1) | Add the stock mobile trommel to the main map. |
| Prefabs | [Starter Site Cabin](examples/starters/starter-site-cabin.gwsmod?raw=1) | Place a stock house prop on the main map. |
| Scripts / Tools | [Starter Tool](examples/starters/starter-tool.cmd?raw=1) | Save the CMD file, select **Scripts / Tools**, then import it. **Run script** prints a message and waits for a key. |

Import the archives directly with **Install from file**. To inspect one locally, open it with a ZIP utility or give a copy the extension `.zip`. Import the original filename. The three placement packages target `main-map-v2`. Select **MAIN MAP v2** under **Play**, tick the three placement packages, then choose **Play solo**. The Starter Worksite is a separate map. Runtime prerequisites are listed above.

The vehicle is a low-poly import example. Its driving, animation and fit in the WL-19 runtime require playtesting. The three placement JSON files in [examples](examples/) are editable, and [the example builder](examples/build_starters.py) regenerates the five archives using Python and Pillow.

The repository contains launcher and build source plus authored placement examples. See [credits and asset sources](CREDITS.md).
