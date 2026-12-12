# Install and play Groundwork mods

## Quick start for Steam 0.1.4.10

1. Run **[one-click fleet setup](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe)**. The launcher opens and imports all seven vehicle packages, Groundwork PTO, Control Dial and two quarry maps. Setup adds a Start menu shortcut for next time. No Python installation is required.
2. If setup cannot find the game, open **Launcher settings → Steam game folder**, select the folder containing `game.exe` and save. In Steam, **Manage → Browse local files** opens that folder.
3. In **Play**, choose **MAIN MAP v2** or a quarry and tick the mods you want under **Session mods**. Select an empty slot and click **Play solo**. To keep playing a compatible **MAIN MAP v2** save, choose **Your saves → Use existing save…** and follow the prompts to copy it.
4. If the MAN opens the game menu, choose **Load Existing Game** for the selected save or **New Game** for an empty slot. In the game, open **Field Journal → Machine Dealer → Machines & Equipment** and order the vehicle. Use **Tab** after delivery to cycle to vehicles you own.

For individual mods, open the [standalone launcher](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe) and use **GitHub mods**. Select a package and click **Install**. The catalogue also installs Groundwork PTO for the UK Aggregate Tipper.

[Using the mods](#using-the-mods) · [Set up a play session](#choose-the-right-game-session) · [Make a mod](../MOD-AUTHORING.md)

To change the display for one session, use **Play → Window size**. Pick a preset such as 720p, 1080p, 1440p, 4K, 16:10 or ultrawide, or type a custom size like `3000x1250`. Select **Use game setting** to use Groundwork's own display settings. Set your default under **Launcher settings → Game window size**.

## First launch

For a manual install, download and run the [standalone launcher for Windows x64](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe). No Python installation is required. Developers can also [build from source](../README.md#source-build).

Select **Launcher settings** in the sidebar. The annotated screenshot below shows an earlier layout.

![Launcher settings with callout 1 beside Browse for the Steam game folder and callout 2 beside Save settings.](guide-images/launcher-settings.png)

1. Beside **Steam game folder**, click **Browse** and select the folder that directly contains `game.exe`. In Steam, right-click Groundwork Simulator and choose **Manage → Browse local files** to find it.
2. Click **Save settings**. The launcher creates the `Mods` folder inside the game folder.

Use the current Windows launcher with your Steam installation. Custom maps launch directly from **Play**.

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

## Vehicle runtime storage

The launcher keeps the two most recently used vehicle setups in `%LOCALAPPDATA%\GroundworkLauncher\Vehicle Runtimes`. It clears older generated copies on startup and after preparing a setup. Selecting an older combination rebuilds it from your installed mods. Running copies, folders with modified PTO settings and folders containing a `.keep` file are left alone. Saves, controller profiles and installed mods live outside this cache. Windows may count the same Steam asset pack several times when showing folder sizes.

## Uninstall the Windows launcher

Close the launcher and open **Windows Settings → Apps → Installed apps → Groundwork Mod Launcher → Uninstall**. If you installed an older preview without that entry, run the [standalone uninstaller](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Uninstall.exe).

The uninstaller removes the installed app and its Start menu shortcut. Optionally select **Permanently delete installed and cached mod packages** to remove packages from the configured game's `Mods` folder and the launcher's download, setup and uninstalled-mod caches. Groundwork, saves, save backups and settings remain on your PC. Keep the packages or reinstall them before reopening saves that require them.

## Play a custom map

Use **Install from file** to add a map archive, or choose a map in **GitHub mods**. In **Play**, choose **Change map**, select the worksite and save slot, tick your mods and click **Play solo**.

Drop a `.gwsvehicle`, `.gwsmod`, `.groundwork-simulator-map` or a ZIP containing those packages onto the launcher to import it. The launcher checks each package before installing it.

## Install, update and disable

When mod updates are available, the top bar shows the number pending. Open that button and choose **Update all** in **GitHub mods**. The launcher updates installed mods and their required dependencies.

When a new launcher is available, choose **Update launcher** in the top bar. The launcher verifies the download and restarts after applying the update. Use **Check for updates** to check on demand.

Open **GitHub mods**. Select a package and click **Install**, or **Update** when a newer version is available. The catalogue checks the release download and installs its required packages.

The launcher checks GitHub for launcher and installed mod updates at startup. Opening **GitHub mods** fetches the catalogue again.

If setup, import or launch fails, choose **Launcher settings → Open logs**. The current log is %LOCALAPPDATA%\GroundworkLauncher\Logs\launcher.log.

### USB joystick controls

Configure and calibrate your USB joysticks in Groundwork launched directly from Steam, then close the game so it saves the bindings. Start your mod session from Launcher Preview 14 or later. The launcher copies the Steam joystick bindings into a mod profile that needs them and keeps joystick setups already configured for that profile. If needed, use Groundwork's normal Controls menu to check the assigned devices and axes.

Preview 16 also copies Steam gamepad bindings, including bindings for individual machine types, into mod profiles without customised gamepad controls.

If a stick, wheel or pedal is assigned but shows **Not connected**, leave the hardware plugged in and compare **Controls → Joysticks / Wheels → Setup / devices** in stock Steam Groundwork and the launcher session. Use the same powered USB ports and test from the cab in both sessions. If Groundwork sees the hardware as an Xbox gamepad, try disabling Steam Input for Groundwork specifically. See the [game's controls guide](https://groundworksimulatorwiki.com/controls/#road-building-controller-changes).

If it works in Steam and fails in the launcher, save the two most recent `runtime-*.log` files, one from each session. They are under the session profile's `data\logs` folder in `%APPDATA%`. The stock profile is `groundwork-simulator\groundwork-simulator`. The [controller comparison tool](../tools/Compare-GroundworkControllers.ps1) extracts the input counts and assignment status without including device identifiers or save data.

To remove a mod, select it and click **Uninstall**. The launcher moves copies of the package into **Uninstalled Mods** under the launcher data folder. Saves and their mod records stay in place. Reinstall required packages before reopening a save that uses them.

For an individual file, choose **Install from file**. You can use a [release download](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest) or a [starter package](../README.md#download-starter-packages). If a download comes inside a ZIP, extract the package from that outer ZIP and keep its original extension.

The screenshots below use an earlier launcher layout. Follow the control names in the steps for Preview 27.

![Mods screen with markers for Import mods, the category list, Refresh and the package enable checkboxes.](guide-images/mod-library.png)

1. Click **Install from file** and pick the downloaded package.
2. Find it under its category on the left. For a stand-alone script or tool, choose **Scripts / Tools** before importing, then use **Run script** or **Run tool** when you need it.
3. If you copied the file manually, use **Open folder** to check its location and **Refresh** to discover it.
4. Check that the package says **Enabled**. Use the row checkbox or the **Enable** button if needed.

- **Install from file** validates and copies the selected files. Passing packages appear in their manifest categories. A newly imported game package is enabled. An update with the same category and mod ID keeps the saved enable setting.
- **Open folder** opens the configured Mods folder. Newly discovered game packages start disabled. A runnable tool appears as **On demand**.
- **Disable** keeps the package installed and excludes it from future sessions. Steam 0.1.4.10 stages only the selected dealer entries and mod files. Choose **Uninstall** to remove the package from the active library.
- The header reports valid installed entries, enabled and disabled game packages, and on-demand or stored files. **Folder issues** lists files with invalid contents or duplicate IDs. To update a duplicate, import the preferred file. Use **Show file** to locate the accepted package. Search works across the current category and can be combined with a status filter.
- On upgrade, registered legacy mods are copied into the configured `Mods` folder. The enabled setting is carried across. The old packages stay in place. Changing the configured game folder copies the registered library to the new installation.

## Choose the right game session

![Play screen with numbered callouts beside Map, Session mods, Save slot, Recent saves and the launch button. Blackridge Quarry is selected with a Volvo, a tipper and the required PTO.](guide-images/play-session.png)

1. **Change map** opens the worksite list. **MAIN MAP v2** is the stock map. Pick your imported map here if you want a custom worksite.
2. **Session mods** selects vehicles and matching placements for this run. Tick the mods you want. The launcher includes required PTO for the tipper when it is installed.
3. **Save slot** selects a world or an empty slot for solo play. Pick a difficulty for a new save. Window size and safe graphics apply at launch.
4. **Recent saves** shows the latest saves for the current setup. Click a save to select it. **Your saves** lists every slot with its map, difficulty, time played and last saved date.
5. **Play solo** starts the selected save. **Open game menu** lets you choose inside Groundwork. **Online co-op** guides you through preparation for hosting or joining.

For a new game, choose an empty slot and click **Play solo**. To use a personal **MAIN MAP v2** save, select **MAIN MAP v2**, tick the vehicle and placement mods you want, then choose **Your saves → Use existing save…**. Select your save and confirm. If the selected slot is occupied, the launcher uses the first free slot and shows its number before you confirm. The original save is backed up before the copy is made. A different imported map has its own save slots.

To back up a save without starting a session, open **Your saves**, select the slot and choose **Back up slot**. Backups are stored under `%LOCALAPPDATA%\GroundworkLauncher\Save Backups`. A backup includes the slot, its index and any companion files.

**Play solo** opens a selected custom map and slot directly, including when the MAN Hooklift is enabled. For a MAIN MAP v2 session with the MAN Hooklift and no placement mods, choose your slot from the Groundwork menu.

- **Vehicle** → select the package under **Session mods**, then open **Field Journal → Machine Dealer → Machines & Equipment**. Order the named model. The Volvo L120H and EC530EL have their own entries. Use **Tab** after delivery to cycle to vehicles you own. The Starter Loader example uses the supported Steam 0.1.4.8 build.
- **Custom map** → choose its name using **Change map**, such as **Starter Worksite**. The game opens on that worksite.
- **Item, facility or prefab** → choose its target map first. The starter placements target **MAIN MAP v2**. Tick the package in **Session mods**, then look for the placed asset in the world.
- **Stock game** → choose **MAIN MAP v2** and clear the session mods. Select a save slot or leave **Game menu** selected.

Current map sessions use a separate save profile for each map, placement and vehicle combination. Re-enable the original selection to reopen its save.

Shared vehicle slots remember their package IDs after launch. The launcher blocks loading a tracked slot with packages missing or added. Re-enable the original packages, or use a free slot for a different selection. Older slots prompt you to confirm their package list once. With all vehicle mods disabled the launcher opens the stock game using its own saves. The checks do not verify compatibility between different versions of a package with the same ID.

### Copy a save without a vehicle mod

With the save's current packages selected, open **Your saves**, select the save and click **Copy without mod…**. Choose the Scania G500 XT 6x4, Volvo EC530EL or Volvo L120H. The launcher puts the copy in a free slot for the reduced mod selection and keeps the original save and its mod list.

This option uses Steam 0.1.4.10 saves tracked by the launcher. Park the selected vehicles, empty their buckets and switch to another vehicle before saving. The launcher only removes vehicles at the end of the saved fleet list, where removal keeps all other saved vehicle slot numbers unchanged. It also checks for saved links such as hitches, winches and occupants before creating the copy.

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

1. Use the same launcher and Steam game version on each PC. In **Play**, enable the same packages and choose the same worksite and map.
2. Choose **Online co-op**. The host shares the setup code and selects **Open to host**. Guests paste that code into **Host setup code** to enable **Open to join**. The code checks the staged executable, worksite, mod runtime files and selected packages. For stock co-op, choose **Open game menu**.
3. In Groundwork, choose **Multiplayer (Beta)**. The host chooses **Host Game**, sets lobby access and selects an existing save slot. Guests choose **Join by Code** and enter the separate lobby code provided by the host.

The slot picker in the launcher is for solo sessions. Guests join the hosted worksite through the lobby. All the Steam 0.1.4.10 dealer entries have [fixed shop IDs](../MOD-AUTHORING.md#reserve-and-check-shop-ids), and matching setup codes confirm that the compared runtime files agree. Vehicle and equipment synchronisation still needs a live test with two Steam accounts. An earlier 0.1.4.8 host test saved and reopened the same slot, but Steam rejected the second client on the host's account.

MAN bulk cargo has not been verified in multiplayer. Use an empty MAN body for a co-op hooklift test.

## Using the mods

See the [individual mod guides](mods/README.md) for controls and setup for each vehicle, tool and map.

### Volvo L120H

Select **Volvo L120H** under **Session mods**, then order **Volvo L120H** in **Machines & Equipment**. The loader uses the normal Groundwork loader controls for driving, lifting and tipping the bucket.

### Volvo EC530EL

Import **volvo-ec530el.gwsvehicle**, tick **Volvo EC530EL** in **Play → Session mods**, then order **Volvo EC530EL** in **Machines & Equipment**. Use Groundwork's excavator joystick setup and the usual excavator controls.

In the operator's seat, press **Ctrl+M** to open **Dig Assist**. Bring the cutting edge to the height you want and click **Set grade**. This captures the height and bucket pitch and enables assistance. **Save bucket angle** updates the pitch. **Return to Dig** or **Ctrl+R** restores that pitch. Close the panel with **Esc** or **Ctrl+M** before moving the controls.

### Liebherr LTM 1050

Enable **Liebherr LTM 1050** under **Session mods**. Order it from **Mobile Crane** in the dealer. See the [crane guide](mods/liebherr-ltm1050.md) for cab, boom and hook controls.

### Volvo EC950EL

Install **Volvo EC950EL** from **GitHub mods**, tick it under **Session mods**, then order it in **Machines & Equipment**. Use Groundwork's excavator bindings for the tracks, slew, boom, stick and bucket. See the [EC950EL guide](mods/volvo-ec950el.md).

### Scania G500 XT 6x4

Import [scania-xt-6x4.gwsvehicle](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/scania-xt-6x4.gwsvehicle) through **Install from file**, or install **Scania G500 XT 6x4** from **GitHub mods**, then tick it in **Play → Session mods**. In Groundwork, open **Field Journal → Machine Dealer → Machines & Equipment** and order **Scania G500 XT 6x4**. Use **Tab** after delivery to cycle to vehicles you own. Drive it with the normal Groundwork road-tractor controls.

### MAN Hooklift bodies and drawbar

Install **MAN TGS Hooklift** and **Groundwork PTO**. Choosing the MAN in **GitHub mods** installs both. Enable the MAN in **Play → Session mods**. In **Machines & Equipment**, the truck, **MAN Hooklift Tipper Body**, **MAN Hooklift Flatbed Body** and **MAN Hooklift Drawbar** are separate purchases. Sit in the truck and choose **Equipment → PTO ON** to operate hooklift hydraulics. Choose **PTO OFF** to regain steering control.

### Quarry maps and Control Dial

Import **Blackridge Quarry** or **High Fell Quarries v7**, select it under **Play → Change map** and start an empty slot for that map. Import **Groundwork Control Dial** and enable it in the launcher to use its icon and highlight changes in-game.

### Use the tipper and its PTO together

Install **UK Aggregate Tipper** and **Groundwork PTO** from the [release downloads](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest). Enable the trailer under **Vehicles**. The launcher includes its installed PTO automatically. In-game, order the trailer under **Machines & Equipment**, hitch it to a compatible towing vehicle, park and open **Equipment** from the towing vehicle to operate the tipper.

For a diagnostic log, add `StatusLog=1` under `[Diagnostics]` in the active runtime's `Tipper PTO.ini`. Logging is off by default.

On Steam 0.1.4.10, both packages work in the combined fleet or in a UK tipper session. Use **Install from file** to update your existing entries, select the UK trailer and open Equipment from its towing vehicle. The following cargo-preview notes cover the original 0.1.4.8 release.

- **Loading** — Park the trailer with the bed down. Pour loose material inside the sides with a nearby excavator. The load display appears automatically while operating the excavator within 24 m of the supported trailer. Successive bucketfuls build a visible soil layer. The rendered depth is increased for readability. The measured capacity is 15.5 m³, about 29 t at the reference bulk density.
- **Tipping** — Hitch a compatible tractor and park. **Ctrl+P** opens or closes the panel. **P** or **Numpad 0** toggles PTO. **I** or **Numpad 8** raises, **F8** or **Numpad 5** holds and **K** or **Numpad 2** lowers. The keys are configurable in the staged `Tipper PTO.ini` while the game is closed. Your edits persist for that prepared session.
- **Custom maps** — Select the map under **Play** and tick the vehicles you want under **Session mods**. The map, placements and vehicle selection form their own local save profile.
- **Preview limits** — Cargo tracking covers one supported trailer. Soil height growth was confirmed in Blackridge. Tailgate discharge passed the simulation checks. A complete in-game dump remains unverified, a reloaded test save opened with an empty bed, and multiplayer remains untested.

The legacy standalone tipper ZIP remains available for old standalone saves. For a new installation, use the two packages and the current launcher.

### Configure the PTO panel

The current Groundwork PTO package includes the Full and Compact layouts. You can also import the [alternate PTO defaults](../downloads/groundwork-pto-configurable.gwsmod?raw=1) if you prefer the panel visible on launch and Numpad-only toggles.

![Compact PTO panel with the engaged indicator, bed angle, active Hold button and key bindings along the bottom.](mod-screenshots/groundwork-pto-compact.png)

The Compact example shows the Numpad bindings. Your panel lists its configured keys along the bottom.

Launch your tipper session once. Close the game and edit `Tipper PTO.ini` beside `Groundwork Shared Vehicle Mods.exe` in that session's folder under `%LOCALAPPDATA%\GroundworkLauncher\Vehicle Runtimes`. Each prepared session stores its own settings.

The MAN TGS Hooklift, UK Aggregate Tipper and Volvo L120H can share a session on the checked 0.1.4.8 build. Groundwork PTO follows the active vehicle and supported attachment. In the MAN, choose **Equipment → PTO ON** to open the panel and move the arm with the left stick. Choose **PTO OFF** through the Control Dial to close the panel and return the stick to steering. The UK trailer uses the configured keyboard controls when hitched to a TT-66. The Volvo keeps its loader controls.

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
| Launch says the shared-loader runtime template is missing or changed | Download the [current Windows EXE](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-GitHub-Windows-x64.exe) and confirm that **Steam game folder** points to your Steam installation. |

The [mod authoring guide](../MOD-AUTHORING.md) documents package fields, exact model names and pre-release checks.
