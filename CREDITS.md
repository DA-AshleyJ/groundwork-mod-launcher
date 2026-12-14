# Credits

- **United Ore (Max)** created the original model for the [Fellward FW46X](docs/FW46X.md). See the [audio credits](docs/FW46X.md#audio-credits).

- **United Ore (Max)** created the original 3D model for the [Fellward FW30X](docs/FW30X.md). See the [recording credits and licences](docs/FW30X.md#audio-credits).

- Ashley and the project contributors developed the Groundwork Mod Launcher and its mod integrations. [Repository contributors](https://github.com/DA-AshleyJ/groundwork-mod-launcher/graphs/contributors)
- XYZ STUDIO developed and published Groundwork Simulator. [Groundwork Simulator on Steam](https://store.steampowered.com/app/5306540/Groundwork_Simulator/)
- SetAName created Menu Map Selector, which the launcher uses for the optional legacy map workflow. [Menu Map Selector v0.3.2](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/menu-map-selector-v0.3.2)
- Beckdale uses original terrain, placements, mission text and field artwork. The map references scenery and machinery supplied by Groundwork Simulator.
- Ashley authored Blackridge Quarry and High Fell Quarries v7. [Blackridge Quarry](https://github.com/DA-AshleyJ/groundwork-blackridge-quarry) · [High Fell Quarries v7](https://github.com/DA-AshleyJ/groundwork-high-fell-quarries)
- Dunfell Q52 model by United Ore (Max). Engine audio adapted from [exterior](https://www.youtube.com/watch?v=32cM87iigIE) and [cab](https://www.youtube.com/watch?v=ZR7Z3cELap4) recordings.
- Ashley supplied the Meshy-generated starting mesh for the Dunfell Q19. The mod repository credits the field recording and the bucket and hydraulic sound effects. [Dunfell Q19 credits](https://github.com/DA-AshleyJ/groundwork-volvo-l120h#credits)
- The Dunfell X54 and X96 models were ported from Farming Simulator 25 to Groundwork Simulator. Mod Network credits FS Miner and CYSG for the original v1.0.0.0 release. [Original Farming Simulator 25 mod](https://mod-network.com/en/fs25-mods/detail/104394/volvo-ec530el-amp-ec950el-v1000)
- The UK Aggregate Tipper and shared Groundwork PTO have their own project credits. [UK Aggregate Tipper credits](https://github.com/DA-AshleyJ/groundwork-uk-aggregate-tipper#credits) · [Groundwork PTO credits](https://github.com/DA-AshleyJ/groundwork-pto#credits)
- The Tarwick Hooklift carrier and bodies use authored Blender models. Ashley supplied reference images of hooklift systems. The hydraulic loop adapts a Mechanical Wave SFX recording from the Sonniss GameAudioGDC bundle. [Excavator Sounds](https://mechanicalwavesfx.com/products/excavator-sounds) · [Sonniss bundle licence](https://sonniss.com/gdc-bundle-license/)
- The Rookden R48 6x4 cockpit adapts the original truck cab assets by Erik isac and Agro Mods, used with permission. [Original Farming Simulator 22 mod](https://www.farming-simulator.com/mod.php?country=gb&lang=en&mod_id=290808)
- The Rookden R48 6x4 engine audio uses two recordings by Jase Drives South Australia, [Unique sounds of a Scania R770 V8, take off Zero to 99km/h](https://www.youtube.com/watch?v=qWKmaeYFO2E) and [Scania R770 V8, Drive up the South Eastern Freeway, 68 Tonne B double, ASMR Driver POV](https://www.youtube.com/watch?v=NFCaVLF-fGw). Both are licensed under [Creative Commons Attribution](https://creativecommons.org/licenses/by/4.0/). The [audio preparation tool](tools/prepare_scania_audio.py) trims, filters, levels, speed-corrects and crossfades the recordings into six loops.
- The Fellward F06 audio adapts three CC0 excavator recordings by Joseph Sardin at BigSoundBank. [Engine](https://bigsoundbank.com/excavator-engine-s2147.html) | [Operation](https://bigsoundbank.com/excavator-use-s2148.html) | [Rubber tracks](https://bigsoundbank.com/excavator-displacement-s2149.html)

## Redmere Low Loader

[Low Loader v1.0 by Dada](https://www.farming2015mods.com/farming-simulator-22-mods/fs-22-trailers/fs22-low-loader-v1-0/). The converted three-axle model and textures are included with permission confirmed by the project owner. The Groundwork adaptation adds a two-stage centre deck, side extensions, fitted wheels, lighting and steering controls.


## Dunfell cab audio

The tracked machines use the supplied [cab recording and processing notes](Vehicle%20Mod%20Loader/Steam01410/EC530EL/audio_assets/SOURCE.md). The [W14 mix](Vehicle%20Mod%20Loader/Steam01410/ewr_recordings/SOURCE.md) combines the project’s cab loops with Joseph Sardin’s CC0 excavator recordings. It approximates a wheeled excavator.

## Hand rake

Adapted from [veilednet’s Rake Mod](https://github.com/veilednet/groundwork-rake-mod/tree/1b417229e8455d8a32040afc1eab40a7019bad18), copyright 2026 Rake Mod contributors, [MIT](Vehicle%20Mod%20Loader/Rake/LICENSE.txt). The launcher uses a named plug-in with updated 0.1.4.10 width, outline and HUD support. The private session builder uses [LIEF](https://lief-project.github.io/), [Apache License 2.0](Vehicle%20Mod%20Loader/Rake/Apache-2.0.txt).

## Fell scenery

Fell Woodland uses [Fir Tree 01](https://polyhaven.com/a/fir_tree_01) from Poly Haven. The six custom silhouettes use the donor branch lines, photographic bark and needle maps.

Fell Stone 4K uses [Boulder 01](https://polyhaven.com/a/boulder_01) and [Namaqualand 04](https://polyhaven.com/a/namaqualand_boulder_04), [05](https://polyhaven.com/a/namaqualand_boulder_05) and [06](https://polyhaven.com/a/namaqualand_boulder_06). All are [Poly Haven CC0 assets](https://polyhaven.com/license). Four 4096 × 4096 colour maps share one atlas. Each mesh uses the corresponding normal map reduced to 512 × 512. The geometry is welded and simplified, preserving the native bounds and pivots.

Fell Grass combines original Blender blade cutouts for Groundwork terrain with modelled blades for existing Plant 06 clumps. The clump generator reads the height, width and lean of the [GEMI bevy-grass meadow preset](https://github.com/GEMI/bevy-grass/blob/v0.20.6/assets/grass_styles/meadow.grass.ron) under the [MIT licence](https://github.com/GEMI/bevy-grass/blob/v0.20.6/LICENSE). Groundwork handles wind and tint. The separate Bevy Meadow example uses the original renderer. See the [licence notice](docs/BEVY-GRASS-LICENSE.txt).

## Beckdale Rail

The project owner created the locomotive model with Meshy and supplied it for redistribution. It carries the fictional Beckdale Rail livery and fleet number 64018. The four hopper wagons, freight stations and route are project assets.

The audio adaptations are CC BY-SA 2.0. See [Class 66 audio credits](Vehicle%20Mod%20Loader/BeckdaleRail/assets/Class%2066%20audio.txt) for the original recordings, authors and modifications.
