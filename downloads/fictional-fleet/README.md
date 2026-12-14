# Fictional fleet

The nine packages in this directory replace the corresponding Preview 45 files. Keep their filenames and IDs so existing saves can identify them. The rail model, route artwork and driver display are built from the BeckdaleRail source.

To build the fleet, start with a separate folder containing the 18 [Preview 45 packages](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-45). Use these nine files in place of the previous versions. Check the SHA-256 of each file against [the catalogue](../mod-catalogue.json), then pass the folder to the [launcher build](../../build.ps1) as FleetPackagesDirectory. Sealed packages use the existing release key.

The catalogue uses local-fleet-1412 for the embedded packages in this branch. Stage a new release catalogue before publishing. Keep the original [model and recording credits](../../CREDITS.md).

- [Dunfell X54](volvo-ec530el.gwsvehicle)
- [Dunfell X96](volvo-ec950el.gwsvehicle)
- [Dunfell Q19](volvo-l120h.gwsvehicle)
- [Rookden R48 6x4](scania-xt-6x4.gwsvehicle)
- [Tarwick Hooklift](man-hooklift.gwsmod)
- [Cragmere C54](liebherr-ltm1050.gwsvehicle)
- [Fellward F06](johndeere50g.gwsvehicle)
- [Redmere Low Loader](dada-low-loader.gwsvehicle)
- [Dunfell W14](volvo-ewr130e.gwsvehicle)
