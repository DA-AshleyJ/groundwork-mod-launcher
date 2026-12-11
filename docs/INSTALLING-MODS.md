# Installing and testing mods

[Set the game folder](#first-launch) → [Import your mod](#install-update-and-disable) → [Set up your session](#choose-the-right-game-session)

Making a mod? Start with the [illustrated developer guide](../MOD-AUTHORING.md).

## First launch

Download and run [Groundwork Mod Launcher for Windows x64](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Windows-x64.exe). The EXE contains its runtime builder and works on its own. No Python installation is required. Developers can also [build from source](../README.md#build-locally).

Open **Launcher settings** in the top-right corner.

![Launcher settings with callout 1 beside Browse for the Steam game folder and callout 2 beside Save settings. The optional legacy folder is empty.](guide-images/launcher-settings.png)

1. Beside **Steam game folder**, click **Browse** and select the folder that directly contains `game.exe`. In Steam, right-click Groundwork Simulator and choose **Manage → Browse local files** to find it.
2. Click **Save settings**. The launcher creates the `Mods` folder inside the game folder.

Use the current Windows launcher for Steam 0.1.4.10. The launcher builds the session from your own Steam installation. Windows Steam 0.1.4.8 is also supported for its existing mod sessions. Fill in the [legacy folder](#map-game-folder-0147) only if you use a separate 0.1.4.7 copy.

Example layout on Windows:

```text
Groundwork Simulator/
├── game.exe
├── assets/
└── Mods/
    ├── starter-loader.gwsvehicle
    ├── starter-worksite.groundwork-simulator-map
    ├── starter-wash-table.gwsmod
    ├── starter-trommel.gwsmod
    ├── starter-site-cabin.gwsmod
    └── starter-tool.cmd
```

Keep packages as files at the top level of `Mods`. The launcher scans that directory. Put source projects, unpacked archives and work in progress in your authoring folder.

## Map game folder (0.1.4.7)

1. Locate your own Windows Groundwork Simulator 0.1.4.7 backup. Keep it in a separate folder outside your regular Steam game directory. You can name it anything. For example, `C:\Games\Groundwork 0.1.4.7` should directly contain `game.exe` and `assets\assets.pak`.
2. Download and extract [Menu Map Selector v0.3.2](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/menu-map-selector-v0.3.2) by SetAName. Copy `menu-patch-data.json` and `menu-payload.bin` from its `builds/0.1.4.7` folder into `NativeLauncher/MapPatch` beside the launcher. The launcher applies these files to a private game session.
3. Open **Launcher settings**, select **Browse** beside **Legacy map copy (optional)**, pick the folder from step 1, and save. Import a map, then select **Legacy map menu (0.1.4.7)** under **Play**, then choose **Open map menu** and select the map in **New Game**.

Leave the legacy folder blank for Steam 0.1.4.8 or 0.1.4.10. The launcher does not download earlier game builds.

## Install, update and disable

Download a starter from the [package list](../README.md#download-starter-packages) or choose a [finished mod](../README.md#download-mods). Keep the mod package's extension. If the download is a ZIP containing Groundwork package files, you can drop the ZIP onto the launcher without extracting it. The ZIP must contain only .gwsvehicle, .gwsmod or .groundwork-simulator-map files in safe paths.

![Mods screen with markers for Import mods, the category list, Refresh and the package enable checkboxes.](guide-images/mod-library.png)

1. Drag the package or package ZIP onto the launcher window, or open **Mods → Install from file** and pick it.
2. Find each imported package under its category on the left. For a stand-alone script or tool, choose **Scripts / Tools** and use **Install from file**, then **Run script** or **Run tool** when you need it. Drag and drop accepts Groundwork packages only.
3. If you copied the file manually, use **Open folder** to check its location and **Refresh** to discover it.
4. Check that the package says **Enabled**. Use the row checkbox or the **Enable** button if needed.

- **Drag and drop** and **Install from file** validate and copy the selected packages. Passing packages appear in their manifest categories. A newly imported game package is enabled. An update with the same category and mod ID keeps the saved enable setting.
- **Open folder** opens the configured Mods folder. Newly discovered game packages start disabled. A runnable tool appears as **On demand**.
- **Disable** keeps the package installed and excludes it from future sessions. Steam 0.1.4.10 stages only the selected dealer entries and mod files. Removal from the library means moving the file out of `Mods` and pressing **Refresh**.
- The header reports valid installed entries, enabled and disabled game packages, and on-demand or stored files. **Folder issues** lists files with invalid contents or duplicate IDs. To update a duplicate, import the preferred file. Use **Show file** to locate the accepted package. Search works across the current category and can be combined with a status filter.
- On upgrade, registered legacy mods are copied into the configured `Mods` folder. The enabled setting is carried across. The old packages stay in place. Changing the configured game folder copies the registered library to the new installation.

## Choose the right game session

![Play screen with numbered callouts beside Map, Session mods, Save slot, Recent saves and Play map solo. Blackridge Quarry is selected with a Volvo, a tipper and the required PTO.](guide-images/play-session.png)

1. **Map** selects the worksite. **MAIN MAP v2** is the stock map. Pick your imported map here if you want a custom worksite.
2. **Session mods** selects vehicles and matching placements for this run. Tick the mods you want. The launcher includes required PTO for the tipper when it is installed.
3. **Save slot** selects a world or an empty slot for solo play. Pick a difficulty for a new save. Window size and safe graphics apply at launch.
4. **Recent saves** shows the latest saves for the current setup. Click a save to select it. **Your saves** lists every slot with its map, difficulty, time played and last saved date.
5. **Play solo** or **Play map solo** starts the selected session. **Online co-op…** opens the game menu for hosting or joining.

For a new game, choose an empty slot and click **Play solo**. To use a personal **MAIN MAP v2** save, select **MAIN MAP v2**, tick the vehicle and placement mods you want, then choose **Your saves → Use existing save…**. Select your save and confirm. If the selected slot is occupied, the launcher uses the first free slot and shows its number before you confirm. The original save is backed up before the copy is made. A different imported map has its own save slots.

To back up a save without starting a session, open **Your saves**, select the slot and choose **Back up slot**. Backups are stored under `%LOCALAPPDATA%\GroundworkLauncher\Save Backups`. A backup includes the slot, its index and any companion files.

The MAN Hooklift opens the Groundwork menu. Choose **Load Existing Game** there and select the slot shown in the launcher.

- **Vehicle** → select the package under **Session mods**, then open **Field Journal → Machine Dealer** in the game. Buy **Volvo L120H**, then use **Tab** to cycle to the delivered vehicle. The Volvo has its own offer alongside the stock WL-19. Use the **Starter Loader** example on the supported Steam 0.1.4.8 build.
- **Custom map** → choose its name under **Map**, such as **Starter Worksite**. The game opens on that worksite.
- **Item, facility or prefab** → choose its target map first. The starter placements target **MAIN MAP v2**. Tick the package in **Session mods**, then look for the placed asset in the world.
- **Stock game** → choose **MAIN MAP v2** and clear the session mods. Select a save slot or leave **Game menu** selected.

Current map sessions use a separate save profile for each map, placement and vehicle combination. Re-enable the original selection to reopen its save. Use **Open legacy 0.1.4.7 map menu** to access legacy map slots.

Shared vehicle slots remember their package IDs after launch. The launcher blocks loading a tracked slot with packages missing or added. Re-enable the original packages, or use a free slot for a different selection. Older slots prompt you to confirm their package list once. With all vehicle mods disabled the launcher opens the stock game using its own saves. The checks do not verify compatibility between different versions of a package with the same ID.

### Play a copied save with stock vehicles

A copy of a **MAIN MAP v2** save loaded and saved successfully in Groundwork 0.1.4.8 using stock vehicle logic. Both vehicles stayed in the fleet. The Volvo L120H used the stock **WL-19**, and the UK Aggregate Tipper used the stock **Platform Trailer**. The stock models, capacities and controls apply, so the tipper uses the platform's controls and the PTO is unavailable.

Keep the original modded save and use a separate stock slot for the copy. The copied slot's map entry must point to the stock map on that PC. **Launch stock** opens the existing stock save library and does not copy modded saves into it.

The result covers these two stock-based vehicle mods on the stock map. Vehicles with a new type need their own fallback. Joining a modded host from a stock client remains untested.

### Load the quarry site office on a Playthrough copy

Use the Steam 0.1.4.10 fleet runtime for MAIN MAP v2 and the [quarry office placement JSON](../Vehicle%20Mod%20Loader/Steam01410/quarry-site-office.placements.json). Put the JSON beside the source save as `slot-02.placements.json` for `slot-02.groundwork-simulator`.

```powershell
& "C:\path\to\Groundwork Mod Launcher.exe" --placement-copy "C:\path\to\fleet\game.exe" "C:\path\to\slot-02.groundwork-simulator"
```

The launcher creates a private copy on the first run and reuses the copied save on later runs. It reads the three positions from the JSON at launch. The original map archive and source save retain their existing contents. Edit the JSON with Groundwork closed and use the same command to load the revised positions.

## Play online

1. On each PC, enable the same packages. In **Play**, pick the same worksite type and, for a custom session, the same map.
2. Choose **Online co-op…**. The host shares the setup code and selects **Open to host**. Guests paste that code into **Host setup code** to enable **Open to join**. The code checks the staged executable, worksite, supported mod runtime files and selected packages. For stock co-op, choose **Open game menu**.
3. In Groundwork, choose **Multiplayer (Beta)**. The host chooses **Host Game**, sets lobby access and selects an existing save slot. Guests choose **Join by Code** and enter the separate lobby code provided by the host.

The slot picker in the launcher is for solo sessions. Guests join the hosted worksite through the lobby. In a 0.1.4.8 test with the Volvo L120H, UK Aggregate Tipper and Groundwork PTO enabled, the host saved and reopened the same slot. The second client on the same PC and Steam login was rejected during lobby authorisation with HTTP 400 (session became full while joining), although the host showed one player. Joining from a second PC and Steam account remains unverified.

MAN bulk cargo is disabled in multiplayer. Use an empty MAN body for a co-op hooklift test.

## Find the MAN bodies and drawbar

Enable **MAN TGS Hooklift** in **Play → Session mods**. In **Field Journal → Machine Dealer**, open **Machines & Equipment**. The dealer lists **MAN Hooklift Tipper Body**, **MAN Hooklift Flatbed Body** and **MAN Hooklift Drawbar** as separate purchases. The UK Aggregate Tipper has its own listing and uses its required Groundwork PTO package.

## Use the tipper and its PTO together

Install the two packages from the [downloads](../README.md#download-mods). The **UK Aggregate Tipper** appears under **Vehicles**. **Groundwork PTO** appears under **Scripts / Tools** as a runtime dependency. Enable the trailer. The launcher enables its installed PTO and prevents disabling it while the trailer is enabled.

For a diagnostic log, add `StatusLog=1` under `[Diagnostics]` in the active runtime's `Tipper PTO.ini`. Logging is off by default.

On Steam 0.1.4.10, both packages work in the combined fleet or in a UK tipper session. Use **Import mods** to update your existing entries, select the UK trailer and open Equipment from its towing vehicle. The following cargo-preview notes cover the original 0.1.4.8 release.

- **Loading** — Park the trailer with the bed down. Pour loose material inside the sides with a nearby excavator. The load display appears automatically while operating the excavator within 24 m of the supported trailer, regardless of which supported towing truck is active. Successive bucketfuls build a visible soil layer. The rendered depth is increased for readability. The measured capacity is 15.5 m³, about 29 t at the reference bulk density.
- **Tipping** — Hitch a compatible tractor and park. **Ctrl+P** opens or closes the panel. **P** or **Numpad 0** toggles PTO. **I** or **Numpad 8** raises, **F8** or **Numpad 5** holds and **K** or **Numpad 2** lowers. The keys are configurable in the staged `Tipper PTO.ini` while the game is closed. Your edits persist for that prepared session.
- **Custom maps** — Select the map under **Play** and tick the vehicles you want under **Session mods**. The map, placements and vehicle selection form their own local save profile.
- **Preview limits** — Cargo tracking covers one supported trailer. Soil height growth was confirmed in Blackridge. Tailgate discharge passed the simulation checks. A complete in-game dump remains unverified, a reloaded test save opened with an empty bed, and multiplayer remains untested.

The legacy standalone tipper ZIP remains available for old standalone saves. For a new installation, use the two packages and the current launcher.

### Configure the PTO panel

The current Groundwork PTO package includes the Full and Compact layouts. You can also import the [alternate PTO defaults](../downloads/groundwork-pto-configurable.gwsmod?raw=1) if you prefer the panel visible on launch and Numpad-only toggles.

![Compact PTO panel with the engaged indicator, bed angle, active Hold button and key bindings along the bottom.](mod-screenshots/groundwork-pto-compact.png)

The Compact example shows the Numpad bindings. Your panel lists its configured keys along the bottom.

Launch your tipper session once. Close the game and edit `Tipper PTO.ini` beside `Groundwork Shared Vehicle Mods.exe` in that session's folder under `%LOCALAPPDATA%\GroundworkLauncher\Vehicle Runtimes`. Each prepared session stores its own settings.

The MAN TGS Hooklift, UK Aggregate Tipper and Volvo L120H can share a session on the checked 0.1.4.8 build. Groundwork PTO follows the active vehicle and supported attachment. In the MAN, choose **Equipment → PTO ON** to open the panel and move the arm with the left stick. Choose **PTO OFF** through the Control Dial to close the panel and return the stick to steering. The UK trailer follows the same Equipment PTO handoff in the unified 0.1.4.10 runtime; use the towing vehicle's right stick to raise/lower while PTO is on and release it to return the valve to hold. Its configured keyboard bindings remain as a fallback. The Volvo keeps its loader controls.

For MAN body names, captions and capabilities, edit `Hooklift PTO.ini` in that session's folder. See the [PTO profile reference](../MOD-AUTHORING.md#pto-profiles).

```ini
[Panel]
Visible=1
Layout=Compact
Corner=BottomRight
ScalePercent=85
OffsetX=24
OffsetY=36
```

`Layout` accepts `Full` or `Compact`. Full adds the air, hydraulic pressure and oil temperature gauges. `Corner` accepts `TopLeft`, `TopRight`, `BottomLeft` or `BottomRight`. `ScalePercent` accepts 65–160. Offsets measure the gap inwards from the selected edges at 100% Windows scaling. The panel fits within the game window. Set `Visible=0` to start with the panel hidden.

Edit `[Keys]` to change the bindings. PTO defaults to `P` or `NUMPAD0`. The panel defaults to `Ctrl+P` or `NUMPAD9`. Use `NONE` to disable a binding. Edit `[Engine]` to adjust the raise, hold and lower RPM targets from 600 to 1,800. Relaunch the game to apply changes.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| No package appears after copying | Use **Open folder** in **Mods** to check the configured location. Place the archive at the folder root and press **Refresh**. |
| A placement appears in Mods but is missing under Session mods | Select the map declared by the package. Authors can check the [target map and coordinates](../MOD-AUTHORING.md#items-production-facilities-and-prefabs). |
| A recent save disappears after changing the map or packages | Restore the original map and package selection in **Play**. That setup has its own save profile. |
| The package imports but starts disabled | Files picked up by Refresh require **Enable**. Imported updates keep the previous state. |
| A file appears in Folder issues | Open the issue details. A duplicate can be resolved by keeping one copy with the declared ID. Correct a malformed archive with the authoring guide. |
| There is no dealer entry | Confirm that the package is enabled in **Vehicles**, then use **Play solo** on the matching Steam build. The mod appears under its manifest name. |
| The game rejects a selected map | Check the Steam build, the map export's terrain entries, byte counts and checksum. Launch a fresh map or placement combination from the launcher. |
| A placement variant fails to build | Check `target_map`, enable the target if it is custom, and confirm that every asset ID and X/Z position is valid for that map. |
| Windows cannot create or write Mods | Check that the configured game directory is writable by your Windows account. The game can also be installed through Steam in a writable library. |
| Launch says the shared-loader runtime template is missing or changed | Download the [current Windows EXE](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Windows-x64.exe) and confirm that **Steam game folder** points to your Steam installation. |

The [mod authoring guide](../MOD-AUTHORING.md) documents package fields, exact model names and pre-release checks.
