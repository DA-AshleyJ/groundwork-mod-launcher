# Mod author guide

Use the [Groundwork Mod Standard v1](docs/MOD-STANDARD.md) to choose the controls, package identity and in-game checks for your mod. The [player guides](docs/mods/README.md) show a first job for each catalogue item.

## Mod studio preview

Open **Mods → Mod studio**. Drop one GLB, unsealed vehicle ZIP, .gwsvehicle or .gwsdraft onto the source page. If a single unsealed vehicle ZIP with a .gwsvehicle extension fails to import, the editor opens for repair. Keep the original file. Export always creates a new file.

1. Review folder, filename and artwork repairs. A failed payload hash needs a clean source.
2. Set a stable mod ID and library name. Fill in both shop fields and choose a PNG for a local WL-19 loader. The preview fits larger images within 1024 × 1024.
3. Click a visible part to select its row, or select a row to highlight the mesh. Drag to orbit, right-drag to pan and scroll to zoom. Use **Isolate** to inspect a selected mesh and **Fit** to centre it. **Expand** keeps your selection. Choose solid, wireframe, combined or point display, a camera preset and a background. Meshes above the 8 MB preview budget fall back to sampled points.

   Choose **Model nodes → Auto-match nodes**. Confirm the front axis. Matching uses the transformed mesh positions and sizes, with rules for paired wheels, the 14-part WL-19 starter and the lighting tower rig. Click a row to highlight the mesh. Tick the suggestions you want and choose **Apply selected**. **Undo match** restores the most recent batch while keeping later manual changes. Already assigned names stay in place.

   For other layouts, choose **Use reference** and open a correctly named GLB or unsealed vehicle package for the same vehicle type. Check both front axes. Studio compares the relative positions and sizes of mesh nodes. Empty pivots, ambiguous matches and unmatched parts need manual review. The axis selectors only change matching. They do not rotate the exported model. Edit names in the right column as needed. WL-19 needs 14 separate root meshes. The builder orders them.
4. Leave a stock rig blank. For TT-64, start from the installed rig and fit its measurements to your model. DR-64 needs an authored crane JSON rig. A node rename updates unambiguous required and optional RON node references. Check the remaining bindings manually.
5. Run checks, export a package or build and import into the library. Save a draft to resume unfinished work. Drafts cannot be installed.

On Steam 0.1.4.10 a local WL-19 shares the Dunfell Q19 slot. Select the Q19 or one local WL-19 in a profile. Keep your own mod ID for local testing. This shared slot does not reserve a release ID. The Q52 has its own dealer entry. Other vehicles need their existing runtime and dealer binding. The preview supports customised titles, descriptions and artwork. Price and physics follow the native vehicle. Older launchers cannot read packages with the new listing field.

The stock low-loader replacement needs the standard six wheel nodes, ramp, panels, foot and gooseneck. A different trailer layout can be inspected and saved as a draft. Standalone trailer delivery, hitch behaviour and equipment controls still need an adapter. Check purchases, controls and save reload in a disposable profile before distributing a vehicle.

## 3D map editor preview

Open **Mod studio → Map editor** and select **New**. Choose a name, width and length (64–1024 m per side), a flat site, rolling hills, valley or terraced quarry, a starting surface, height range and seed. The seed repeats the same landscape with the same settings. The player and pickup start on a level pad. **Main map** reads the installed campaign. **Open map** reads an existing Groundwork map. The editor reads its asset list from the selected Steam game folder.

- Right-drag to orbit, middle-drag or Shift + right-drag to pan and scroll to zoom. **F** fits the map. **V** switches between 3D and plan views.
- Pick a stock asset and click the terrain to place it. **R** turns it 15°. **Esc** returns to selection. Drag an object to move it or type its values and press **Apply**. Y is an offset from the ground. Models are approximate. Check clearance and collisions in the game.
- **Raise**, **Lower** and **Level** sculpt the ground. Level takes its height from the start of the stroke. **Paint** uses the surface selector on the left. All four tools skip protected terrain. Use **Ctrl+Z** and **Ctrl+Y** to undo and redo.
- **Export map** saves all changes as a separate validated map. Give it a unique ID and filename. **Open placement pack** adds a compatible pack to the current map. To create a pack for a new map, export and reopen that map first, then add objects. **Placement pack** exports one category of additions for the open map. Terrain changes and moves require a full map export.

Test the result with a disposable save. Validation checks the files and cannot establish gameplay compatibility.

## Vehicle export checks

Run **Match nodes** before packing. It checks named parts and material UV references. For each textured primitive, export the UV set referenced by each texture. For example, `texCoord: 0` needs `TEXCOORD_0`. A value of `-1` is invalid. Choose the correct UV map in the exporter or disconnect the unused texture. Do not assign channel zero to a mesh without UVs. Validate the final GLB with the Khronos glTF Validator.

A `stock-*` runtime normally swaps a model on the existing machine. A new dealer offer needs a reserved ID, model route, thumbnail, ownership mapping and persistent spawn identity. Check the package details in the launcher before playing.

The Steam 0.1.4.10 adapter recognises the **Fellward F06** package ID `johndeere50g` with runtime `stock-ex-20c` and a PNG thumbnail. It adds offer 7 using native kind 13. The original EX-20C stays available. The compatibility fit runs only for the known original model digest and leaves the archive untouched. Other exports must already fit the rig. Keep your own project's ID.

For the original F06 export the launcher fits the ten moving and fixed groups, builds 48 independent shoes on each track, removes the baked arm cylinders and sets the native cylinders' pin positions. EX-20C moving meshes bind 0.2 m above the physical pivot coordinates. The F06 uses a separate slew motor profile and four measured tooth contacts. The game rotates the cutting edge with the coupler, bucket, stick, boom and cab.

For new ports, test a purchased machine in a separate save alongside its stock counterpart.
- In digging mode, slew in both directions. The cab and boom should turn together while the tracks and blade stay still.
- Check forward travel, reverse and turning. Each belt needs separate connected shoes after coincident vertices are welded. One continuous strip can pass a visual inspection and still fail to animate.
- Measure the tooth tips relative to the bucket pin in the same coordinate system as the contact points. Test the open, mid-curl and closed positions. Lower onto undisturbed soil and check the guide, first disturbance and bucket fill. A matching guide alone does not prove material transfer.
- Save and reopen with the cab turned. Confirm both dealer entries and check that the stock machine still behaves normally.

```powershell
python tools/modkit.py inspect-vehicle --runtime stock-ex-20c model.glb
python tools/modkit.py check johndeere50g.gwsvehicle
python tools/modkit.py check-vehicle-ids --game-version 0.1.4.10 johndeere50g.gwsvehicle
```


[Download and import a starter package for any category](README.md#download-starter-packages).

Start by importing the unedited starter for your category and testing it in a disposable save. That gives you a working example to compare against when you change the model, terrain or placements.

- **Build a driveable loader for Steam 0.1.4.8** → [export the WL-19 mesh parts](#model-export), then [validate and buy it in-game](#validate-a-vehicle-from-the-command-line).
- **Build a terrain or a new worksite** → [start from a complete map export](#maps), then [test the terrain and player spawn](#check-a-custom-map-in-game).
- **Place assets that already exist in the game** → [build a placement package](#items-production-facilities-and-prefabs), then select it on its target map.
- **Build or run a stand-alone utility** → [package a script or tool](#scripts--tools).

## Contents

- [Build and import in the launcher](#build-and-import-in-the-launcher)
- [Developer tools](#developer-tools)
  - [Convert source assets](#convert-source-assets)
  - [Convert spreadsheet placements](#convert-spreadsheet-placements)
  - [Run the dealer tests](#run-the-dealer-tests)
- [File formats at a glance](#file-formats-at-a-glance)
- [Vehicles](#vehicles)
  - [Vehicle archive layout](#archive-layout)
  - [Model export](#model-export)
  - [Package an authored rig](#package-an-authored-rig)
  - [Reserve and check shop IDs](#reserve-and-check-shop-ids)
  - [Native package dependency example](#native-package-dependency-example)
- [Maps](#maps)
  - [Map archive layout](#archive-layout-1)
- [Items, Production Facilities and Prefabs](#items-production-facilities-and-prefabs)
  - [Complete package example](#complete-package-example)
  - [Prepare your own static prop](#prepare-your-own-static-prop)
- [Scripts / Tools](#scripts--tools)
- [Author and validate a release](#author-and-validate-a-release)
  - [Validate a vehicle from the command line](#validate-a-vehicle-from-the-command-line)
  - [Check a custom map in-game](#check-a-custom-map-in-game)

## Build and import in the launcher

Open **Build mod…**. Choose the source type, browse to your file or folder, and click **Build and import**. The launcher checks the source, builds the package and adds it to your Mods library. New game mods start enabled. An update with the same ID keeps its previous enabled state. The source stays in your project folder.

![Mods library after building Loader Workshop, Starter Worksite and Starter Trommel. The Status column shows that all three are enabled.](docs/guide-images/developer-installed-mods.png)

**Choose what you are building**

- **Vehicle model (GLB)** → choose a GLB and select its **Vehicle type**. For a Steam 0.1.4.10 stock rig, use **Match nodes** to review suggested assignments or **Explore 3D** to find a mesh visually. The builder applies confirmed names to the packaged copy. The legacy Steam 0.1.4.8 WL-19 profile uses the [14 mesh roots](#model-export).
- **Map export folder** → choose the folder that directly contains `manifest.json`, `project.json` and the terrain files. The builder recalculates the export content hash. If you already have a complete `.groundwork-simulator-map` archive, import it directly.
- **Placement or tool manifest (JSON)** → choose your [placement manifest](#complete-package-example) for an item, facility or prefab, or a Scripts / Tools manifest. To run a stand-alone script, use **Install from file** under **Scripts / Tools**.

After a successful build, use **Show file** on the library row to locate the distributable package. Share the package you tested. Players import it from **Mods** and pick the worksite, enabled packages and save slot in **Play**. The Windows launcher carries the runtime builder, so players can use its normal workflow without installing Python.

Keep the manifest ID stable when updating a published mod. Allocate a separate dealer identity for a new vehicle and test it alongside the stock model in a separate save slot. Check purchase, save and reload with the same enabled packages. Use **Your saves → Use existing save…** to copy a compatible existing slot when adding a vehicle mod.

Distribute the validated mod package on its own, or use `package-windows.ps1` after `build.ps1` to ship one archive with the native launcher and the same importable packages. Pass `-Package` with the files to include and `-Output` with the Windows ZIP path. The script validates each package with the bundled builder and writes a SHA-256 checksum.

The Windows launcher bundles the packer. Check the [game build and vehicle runtime prerequisites](README.md#build-a-vehicle-mod) before playtesting. The CLI examples below cover batch builds and optional payloads such as audio and dealer artwork.

For a first build, download the [Starter Trommel manifest](examples/Starter%20Trommel.manifest.json?raw=1). Pick **Placement or tool manifest (JSON)**, select the file and build it. Then choose **MAIN MAP v2** under **Play** and check **Starter Trommel** under **Session mods**.

## Developer tools

Run these examples from the repository root with the current 64-bit [Python 3.14 maintenance release](https://www.python.org/downloads/windows/). Install the pinned [developer requirements](tools/requirements-dev.txt) in your project environment for encrypted packages, image conversion, example generation and dealer tests. Plain package authoring uses the standard library. Omit `-o` to check inputs without writing an archive.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tools/requirements-dev.txt
```

Activate the project environment or replace `python` in the examples with `.\.venv\Scripts\python.exe`.

```powershell
python tools/modkit.py requirements vehicle
python tools/modkit.py pack-vehicle loader.glb --normalise --name "My Loader" --id my-loader --thumbnail thumbnail.png --audio audio -o my-loader.gwsvehicle
python tools/modkit.py pack-map map-export-folder -o my-quarry.groundwork-simulator-map
python tools/modkit.py pack-mod manifest.json -o my-placements.gwsmod
python tools/modkit.py check my-loader.gwsvehicle my-quarry.groundwork-simulator-map my-placements.gwsmod
```

Build a tool archive with a Scripts / Tools manifest and repeat `--file` for each payload. The launcher stores the archive. Import runnable scripts directly to launch them. Use `requirements map`, `requirements placement` or `requirements tool` to see the other input checklists.

The map command accepts a valid ZIP export or an extracted export folder. It preserves the ZIP bytes when copying an archive. For a folder, it checks every declared file and the terrain layer sizes, then hashes the assembled package in archive order. Keep a full map export as your starting point. When making a new map from a template, update its identity in both JSON files.

### Convert source assets

Use [Blender 5.2](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html) for BLEND, FBX, OBJ or glTF input. Prepare the 14 named mesh roots with their intended pivots first. The converter embeds the model and orders the nodes for WL-19. GLB input can be normalised without Blender. The WL-19 supplies the physical joints and controls in-game.

```powershell
python tools/convert_assets.py model loader.blend loader.glb --blender "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
python tools/convert_assets.py model loader-export.glb loader.glb
```

The developer requirements include Pillow for thumbnails and greyscale heightmaps. Use FFmpeg on PATH, or pass its location with `--ffmpeg`, for local recordings such as MP3, FLAC, OGG and WAV. The audio converter writes mono PCM16 at 48 kHz under a supported clip name. Create the output directory before converting.

```powershell
python tools/convert_assets.py thumbnail preview.jpg thumbnail.png
python tools/convert_assets.py audio hydraulic-recording.flac audio/Hydraulic_lift.wav
python tools/convert_assets.py height terrain.png base-height.f32 --points-x 129 --points-z 129 --minimum -4 --maximum 32
```

Height input must match the map's point grid. Use 8-bit or 16-bit greyscale and give the elevations for black and white in metres. The converter writes little-endian floats in image row order. Use `--flip-z` to reverse the rows. Place the result into the matching layer of an extracted export. To start both base and runtime terrain at the same elevation, copy the result to both height entries before repacking.

### Convert spreadsheet placements

Export UTF-8 CSV from your spreadsheet with `asset_id,x,y,z` as the header. Optional columns are `label`, `heading` in radians, and `scale` for Prefabs.

```csv
asset_id,x,y,z,label
village-house,12,0,18,Site cabin
```

```powershell
python tools/modkit.py pack-placements cabins.csv --category Prefabs --target main-map-v2 --id site-cabins --name "Site Cabins" -o site-cabins.gwsmod
```

The checker validates package structure and checksums. Confirm prefab availability, map coordinates, model pivots and gameplay in the target map and runtime.

### Run the dealer tests

After the launcher prepares a full Steam 0.1.4.10 fleet runtime, run the local machine, X54 and trailer tests against that prepared executable. The developer requirements include Unicorn, which runs these checks without opening a game or save.

```powershell
$env:PYTHONPATH = "$PWD;$PWD\Vehicle Mod Loader;$PWD\Vehicle Mod Loader\Steam01410"
$runtime = 'C:\Groundwork\Fleet Test\Groundwork Shared Vehicle Mods.exe'
python 'Vehicle Mod Loader/Steam01410/tests/verify_dealer_01410.py' $runtime --previews
python 'Vehicle Mod Loader/Steam01410/tests/verify_dealer_01410.py' $runtime --ec530el-only
python 'Vehicle Mod Loader/Steam01410/tests/verify_dealer_01410.py' $runtime --q52
python 'Vehicle Mod Loader/Steam01410/tests/verify_dealer_01410.py' $runtime --trailers-only
```

## File formats at a glance

![Contents of the real Starter Loader, Starter Worksite and Starter Trommel archives. The vehicle has a manifest, model and thumbnail. The map has a manifest, project and terrain folder. The placement pack has a manifest.](docs/guide-images/starter-archives.svg)

Open the starter archive in a ZIP reader and compare the first level with the diagram. Place `manifest.json` directly inside the archive. An extra project folder around the files will cause import to fail.

| Category | Import format | Required contents |
| --- | --- | --- |
| Vehicles | `.gwsvehicle` ZIP | Root `manifest.json` and `model.glb`, rig for supported custom-rig adapters, optional `thumbnail.png` and named `audio/*.wav` |
| Maps | `.groundwork-simulator-map` ZIP export | Root `manifest.json`, root `project.json`, terrain binaries and other entries from the export |
| Items | `.gwsmod` ZIP | Root `manifest.json` with `category` set to `Items` and item placements |
| Production Facilities | `.gwsmod` ZIP | Root `manifest.json` with `category` set to `Production Facilities` and facility placements |
| Prefabs | `.gwsmod` ZIP | Root `manifest.json` with `category` set to `Prefabs` and prop placements |
| Scripts / Tools | Standalone `.exe`, `.cmd`, `.bat` or `.ps1` | Import the runnable file directly. A `.gwsmod` archive is supported for storage. |

Use the final extension shown above and keep `manifest.json` directly inside the archive. Write manifests as UTF-8 JSON. Archive entry names use forward slashes and the exact spelling shown here.

## Vehicles

Import a `.gwsvehicle` ZIP with `manifest.json`, `model.glb` and any rig required by its adapter at the archive root. Use a unique, stable `mod_id` of 1–64 lower-case letters, digits, hyphens or underscores, starting with a letter or digit. The name shown in the dealer comes from `name`. The package writer generates the version 1 manifest and the size and SHA-256 records for every payload.

### Archive layout

```text
my-loader.gwsvehicle
├── manifest.json
├── model.glb
├── thumbnail.png                   optional
└── audio/                          optional
    ├── Engine_low_exterior.wav
    └── Hydraulic_lift.wav
```

A stock-rig loader archive with no optional payloads contains two files. Its manifest has these fields:

```json
{
  "format": "groundwork-vehicle",
  "version": 1,
  "name": "My Loader",
  "mod_id": "my-loader",
  "runtime": "wl19",
  "model": {
    "path": "model.glb",
    "size": 0,
    "sha256": "<SHA-256 of model.glb>"
  },
  "audio": {}
}
```

The size and hash above are placeholders. The packer fills them with the byte count and a 64-character lower-case hex digest. Each optional clip adds an `audio` entry keyed by its exact WAV filename. Its record has the same `path`, `size` and `sha256` fields. Use RIFF/WAVE mono PCM16 at 48 kHz, up to 8 MiB per clip and 32 MiB total. Keep textures inside the GLB as embedded PNG, JPEG, KTX2 or WebP. The package accepts ZIP stored or deflated entries and a fixed set of filenames. Keep Blender and FBX source files alongside your authoring project.

### Model export

![Build mod dialog with Vehicle model (GLB) selected, showing the source, display name, stable ID and Build and import button.](docs/guide-images/developer-build-vehicle.png)

The shared 0.1.4.8 runtime uses WL-19 geometry and joint bindings. Export a binary glTF 2.0 file with exactly these 14 nodes, in this exact order in both the glTF node array and default scene:

![WL-19 node order in two rows. All 14 nodes are at the same level.](docs/guide-images/wl19-node-order.svg)

```text
wheel_4, door, wheel_2, front, a2, p2, p1, a1, h2, h3, wheel_1, body, ground, wheel_3
```

![Colour-coded render of the actual Starter Loader. Callouts identify the bucket a2, lift arms a1, cab door door, rear chassis body, wheel_1 to wheel_4 and front chassis front.](docs/guide-images/starter-vehicle-parts.png)

To inspect this geometry yourself, extract `model.glb` from [Starter Loader](examples/starters/starter-loader.gwsvehicle?raw=1). In Blender, choose **File → Import → glTF 2.0** and select it. Click a mesh name in the Outliner to see which part it controls.

Each node must be a root with its own triangle mesh and no children. Keep the four wheel centres and the origins for the door, articulation, boom, bucket and rams aligned with the corresponding WL-19 joints. The packer validates structure and naming. Check joint positions, articulation and the full lift, curl and dump range in the game. Embed the single binary buffer and all textures. The GLB limit is 128 MiB.

In Blender's Outliner, check that the required meshes are siblings. If a wheel or hydraulic part sits underneath an armature, empty or another mesh, resolve the hierarchy before export and preserve the part's transform and alignment. Check the exported GLB and run the packer even if the model looks right in the viewport. The converter orders the roots for the runtime.

![Build mod displaying the error Expected a binary glTF 2.0 file for an incomplete source. The dialog remains open so the author can choose a corrected export.](docs/guide-images/developer-model-error.png)

For that error, export **glTF Binary (.glb)** in Blender and select the new file. If the builder lists missing or duplicate nodes, match the reported names to the [order diagram above](#model-export), fix the Outliner hierarchy or naming and export again.

The source packer is [`pack_vehicle`](Vehicle%20Mod%20Loader/vehicle_package.py) in `Vehicle Mod Loader/vehicle_package.py`. From the repo root, start Python with the module directory on the import path:

```powershell
$env:PYTHONPATH = (Resolve-Path './Vehicle Mod Loader').Path
python -c "from vehicle_package import pack_vehicle; pack_vehicle('my-loader.gwsvehicle', 'My Loader', 'my-loader.glb', mod_id='my-loader')"
```

Use the `wl19` runtime profile for a new loader. Optional WAV files go under `audio/` in the archive. Pass the source directory as `audio_dir` to the packer. Recognised names include `Engine_low_exterior.wav`, `Engine_load_exterior.wav`, `Engine_accel_exterior.wav`, `Bucket_entry.wav`, `Hydraulic_pressure.wav` and `Hydraulic_lift.wav`. See `AUDIO_TARGETS` for the full list. The shared dealer uses the GLB, name and optional thumbnail. To supply dealer art, add a root `thumbnail.png` with an optional `thumbnail` manifest record using `path`, `size` and `sha256`. Use a PNG up to 1024 × 1024 px and 2,000,000 bytes. Pass `thumbnail_path` to the packer. A package with this field requires the current launcher. The Dunfell can fall back to its local dealer image. The shared builder has no general per-mod audio or dashboard binding.

Import the archive, enable it and choose **Play solo**. The shared builder accepts up to ten distinct mod IDs in one session, including at most nine loaders without reserved slots and gives them separate dealer offers. Keep the same enabled set when reopening a shared save. If you change the set, test in a separate save first.

That general-purpose loader workflow is for Steam 0.1.4.8. Steam 0.1.4.10 uses the specific vehicle adapters and reserved IDs in the current fleet. A new vehicle ID needs a runtime adapter and a dealer entry before it can spawn on 0.1.4.10.

### Package an authored rig

Keep the rig with its model and dealer artwork inside the distributable archive. Export the model with embedded textures and separate moving meshes. Measure the pivots, cylinder pins, attachment points and contact geometry in the model's coordinate system. The runtime adapter defines which measurements it consumes and which mesh names it expects.

For `.gwsvehicle`, the packer accepts these `--runtime` values.

- `wl19` is the default stock loader rig. `volvo-full-dash` is the existing Dunfell loader profile. Both use the WL-19 mesh layout and omit `--rig`.
- `tt64-tractor` requires `--rig` and packages the source as `tractor.rig.ron`. The Steam 0.1.4.10 fleet uses this profile for Rookden R48 6x4.
- `ex76-excavator` accepts `volvo-ec530el` and `volvo-ec950el`. The X54 uses its existing bindings and omits `--rig`. The X96 requires `--rig` and packages it as `excavator.rig.json`.

Build from the repository root. Use `--normalise` for WL-19 parts only. Give `-o` or `--output` a new archive path, or omit it to validate the inputs.

```powershell
python tools/modkit.py pack-vehicle ec950el.glb --name "Dunfell X96" --id volvo-ec950el --runtime ex76-excavator --rig excavator.rig.json --thumbnail ec950el.png -o volvo-ec950el.gwsvehicle
python tools/modkit.py pack-vehicle scania.glb --name "Rookden R48 6x4" --id scania-xt-6x4 --runtime tt64-tractor --rig tractor.rig.ron --thumbnail scania.png -o scania-xt-6x4.gwsvehicle
python tools/modkit.py check volvo-ec950el.gwsvehicle scania-xt-6x4.gwsvehicle
```

The bundled **Vehicle Runtime Builder.exe** accepts the same commands after `--author`. The vehicle packer writes the rig at the archive root and records its path, size and SHA-256 in the manifest's `rig` entry. The X96 uses version `1` JSON with the same `id` as its manifest and coordinates in glTF metres. [Excavator rig fields](Vehicle%20Mod%20Loader/excavator_rig.py) · [Steam runtime binding](Vehicle%20Mod%20Loader/Steam01410/ec950_rig_01410.py)

The Tarwick and UK Aggregate Tipper use their native `.gwsmod` builders. Start from the checked base release each command expects and register the finished archive in its release checker before distribution.

```powershell
$env:PYTHONPATH = (Get-Location).Path
python 'Vehicle Mod Loader/vehicle_man.py' pack-hook-rig man-with-drawbar.gwsmod hook-motion.bin man-hooklift.gwsmod
python 'Vehicle Mod Loader/vehicle_tipper.py' pack-rig uk-tipper-base.gwsmod tipper.rig.json uk-aggregate-tipper.gwsmod
```

The Tarwick embeds `carrier/hook-motion.bin`. Older approved Tarwick packages use the builder's bundled hook motion. The UK Aggregate Tipper embeds `tipper.rig.json`. Older approved tipper packages use the adapter's built-in cargo and hoist calibration. These defaults keep earlier releases importable.

Import the finished archive and test with a disposable save. Check dealer name and artwork, purchase and delivery, then drive and steer both ways. For an excavator also test slew in both directions and full curl and dump, watch the pins and rams from cab and exterior views, and save and reopen the slot with the same package enabled.

### Reserve and check shop IDs

Pick a permanent manifest `mod_id` and reserve a runtime shop ID that is unique within its dealer category. Keep the ID across releases and loadouts so saved equipment and multiplayer purchases resolve to the same model.

On Steam 0.1.4.10, the machine dealer reserves Tarwick Hooklift `2`, Dunfell X54 `3`, Dunfell X96 `4`, Cragmere C54 `5`, Fellward F06 `7`, Dunfell W14 `8`, Dunfell Q52 `12`, Rookden R48 6x4 `24` and Dunfell Q19 `28`. The [trailer and equipment dealer](docs/TRAILERS.md) reserves Redmere Low Loader `246`, Tarwick Bolster Bed `248`, Mesh Cage `249`, Dropside `250`, Drawbar `251`, Tarwick Hooklift Flatbed Body `252`, Tarwick Hooklift Tipper Body `253` and UK Aggregate Tipper `254`. Maps, Groundwork PTO and Control Dial use package IDs and have no shop entries. The dealer and checker share the [ID registry](runtime/vehicle_dealer_ids.py).

With the full catalogue vehicle set and Groundwork PTO in one folder, run the command below from the repository root. Use your own path for `$fleet`. The report gives the fixed shop IDs and SHA-256 hashes of the supplied archives. The checker verifies the relevant package and dependency data. For an encrypted package, use the matching release key in `%LOCALAPPDATA%\GroundworkLauncher\Package Keys` or use the release's bundled builder via `--author check-vehicle-ids`.

```powershell
$fleet = 'C:\Groundwork\Fleet Packages'
$catalogue = Get-Content -LiteralPath '.\downloads\mod-catalogue.json' -Raw | ConvertFrom-Json
$vehicles = @($catalogue.packages | Where-Object { $_.category -eq 'Vehicles' })
$required = @($vehicles | ForEach-Object { $_.requires })
$files = @($catalogue.packages | Where-Object {
    $_.category -eq 'Vehicles' -or $_.id -in $required
} | ForEach-Object { Join-Path -Path $fleet -ChildPath $_.file })
python tools/modkit.py check-vehicle-ids --game-version 0.1.4.10 @files
```

The example reads the repository catalogue. Include a new vehicle and its dependencies in your candidate catalogue before running it. Check that the report lists every expected package.

For Steam 0.1.4.10 co-op, compare the launcher **Online co-op** setup codes with the same worksite and packages enabled. Then test purchases, delivery and controls with a second player on a disposable host save. See the [co-op guide](docs/INSTALLING-MODS.md#play-online).

On Steam 0.1.4.8, the [legacy release registry](runtime/vehicle_dealer_ids.py) reserves Dunfell Q19 at loader ID `28` and UK Aggregate Tipper at shop variant `254` (`0xFE`). Check those legacy packages and their exact archive hashes with the following command.

```powershell
python tools/modkit.py check-vehicle-ids --game-version 0.1.4.8 Volvo-L120H.gwsvehicle uk-aggregate-tipper.gwsmod groundwork-pto.gwsmod
```

The 0.1.4.8 runtime allocates published IDs first and excludes those slots from local loader allocation, even when the published loader is absent. The legacy release check rejects unregistered loaders. Local loadouts whose IDs differ from the old allocator get a separate save profile. Use the earlier launcher build to open a save that used that old layout.

### Native package dependency example

The UK Aggregate Tipper uses platform trailer physics. Its `.gwsmod` manifest declares `runtime_role: "aggregate-tipper"` and `requires: ["groundwork-pto"]`. The Tarwick Hooklift uses `runtime_role: "man-hooklift"` for its separate native adapter. The launcher's GitHub catalogue installs Groundwork PTO alongside either mod. When both vehicles share a Steam 0.1.4.10 session, the runtime builder stages one Groundwork PTO library. The [package reader](Vehicle%20Mod%20Loader/vehicle_tipper.py) checks the manifest, files and hashes for supported native packages.

#### PTO profiles

A native adapter owns input routing, the physical attachment check and the actions it can execute. The PTO library reads the active adapter and displays its available controls. A profile controls captions and settings for an existing adapter.

- Use [Hooklift PTO.ini](Vehicle%20Mod%20Loader/NativePTO/Hooklift%20PTO.ini) for the Tarwick. Both `[Platforms]` and `[BodyCapabilities]` use the native body spawn ID as their key. Capability bits are `1` for tipping, `2` for a tailgate and `4` for cargo securement. The Tarwick tipper supports `3` and the flatbed supports `4`. The profile can narrow those capabilities, and they are shown on a seated body. While a body is in transit, the panel keeps the arm controls. It exposes release when the native adapter reports the body fully lowered.
- `[Controls]` holds the Tarwick captions and the corresponding keyboard action IDs. `ConnectAction` and `CargoAction` look up the active save profile's keyboard assignments. Use the IDs the native adapter already routes. The **Equipment → PTO ON/OFF** selections and held left stick come from the native Control Dial adapter.
- Use [Tipper PTO.ini](Vehicle%20Mod%20Loader/NativePTO/Tipper%20PTO.ini) for the UK trailer. `[Keys]` configures the supported actions on the hitched TT-66. `[Panel]` controls placement and layout. Each adapter's `[Engine]` accepts raise, hold and lower RPM targets from 600 to 1,800. Relaunch to apply profile changes.

To add a supported native vehicle or body, implement its adapter and provide a profile with matching IDs and actions. Keep the selected control group separate from its mapped keys or axes so a group can later be replaced without carrying buffered movement to the next vehicle.

## Maps

![Build mod dialog with Map export folder selected and Starter Worksite Export in the Source field. The manifest supplies the name and slug.](docs/guide-images/developer-build-map.png)

### Archive layout

```text
my-map.groundwork-simulator-map
├── manifest.json
├── project.json
├── terrain/
│   ├── base-height.f32
│   ├── base-surface.u8
│   ├── runtime-height.f32
│   ├── runtime-surface.u8
│   └── …                           keep all layers from the export
└── thumbnail.webp                  when supplied by the export
```

This is an export layout from `main-map-v2`. Terrain layers use binary `.f32` or `.u8` entries. The exporter defines the full entry list and writes the root `manifest.json`, including `entries`, `counts` and `contentHash`. The placement adapter reads `entities` and `spawns` from `project.json` and `originX`, `originZ`, `widthM` and `lengthM` from manifest `dimensions`.

Import an exported `.groundwork-simulator-map` archive. Its root `manifest.json` must have `format` set to `groundwork-simulator-map`, numeric `formatVersion` set to `1`, a display `name` and a unique `slug`. Keep the export's project data, terrain entries and content hash intact. To target the map with a placement package, the map also needs its normal `project.json` entity lists and manifest dimensions. In **Play**, select the imported map from **Map**, choose an empty slot and click **Play solo**. The optional legacy map menu uses **New Game**.

## Items, Production Facilities and Prefabs

Each uses a `.gwsmod` ZIP with a root `manifest.json`. Use the exact category label below. Include `format: "groundwork-mod"`, numeric `version: 1`, a stable unique `mod_id`, `name`, `target_map` and `placements`. Set `target_map` to the map's exact slug. The stock target is `main-map-v2`. Enable other targets under **Maps**.

![The Starter Trommel manifest targets main-map-v2 and places mobile-trommel at minus 208, zero, 54 metres. In Play, choose MAIN MAP v2, tick Starter Trommel and use an empty slot.](docs/guide-images/placement-workflow.svg)

Use the slug from the map manifest in `target_map`. Use the map's display name in the launcher's **Map** selector. If a package appears in **Mods** but is missing from **Session mods**, check its target slug against the selected map.

### Complete package example

![Build mod dialog with Placement or tool manifest selected and Starter Trommel.manifest.json as source.](docs/guide-images/developer-build-placement.png)

```text
starter-trommel.gwsmod
└── manifest.json
```

```json
{
  "format": "groundwork-mod",
  "version": 1,
  "mod_id": "starter-trommel",
  "name": "Starter Trommel",
  "category": "Production Facilities",
  "target_map": "main-map-v2",
  "placements": [
    {
      "asset_id": "mobile-trommel",
      "position": [-208, 0, 54],
      "label": "Starter Trommel"
    }
  ]
}
```

For the other world categories, use their matching sample manifests below. Select the JSON file in **Build mod…**, or build a package from the repository root:

```powershell
python tools/modkit.py pack-mod "examples/Starter Trommel.manifest.json" -o starter-trommel.gwsmod
```

Use a fresh output filename for each build. Keep `mod_id` stable across updates. IDs and target slugs use 1–64 lower-case letters, digits, underscores or hyphens, starting with a letter or digit. Positions are world coordinates. The adapter validates X and Z against the map footprint.

Include 1–512 placements. Each needs a stock `asset_id` and a numeric `position` array `[X, Y, Z]` in map metres, within the target map bounds. `label` and `heading` in radians are optional.

- **Items** accepts `gold-table` for the stock wash table. [Starter Wash Table example](examples/Starter%20Wash%20Table.manifest.json)
- **Production Facilities** accepts `mobile-trommel` and `small-conveyor` for stock working equipment. [Starter Trommel example](examples/Starter%20Trommel.manifest.json)
- **Prefabs** accepts stock prop `assetId` values present in the target map, such as `village-house` on `main-map-v2`. One package can place several props. Each can optionally specify a positive `scale` up to 8. [Starter Site Cabin example](examples/Starter%20Site%20Cabin.manifest.json)

In **Play**, choose the target map, tick the packages under **Session mods**, then launch into an empty slot. The adapter creates a new variant using stock meshes and behaviour. Custom models and production logic need a separate game runtime integration.

![Play on MAIN MAP v2 with Starter Trommel checked in Session mods and an empty save slot selected.](docs/guide-images/developer-placement-in-play.png)

### Prepare your own static prop

Use these steps to prepare an original mesh, such as a site office, fence or storage crate. The public launcher supports placement packages that refer to stock prefabs. Custom GLB prop import is a separate development workflow.

1. **Set the size and pivot in Blender.** Work at real-world size in metres. Centre the prop horizontally around its placement origin and put its base at ground level. Apply rotation and scale, and check the dimensions before exporting. For an office, use the bottom centre of the building footprint as the origin.
2. **Prepare the materials.** UV-unwrap the mesh and use image textures with Principled BSDF. Bake procedural materials to image textures before export. Check the surface from all sides and make sure the normals face outwards. [Blender glTF material and export guide](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html)
3. **Export one self-contained GLB.** Select the prop's visible meshes. Choose **File → Export → glTF 2.0**, set **Format** to **glTF Binary (.glb)** and enable **Selected Objects**. Import the exported file into a blank Blender scene to verify the scale, pivot and materials. The GLB should open on its own with all textures present. [Blender glTF export guide](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html)
4. **Check the collision footprint.** The importer derives a single solid box from the model bounds. Use solid props such as crates or sealed sheds. Doorways and cavities within that box are blocked.
5. **Keep a stable identity.** Give the prop a display name and choose a stable ID such as `my-quarry-office`. Keep the Blender project and exported GLB in your project folder. Reuse the ID when updating the model so existing placements can continue to refer to it.

#### Custom prop development workflow

These steps describe the custom-prop prototype. The public launcher exposes the [Quarry Site Office save-copy workflow](docs/INSTALLING-MODS.md#load-the-quarry-site-office-on-a-playthrough-copy).

1. In **Build mod…**, choose **Custom prop (GLB)** in the prototype build. Select your model and enter its name and stable ID. Use a static triangle mesh with embedded textures and no required glTF extensions. The maximum GLB size is 64 MiB. **Build and import** creates a `.gwsprop` package in the Prefabs library.
2. Create a `slot-02.placements.json` file beside the numbered checkpoint you want to copy. Match its slot number and use the worksite ID from the map manifest. Give each placement a unique 32-character lowercase hexadecimal ID. The `asset` value is the package ID. Set the position in world metres and the heading to an integer from 0 to 359 degrees. Groundwork samples the terrain height at the X and Z coordinates.
3. Select the prop in **Prefabs** and choose **Play on save copy…**. Select the checkpoint and the prepared Steam 0.1.4.10 fleet executable for that Playthrough. Save and reopen the copy with the same package to check that the object returns in the same place.

```json
{
  "version": 1,
  "map_id": "<worksite ID from the map manifest>",
  "placements": [
    {
      "id": "98765432112345678901234567891234",
      "asset": "my-quarry-office",
      "position": [-49, 0, 102],
      "heading_degrees": 0
    }
  ]
}
```

The prototype stages an isolated Steam 0.1.4.10 Playthrough save and loads the prop into the existing worksite. The public `--placement-copy` command takes a fleet executable and numbered checkpoint for the Quarry Site Office layout. Live placement through the in-game tool menu is still planned.

### Save-scoped placement design

Open **Placeables** from Groundwork's on-foot tool menu. A small, temporary list shows the items available from enabled mods for this worksite. Choose an item to close the list and equip the placement tool. Aim at the ground to see the preview, rotate it, then use the primary action to place it. Cancel clears the preview. Show an obstruction reason beside the preview when placement is blocked. Use Groundwork's bound inputs for the menu and primary action so the same flow works on keyboard and controller.

The native Building menu is the reference for supported items. The quarry office and custom prop adapters read a fixed JSON layout at worksite load. The quick menu still needs a live placement action before it can offer those props.

The package supplies a catalogue with stable asset IDs, names and placement settings. A versioned JSON file beside each save stores instance IDs, catalogue references, positions and headings. It belongs to that save and map ID. The launcher supplies the active catalogue and the sidecar path. Placement changes are committed after the game accepts them. On load, the runtime restores each instance once, with native items resolved by their native IDs and custom props rebuilt from the sidecar. Unavailable mods leave their records intact for a later session.

The Quarry Site Office test used the stock house and two barrels. Groundwork dropped all three when they were inserted only into the save's authored map snapshot. Loading the layout through the runtime adapter worked. All three returned with collision after saving and reopening the Steam 0.1.4.10 Playthrough copy, and the map archive hash matched before and after.

Before switching existing packages to the new path, verify that a player can place, rotate, move and remove the office in-game. A saved instance must reappear once at the same transform and have matching collision after reopening the copy. A removed instance must stay gone. Repeat with a native item and compare the map archive hash before and after. The existing package format continues to provide fixed layouts for map-variant sessions.

## Scripts / Tools

Select **Scripts / Tools** and import a standalone `.exe`, `.cmd`, `.bat` or `.ps1`. Use **Run tool** or **Run script** to start it manually. A `.gwsmod` with the `Scripts / Tools` category can be stored in the library. The archive has no automatic entry point. DLLs can be stored for reference. The launcher has no in-game script or DLL loading interface.

For a library-only tool archive, the same root manifest layout is used with these fields:

```json
{
  "format": "groundwork-mod",
  "version": 1,
  "mod_id": "my-tool",
  "name": "My Tool",
  "category": "Scripts / Tools"
}
```

## Author and validate a release

Run the [class test](docs/MOD-STANDARD.md#run-the-class-test) and [record the result](docs/MOD-STANDARD.md#record-the-result) for the exact build you intend to distribute.

1. Choose one category and start from the matching download. Use a ZIP reader to inspect unencrypted archives and keep their original extensions for import. Run `python tools/modkit.py check` on the finished packages, or pass `--author check` to the bundled builder.
2. Give your mod a new, stable ID. Change the display name freely, but preserve the ID and category for updates. For maps, use the same rule for `slug`.
3. Rebuild the archive with `manifest.json` directly at its root. Recompute payload checksums when you change a vehicle model, rig or thumbnail. Use the map export tool to regenerate map data.
4. Import into the launcher. Check the displayed name and category, then disable and enable the entry once. Restart the launcher and check that the setting persists. If distributing the file, repeat this with the file downloaded from the release.
5. Playtest with a compatible runtime in a separate save. For Steam 0.1.4.10 vehicle releases, verify the [dealer IDs and package hashes](#reserve-and-check-shop-ids). Check the archive downloaded from GitHub before publishing its catalogue entry. A successful import verifies the package contract. The game still needs to load the map or resolve the model and spawn the vehicle.

Use the earliest failing step to narrow down what to inspect:

- **The checker rejects the file.** Run the matching `requirements` command and inspect the archive root, manifest values and declared checksums.
- **The launcher accepts it but it is missing from the session.** Check the category, enabled state and **Session mods**. For placements, confirm the target slug.
- **The session opens but the result is wrong.** Check the vehicle in **Machine Dealer**, or visit the authored map spawn or placement coordinates. For a vehicle that appears but moves incorrectly, check its node alignment and motion in-game.

### Validate a vehicle from the command line

Run this from the repository root after building the helper:

```powershell
& '.\Vehicle Mod Loader\NativeLauncher\dist\Vehicle Runtime Builder.exe' --project (Get-Location).Path --validate '.\my-loader.gwsvehicle'
```

The validator reports package metadata on success. Treat model animation and joint placement as separate checks. Start in the Machine Dealer, confirm the artwork and vehicle name, then buy or hire the vehicle. Verify that the delivered model is yours, release the parking brake, drive and steer in both directions, and lift, curl and dump the bucket. Check the scene from the cab and exterior. Save and reload with the same enabled selection.

The WL-19 profile provides the physical rig, control limits and mount points. The names are runtime binding names. Each mesh should use the same coordinate system as the verified rig. The starter generator makes its nodes flat with geometry baked into the GLB coordinate frame. A GLB exported from Blender that nests its meshes under an armature or helper group needs to be restructured before packing.

### Check a custom map in-game

- Check that the manifest and project agree on the map name, slug, point grid and origin. The normal vertex layers use `pointsX × pointsZ` samples. A `.f32` vertex layer uses four little-endian bytes per sample. The version 1 `material-surface.u8` used by Starter Worksite is 16 byte layers of `cellsX × cellsZ` each.
- The map content hash is SHA-256 over the uncompressed bytes of each entry in archive order, excluding `manifest.json`. Preserve archive order or regenerate the hash after rebuilding the package.
- Select the map in **Play** and open an empty slot. Verify you can reach gameplay, see the authored terrain and move around the spawn. Save and confirm the save slot shows your map's name. Test any stock asset references against the target game build.
- After enabling placements, check the **Worksite Mods** variant in a new world. A layout in `project.json` establishes where the stock object spawns. Interact with facilities in-game to check the working area, access and clearance.

See [install steps and common errors](docs/INSTALLING-MODS.md) for the launcher workflow.
