# Liebherr LTM 1050 crane

This vehicle uses the dr64-crane runtime on Groundwork Simulator 0.1.4.10 (Steam build 27121279). Its package ID is liebherr-ltm1050 and its dealer ID is 5.

## Install

1. Download and run the [Groundwork fleet setup](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/latest/download/Groundwork-Mod-Launcher-Fleet-Setup.exe). It installs the launcher and imports the crane with the other fleet packages. The launcher has a Start menu entry and an uninstaller in Windows Installed apps.
2. In **Play**, choose a map, enable **Liebherr LTM 1050** under **Session mods**, and select an empty save slot or copy a compatible save through **Your saves**. Select **Play solo**.
3. In **Field Journal → Machine Dealer → Machines & Equipment**, buy the **Liebherr LTM 1050** under **Mobile Crane**. After delivery, use **Tab** to enter it.

The standalone launcher also accepts liebherr-ltm1050.gwsvehicle through **Mods → Import**. Keep the package ID and filename together. The crane does not require the Groundwork PTO package.

## Controls

- **C** cycles between the driving and upper operator cabs.
- Use the in-game control dial to select **Drive**, **Boom** or **Hoist**. The Boom mode uses the right stick for boom movement.
- In Boom mode, **W** raises the boom. **G** deploys the hook and attaches a nearby eligible load; press **G** again to release it.
- The crane overlay displays live boom angle, length and radius.

The exact release candidate needs an in-game check after installation. The private candidate previously passed dealer purchase, delivery, save/reopen and a junction-box attach/lift/slew/extend/payout/release sequence. Physical controller inputs, lifting arbitrary machines, hook-weight sensing and rated-load telemetry remain unverified.

## Source and credits

The model was imported from RossN Mods' FS25 Mobile Crane Pack v2.0.0.3, specifically FS25_Liebherr_LTM1450.zip. The Groundwork rig, controls and integration are project adaptations. Ashley confirmed on 11 December 2026 that the donor-derived model and audio may be redistributed in this release. Keep the source credit with any repackaging.
