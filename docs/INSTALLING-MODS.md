# Installing and testing mods

## First launch

1. Build the launcher with [build.ps1](../build.ps1), or use the Windows launcher build. Keep the `NativeLauncher` folder beside the launcher executable so it can find the bundled vehicle builder and map selector data.
2. In **Settings**, select the Steam game folder that directly contains `game.exe`. Use the game's **Browse local files** action in Steam if you need the path. The launcher creates `Mods` inside that directory.
3. Maps, placements and vehicle sessions use the checked 0.1.4.8 Steam build. Loader-only sessions also require the local shared runtime template listed in [the README](../README.md#runtime-support). Configure the [optional 0.1.4.7 copy](#map-game-folder-0147) to reopen saves made with the legacy map menu.
4. Download a starter from the [package list](../README.md#download-starter-packages) and keep its extension. Choose **Import mods**. For a standalone script or tool, open **Scripts / Tools** before importing.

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
3. Open launcher **Settings**, select **Browse** beside **Legacy map copy (optional)**, pick the folder from step 1, and save. Import a map, then select **Legacy map menu (0.1.4.7)** under **Play**, then choose **Open map menu** and select the map in **New Game**.

Leave the legacy folder blank if you only use Steam 0.1.4.8. The launcher does not download earlier game builds.

## Install, update and disable

- **Import mods** validates and copies the selected files. Passing packages appear in their manifest categories. A newly imported game package is enabled. An update with the same category and mod ID keeps the saved enable setting.
- **Open Mods** opens the configured folder. Drop a package there and press **Refresh** to discover it. A newly discovered game package starts disabled. A tool appears as **On demand** and runs only when you select it and choose **Run script** or **Run tool**.
- **Disable** keeps the package installed and excludes it from future sessions. Removal from the library means moving the file out of `Mods` and pressing **Refresh**.
- The header reports valid installed entries, enabled and disabled game packages, and on-demand or stored files. **Folder issues** lists files with invalid contents or duplicate IDs. To update a duplicate, import the preferred file. Use **Show file** to locate the accepted package. Search works across the current category and can be combined with a status filter.
- On upgrade, registered legacy mods are copied into the configured `Mods` folder. The enabled setting is carried across. The old packages stay in place. Changing the configured game folder copies the registered library to the new installation.

## Choose the right game session

- **Vehicles** → **Play solo** opens the shared vehicle session and its configured slot. Open the Field Journal, choose **Machine Dealer**, and look for the name from the mod manifest. For the starter, buy **Starter Loader**, then use **Tab** to cycle to the delivered vehicle.
- Select **Starter Worksite** directly in the map list under **Play**, then choose **Play map solo**. The launcher reuses the same local save for each map and placement combination.
- **Items**, **Production Facilities** and **Prefabs** → select **MAIN MAP v2** under **Play**, tick the desired placement packages under **Session packages**, then choose **Play map solo**. Each placement package declares its target map. The Starter Worksite is a separate custom map.
- Choose **MAIN MAP v2**, clear the session mods and choose **Play solo** to start the stock game. Select a save slot or leave **Game menu** selected.

For stock WL-19 plus Volvo, enable the Volvo package alone in **Vehicles** and open the shared vehicle session. The stock WL-19 remains in the game and in the dealer. The Volvo L120H has its own offer. The Starter Loader package is optional for vehicle authors.

**Play** opens the session workspace with map, save and launch options. Use the **Mods** tab to import and manage the library. The **Map** dropdown lists the stock map and every installed custom map. Selecting a map applies it to this session. **Session packages** shows installed vehicles and placements that target the picked map. Library enablement supplies the initial ticks. Changes here apply to the session. Required PTO is included automatically. Pick the solo save slot and difficulty when available. Window size and safe graphics apply at launch. Online co-op uses the game’s own save picker. Use the checkbox in a package row or press **Space** to enable or disable it. Disabled packages stay installed. Select a mod to see its dealer image when available. **Full image** opens the preview and can switch to an in-game screenshot where supplied.

Current map sessions use a separate save profile for each map, placement and vehicle combination. Re-enable the original selection to reopen its save. Use **Open legacy 0.1.4.7 map menu** to access legacy map slots.

Shared vehicle slots remember their package IDs after launch. The launcher blocks loading a tracked slot with packages missing or added. Re-enable the original packages, or use a free slot for a different selection. Older slots prompt you to confirm their package list once. With all vehicle mods disabled the launcher opens the stock game using its own saves. The checks do not verify compatibility between different versions of a package with the same ID.

### Play a copied save with stock vehicles

A copy of a **MAIN MAP v2** save loaded and saved successfully in Groundwork 0.1.4.8 using stock vehicle logic. Both vehicles stayed in the fleet. The Volvo L120H used the stock **WL-19**, and the UK Aggregate Tipper used the stock **Platform Trailer**. The stock models, capacities and controls apply, so the tipper uses the platform's controls and the PTO is unavailable.

Keep the original modded save and use a separate stock slot for the copy. The copied slot's map entry must point to the stock map on that PC. **Launch stock** opens the existing stock save library and does not copy modded saves into it.

The result covers these two stock-based vehicle mods on the stock map. Vehicles with a new type need their own fallback. Joining a modded host from a stock client remains untested.

## Play online

1. On each PC, enable the same packages. In **Play**, pick the same worksite type and, for a custom session, the same map.
2. Choose **Online co-op…**. Compare the setup code with the host. It covers the installed game executable and selected package files. It is separate from the lobby code.
3. Choose **Open game menu**, then **Multiplayer (Beta)** in Groundwork. The host chooses **Host Game**, sets lobby access and selects an existing save slot. Guests choose **Join by Code** and enter the lobby code provided by the host.

The slot picker in the launcher is for solo sessions. Guests join the hosted worksite through the lobby. In a 0.1.4.8 test with the Volvo L120H, UK Aggregate Tipper and Groundwork PTO enabled, the host saved and reopened the same slot. The second client on the same PC and Steam login was rejected during lobby authorisation with HTTP 400 (session became full while joining), although the host showed one player. Joining from a second PC and Steam account remains unverified.

Save names preload in **Play**. **Recent saves** lists the latest three saves for the selected setup. Click one to select its slot for solo play. **View saves** lists every slot with the map, difficulty, playtime and last saved date.

## Use the tipper and its PTO together

Install the two packages from the [downloads](../README.md#download-mods). The **UK Aggregate Tipper** appears under **Vehicles**. **Groundwork PTO** appears under **Scripts / Tools** as a runtime dependency. Enable the trailer. The launcher enables its installed PTO and prevents disabling it while the trailer is enabled.

The cargo preview is for the checked Windows Steam 0.1.4.8 build. Update both packages and rebuild the launcher’s bundled runtime helper using `build.ps1`. Use **Import mods** to update the existing entries in the game’s **Mods** folder. The shared runtime can stage the tipper alongside the Volvo and keeps the stock WL-19 and Platform Trailer available. Loader mods in this shared runtime use the stock WL-19 instrumentation. Use a Volvo-only session for its separate live-display integration.

- **Loading** — Park the trailer with the bed down. Pour loose material inside the sides with a nearby excavator. The load display appears automatically while operating the excavator within 24 m of the supported trailer. Successive bucketfuls build a visible soil layer. The rendered depth is increased for readability. The measured capacity is 15.5 m³, about 29 t at the reference bulk density.
- **Tipping** — Hitch a compatible tractor and park. **Ctrl+P** opens or closes the panel. **P** or **Numpad 0** toggles PTO. **I** or **Numpad 8** raises, **F8** or **Numpad 5** holds and **K** or **Numpad 2** lowers. The keys are configurable in the staged `Tipper PTO.ini` while the game is closed. Your edits persist for that prepared session.
- **Custom maps** — Select the map under **Play** and tick the vehicles you want under **Session packages**. The map, placements and vehicle selection form their own local save profile.
- **Preview limits** — Cargo tracking covers one supported trailer. Soil height growth was confirmed in Blackridge. Tailgate discharge passed the simulation checks. A complete in-game dump remains unverified, a reloaded test save opened with an empty bed, and multiplayer remains untested.

The legacy standalone tipper ZIP remains available for old standalone saves. For a new installation, use the two packages and the current launcher.

### Configure the PTO panel

The current Groundwork PTO package includes the Full and Compact layouts. You can also import the [alternate PTO defaults](../downloads/groundwork-pto-configurable.gwsmod?raw=1) if you prefer the panel visible on launch and Numpad-only toggles.

Launch your tipper session once. Close the game and edit `Tipper PTO.ini` beside `Groundwork Shared Vehicle Mods.exe` in that session's folder under `Shared Runtimes`, beside the launcher. Each prepared session stores its own settings.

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
| No package appears after copying | Use **Open Mods** to check the configured location. Place the archive at the folder root and press **Refresh**. |
| The package imports but starts disabled | Files picked up by Refresh require **Enable**. Imported updates keep the previous state. |
| A file appears in Folder issues | Open the issue details. A duplicate can be resolved by keeping one copy with the declared ID. Correct a malformed archive with the authoring guide. |
| There is no dealer entry | Confirm that the package is enabled in **Vehicles**, then use **Play solo** on the matching Steam build. The mod appears under its manifest name. |
| The game rejects a selected map | Check the Steam build, the map export's terrain entries, byte counts and checksum. Launch a fresh map or placement combination from the launcher. |
| A placement variant fails to build | Check `target_map`, enable the target if it is custom, and confirm that every asset ID and X/Z position is valid for that map. |
| Windows cannot create or write Mods | Check that the configured game directory is writable by your Windows account. The game can also be installed through Steam in a writable library. |
| Launch says the shared template is missing | Follow the exact compatibility paths in the README. A matching game build and the verified local runtime template are separate prerequisites. |

The [mod authoring guide](../MOD-AUTHORING.md) documents package fields, exact model names and pre-release checks.
