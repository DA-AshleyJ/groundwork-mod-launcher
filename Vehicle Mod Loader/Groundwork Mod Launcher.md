# Groundwork Mod Launcher

Open **Groundwork Mod Launcher.exe** in this folder. The Mods folder lives inside the game directory selected under Settings. Use **Open Mods** to open it and **Refresh** after dropping in or removing packages. The counts show installed, enabled, disabled and on-demand or stored packages. Files discovered in Mods start disabled for game sessions.

- **Vehicles** imports .gwsvehicle packages. Enable the vehicles you want and choose **Launch game**. They appear in the Machine Dealer in the shared 0.1.4.8 runtime. The launcher keeps the separate vehicle save profile and the original game files.
- **Maps** imports .groundwork-simulator-map packages. Enable the maps and choose **Launch map game**. Choose the map in the launcher to open it on the 0.1.4.8 Steam build. Each map and placement selection has a local save. The optional 0.1.4.7 legacy menu can still open older map saves.
- **Scripts / Tools** stores local tool and script files. **Run tool** and **Run script** open standalone EXE, CMD, BAT and PowerShell files on demand. Other files can be located from **Show package**.
- **Items**, **Production Facilities** and **Prefabs** can be enabled when the package contains map placements. Import the three examples from **Packages → World placements**, select a world category and choose **Launch map game**. Select **MAIN MAP v2** with the enabled placements in the launcher. The examples add a wash table, working stock mobile trommel and site cabin by the starting area.
- **Settings** saves game paths, the shared vehicle save slot, window size and safe mode. The latest map and vehicle sessions both target Steam 0.1.4.8.

A .gwsmod archive can carry manifest.json at its root with format groundwork-mod, version 1, mod_id, name and category. Use the category's exact label. The launcher stores the archive intact. For in-game placements, add target_map with the map slug and placements with a list of asset_id, position, optional label and optional heading in radians. Each position is [X, Y, Z] in map metres. Prefabs also accept scale. The example target main-map-v2 is already available in the map runtime. For any other target, enable its map package in Maps.

The supported prototypes are gold-table for Items, mobile-trommel and small-conveyor for Production Facilities, and stock prop IDs found in the supplied base map for Prefabs. The placement adapter uses stock meshes and gameplay behaviour. Existing worlds retain their original placements.

Groundwork Mod Launcher.exe includes the vehicle runtime builder. You can move the launcher EXE to another folder and open it there. No Python installation is required.

Map selector source and compatibility notes are available from [SetAName’s Groundwork Simulator mods page](https://groundworksimulatorwiki.com/mods/). Official mod support and Map Studio are listed on the [developer roadmap](https://groundworksimulator.com/).
