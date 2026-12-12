# Volvo EC950EL

A tracked excavator for digging and loading. The Groundwork port includes its own model, dealer artwork and excavator rig in a single vehicle package.

The model comes from the Farming Simulator 25 Volvo EC530EL & EC950EL mod by FS Miner and CYSG. [Original Farming Simulator 25 mod](https://mod-network.com/en/fs25-mods/detail/104394/volvo-ec530el-amp-ec950el-v1000)

![Volvo EC950EL with the cab and tracks visible in the isolated Groundwork test yard](../mod-screenshots/volvo-ec950el-isolated-save.png)

[Packaged model preview](../mod-screenshots/volvo-ec950el-model-preview.jpg)

## Install and try the preview

Use the current launcher release with Steam 0.1.4.10.

1. Open **GitHub mods**, select **Volvo EC950EL** and click **Install**. The fleet setup includes it. To install manually, [download the vehicle package](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/volvo-ec950el.gwsvehicle) and choose **Install from file**.
2. In **Play → Session mods**, tick **Volvo EC950EL** and start a session.
3. Open **Field Journal → Machine Dealer → Machines & Equipment** and order **Volvo EC950EL**. Its fixed shop ID is `4`. Use **Tab** after delivery to cycle to the machine.
4. Use Groundwork's excavator joystick setup and your existing bindings for the tracks, slew, boom, stick and bucket.

An earlier isolated save test passed forward and reverse travel, steering and slew in both directions, and the full 130° bucket range.

## Preview 31 source build

Update the launcher and the EC950EL package together. The vehicle has separate mirrored lift rams, rigid pin eyes and a revised bucket linkage. The runtime uses the visible cutting edge for the ground guide and soil pickup. The visible load follows the bucket walls, with an uneven surface that rises as the bucket fills. Recorded engine sound follows the output device selected in Groundwork when Windows exposes a matching playback device. While the Volvo audio output is active, the launcher silences the stock excavator loop for the selected Volvo. Stock machines keep their own sound. The cab uses recorded idle and working sounds. [Optional local recordings](../../Vehicle%20Mod%20Loader/Steam01410/EC530EL/audio_assets/SOURCE.md) add exterior engine sound and track noise linked to tread speed.

To reproduce the package, use Python with NumPy and the repository build requirements. Run `python tools/fit_ec950_hydraulics.py <previous-package> <new-directory>` from the repository root with the [Preview 30 EC950EL](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/launcher-preview-30/volvo-ec950el.gwsvehicle). The script checks the input digest, leaves the original intact and writes the new package, model and rig in the new directory. Use the resulting vehicle file when building the fleet.

[All mod guides](README.md) · [Launcher setup](../INSTALLING-MODS.md)
