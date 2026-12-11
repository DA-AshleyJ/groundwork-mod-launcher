# Groundwork Mod Launcher

[Full VirusTotal report](docs/VIRUSTOTAL-RESULTS.md)

A standalone Windows x64 launcher for Groundwork Simulator mods. It manages map sessions, shared vehicle sessions and on-demand tools.

## Play your first mod

1. Download and run [Groundwork Mod Launcher for Windows x64](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Windows-x64.exe). No Python installation is required.
2. In **Launcher settings**, select the Steam folder containing `game.exe` and click **Save settings**. In Steam, use **Manage → Browse local files** to find the folder.
3. On Steam 0.1.4.10, try the [Volvo L120H package](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/volvo-l120h.gwsvehicle). Drop it onto the launcher or use **Mods → Install from file** to add it.
4. Open **Play**, choose **MAIN MAP v2** or an imported worksite, tick the packages under **Session mods**, choose an empty save slot and click **Play solo** or **Play map solo**. In game, buy mod vehicles from **Field Journal → Machine Dealer**.

For an existing **MAIN MAP v2** save, tick the mods you want, open **Your saves**, and choose **Use existing save…**. Pick your save and confirm the copy. The launcher backs up the original and puts the playable copy in a free slot for that mod setup. Choose the copied slot when you play.

To resume the Playthrough that uses the EC530EL, choose **Playthrough with EC530EL** as the worksite, use the save's original packages and select its slot. The MAN Hooklift opens Groundwork's menu, where you choose the slot under **Load Existing Game**.

[Make a mod with the illustrated developer guide](MOD-AUTHORING.md) · [Install and play a mod with screenshots](docs/INSTALLING-MODS.md) · [Download working examples](#download-starter-packages)

## Build locally

1. Install Python 3.14 and the packages in `requirements-build.txt` to build from source.
2. Run `build.ps1` on Windows. The standalone executable is written to `Vehicle Mod Loader/Groundwork Mod Launcher.exe`.
3. Point Settings at your own game copies. The game archives and executables come from your local installation.

To bundle a key for your own public release, pass its absolute path to the build with `-ReleaseKeyFile`. Use the 32-byte, SHA-256-named file emitted by `--generate-package-key`. Anyone with the resulting build can retrieve the bundled key.

## Install and manage mods

See the [installation and troubleshooting guide](docs/INSTALLING-MODS.md).

Set **Steam game folder** in **Launcher settings** to the folder containing Groundwork's `game.exe`. The launcher uses its `Mods` subfolder for all six categories. **Open folder** on the **Mods** tab opens that shared folder.

Drag a .gwsvehicle, .gwsmod or .groundwork-simulator-map package onto the launcher window, or choose **Mods → Install from file**. You can also drop a ZIP containing up to 32 of those package files. The launcher validates the archive, copies it into the configured game's Mods folder and shows the result. Multiple packages can be dropped together. ZIP bundles may contain only Groundwork packages in safe paths, with a 256 MiB limit per package and a 512 MiB total uncompressed limit. The launcher validates every bundled package before copying any of them. Unsupported files are rejected; dropping a package does not execute it. You can also copy packages directly into Mods and press **Refresh**. New game packages found this way start disabled. Imported game packages start enabled unless the mod already has a saved state. Scripts and tools are opened on demand. Package validation checks structure and integrity, not the trustworthiness of code supplied by a third party.

The library shows installed, enabled, disabled and on-demand or stored counts. **Folder issues** lists packages that failed validation and files with duplicate mod IDs. If two files have the same ID, the current selection stays active until you import the preferred file. Refresh after removing files from Mods. On the first run after upgrading, the launcher copies registered packages into the new folder and preserves their enabled state and original files.

The bundled Vehicle Runtime Builder can protect a vehicle or runtime add-on. Run it with `--project <project-folder> --generate-package-key`, then with `--project <project-folder> --seal-package <original> <encrypted-copy> --key-file <key-file>`. Keep the original extension on the encrypted copy. Import it normally after installing the matching key in `%LOCALAPPDATA%\GroundworkLauncher\Package Keys`. Distribute keys separately from packages. Plain and encrypted copies of the same content use the same mod and save identity. The running game still needs access to its assets and runtime code.

## Runtime support

The current launcher prepares a version-specific runtime for modded sessions. Installing a package into `Mods` does not make the untouched Steam executable register new machines. The future goal is a built-in Groundwork Mods screen with no external launcher. See [native mod support requirements](docs/STOCK_GAME_MOD_API.md) for the game-side work needed to retire private builds and the launcher.

- Steam 0.1.4.10 supports the MAN Hooklift, Volvo L120H and UK Aggregate Tipper independently or together. The UK trailer uses the Groundwork PTO package. The MAN uses the launcher's shared PTO runtime. Groundwork Control Dial remains optional. The launcher stages the dealer entries and runtime files for the selected mods. On Steam 0.1.4.8 the launcher supports the existing shared vehicle selection and optional private live-display template for `volvo-full-dash` packages.
- The Volvo EC530EL package uses Steam 0.1.4.10. Import its `.gwsvehicle` file under **Vehicles** and buy it at the dealer. Its mirrors and rear screen use simplified scenery at the active worksite's authored placements.
- Maps and placements use the Steam 0.1.4.8 and 0.1.4.10 runtimes. Placement mods create a map variant with its own saves. To keep playing an existing map, use the original map and its placement selection. For older worlds, see the [legacy map setup guide](docs/INSTALLING-MODS.md#map-game-folder-0147).
- A copied stock-map save can run with stock vehicles in 0.1.4.8. The Volvo L120H falls back to the WL-19 and the UK Aggregate Tipper falls back to the Platform Trailer. [Tested vehicle save compatibility](docs/INSTALLING-MODS.md#play-a-copied-save-with-stock-vehicles)

## Author a mod

Use [**Mods → Build mod…**](MOD-AUTHORING.md#build-and-import-in-the-launcher) to build and import a vehicle GLB, extracted map export or placement manifest. The [CLI developer tools](MOD-AUTHORING.md#developer-tools) also support batch packaging, asset conversion and optional payloads. The [format reference](MOD-AUTHORING.md#file-formats-at-a-glance) lists the required files, vehicle nodes and supported asset IDs.

## Download mods

The [VirusTotal report](docs/VIRUSTOTAL-RESULTS.md) lists scan results by SHA-256 for the release downloads, starter packages, source archive and standalone PTO DLLs.

Mod repositories: [Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-blackridge-quarry) · [High Fell Quarries](https://github.com/DA-AshleyJ/groundwork-high-fell-quarries) · [Volvo L120H](https://github.com/DA-AshleyJ/groundwork-volvo-l120h) · [UK Aggregate Tipper](https://github.com/DA-AshleyJ/groundwork-uk-aggregate-tipper) · [Groundwork PTO source and scan evidence](https://github.com/DA-AshleyJ/groundwork-pto)

- [Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/Blackridge_Quarry.groundwork-simulator-map). Map for Steam 0.1.4.10 and 0.1.4.8 through the launcher. The legacy 0.1.4.7 menu is also available.

  <img src="docs/mod-screenshots/blackridge-quarry.webp" alt="Blackridge Quarry map overview showing the benches, haul road and settling pond" width="680">

- [High Fell Quarries v7](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/High_Fell_Quarries_v7.groundwork-simulator-map). Map for Steam 0.1.4.10 and 0.1.4.8 through the launcher. The legacy 0.1.4.7 menu is also available.

  <img src="docs/mod-screenshots/high-fell-quarries-v7.webp" alt="High Fell Quarries v7 map overview showing the reservoir and quarry roads" width="680">

- [Volvo L120H](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/volvo-l120h.gwsvehicle). Encrypted package for the 0.1.4.10 launcher. The Volvo has a 9 m³ bucket in the 0.1.4.8 shared runtime. [Earlier plain package](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/Volvo-L120H.gwsvehicle)

  <img src="docs/mod-screenshots/volvo-l120h.jpg" alt="Volvo L120H with its bucket raised beside the haul road in Groundwork Simulator" width="680">

- [MAN TGS Hooklift](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/man-hooklift.gwsmod). Encrypted 0.1.4.10 package with the drawbar, interchangeable bodies and Equipment PTO controls.
- [UK Aggregate Tipper](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/uk-aggregate-tipper.gwsmod) and its required [Groundwork PTO](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/groundwork-pto.gwsmod). Encrypted 0.1.4.10 packages. The [controls guide](docs/INSTALLING-MODS.md#use-the-tipper-and-its-pto-together) also documents the 0.1.4.8 cargo preview. The [standalone ZIP](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/mods-preview-1/UK-Aggregate-Tipper-v2.zip) remains available for legacy standalone saves.
- [Groundwork Control Dial](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-6/groundwork-control-dial.gwsmod) changes the control dial icons and highlights. Import the encrypted release file under **Scripts / Tools**, or use the [plain package](downloads/groundwork-control-dial.gwsmod?raw=1).

Launcher Preview 6 includes the key for the five encrypted downloads above. Import them directly. Plain packages also load, and independently encrypted mods can still use their author's key.

  <img src="docs/mod-screenshots/uk-aggregate-tipper.jpg" alt="UK Aggregate Tipper hitched to a truck with its tipper bed raised in Groundwork Simulator" width="680">

  **Multiplayer development update.** A local host-and-guest PTO test passed. The simulated guest received the correct bed position while raising, holding and lowering, and caught up after reconnecting. Two trailers kept independent state. Steam co-op integration and in-game multiplayer testing are still pending.

For installation notes and compatibility, see [Groundwork Mods Preview 1](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/mods-preview-1).

### Groundwork PTO

The power take-off (PTO) uses the tractor's engine to drive the tipper's hydraulic pump. Hitch the tipper and park. **P** or **Numpad 0** toggles the PTO. **Numpad 8** raises the bed, **Numpad 5** holds it at the current angle, **Numpad 2** lowers it, and **Ctrl+P** or **Numpad 9** shows or hides the panel. The staged ram and tailgate follow the bed. Engine revs adjust while the PTO is engaged.

The required Groundwork PTO package includes panel configuration. Choose the Full or Compact layout, scale the panel from 65% to 160%, and position it from any corner with adjustable X and Y offsets. Key bindings and engine RPM targets are editable too. [Configuration guide](docs/INSTALLING-MODS.md#configure-the-pto-panel)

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

Import the archives directly with **Import mods**. To inspect one locally, open it with a ZIP utility or give a copy the extension `.zip`. Import the original filename. The three placement packages target `main-map-v2`. Select **MAIN MAP v2** under **Play**, tick the three placement packages, then choose **Play map solo**. The Starter Worksite is a separate map. Runtime prerequisites are listed above.

The vehicle is a low-poly import example. Its driving, animation and fit in the WL-19 runtime require playtesting. The three placement JSON files in [examples](examples/) are editable, and [the example builder](examples/build_starters.py) regenerates the five archives using Python and Pillow.

The repository contains launcher and build source plus authored placement examples. See [credits and asset sources](CREDITS.md).
