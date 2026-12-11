# Groundwork PTO and cargo build

**Legacy 0.1.4.8 build instructions.** For current 0.1.4.10 player controls and dependencies, see [Groundwork PTO](../../docs/mods/groundwork-pto.md).

The cargo preview uses the verified Windows Steam 0.1.4.8 executable and the legacy tipper archive from repo commit `0f2bef9`. The launcher rebuilds a private game copy locally. The packages contain the authored model, PTO DLL, configuration and patch payload.

From an x64 Visual Studio Developer Command Prompt, run these commands inside this directory.

```cmd
cl /nologo /LD /O2 /GS- /Zl /W4 /WX tipper_walk.c /Fe:tipper_walk.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
cl /nologo /std:c11 /LD /O2 /GS- /Zl /W4 /WX /I"..\NativePTO" tipper_bed.c /Fe:tipper_bed.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
python test_walk.py
python test_bed.py
```

Build the PTO DLL from the adjacent `NativePTO` directory using its `build.cmd`. Install the repository’s build requirements, then add the parent `Vehicle Mod Loader` directory to `PYTHONPATH`. Extract the legacy archive from Git using binary-safe redirection in the Developer Command Prompt.

```cmd
git show 0f2bef9:downloads/uk-aggregate-tipper.gwsmod > legacy-tipper.gwsmod
python package_cargo.py "C:\Program Files (x86)\Steam\steamapps\common\Groundwork Simulator\game.exe" legacy-tipper.gwsmod tipper_walk.dll tipper_bed.dll "..\NativePTO\build\GroundworkTipperPTO.dll" "..\NativePTO\Tipper PTO.ini" out
```

The packager prints the seed and package member hashes. Maintainers must review and update those hashes in `vehicle_tipper.py` and the seed allowlist in [`runtime/build_shared_vehicle_dealer.py`](../../runtime/build_shared_vehicle_dealer.py) for newly built releases. Users can import the two approved archives in `downloads/` after rebuilding the launcher with `build.ps1`. See the [installation guide](../../docs/INSTALLING-MODS.md#use-the-tipper-and-its-pto-together).
