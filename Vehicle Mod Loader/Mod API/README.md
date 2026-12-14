# Groundwork Mod API

Version 1 is a Windows x64 C ABI for cooperative game adapters and local mods. It ships a hooklift module for the Tarwick 8×4. The launcher can store the API package under Scripts / Tools. A cooperating adapter loads the DLL in its own runtime. Installing the package alone does not connect it to Groundwork.

## Use the API

1. Link against GroundworkModApi.lib and include groundwork_mod_api.h, or resolve the exported functions at runtime. Check that gws_mod_api_version returns GWS_MOD_API_V1.
2. Create one context per truck with its stable game entity ID. Call gws_hooklift_tick_v1 once per simulation tick. Initialise the size and abi_version fields in the snapshot, input and output.
3. Feed the measured arm and tip phases, jib length, body ID, owner, revision and current constraints into the snapshot. All lengths and rates use metres and seconds. Phases run from 0 to 1. Supply the current physical ground support, alignment and transport lock state. Report hydraulic pressure and the confirmed drive-input diversion.
4. Use the returned drive flags to route game input. Set the requested mode only on a selection event, then use GWS_KEEP_MODE. Pass the direction keys as held states. Hydraulics wait for neutral input after switching or regaining focus.
5. Apply only the returned joint targets and body action. Match the truck ID, body ID, owner, revision, lock and body kind before applying a command. For jib targets also compare the measured length and recheck the clearance envelope. Commit the joint and ownership change together and feed back the measured result on the next tick. Keep the same body ID and cargo when changing ownership. Treat any API error as no movement and no drive permission for that tick.
6. Destroy the context when the truck is removed. Use one caller per live context.

The bulk tipper exposes tip and tailgate. The flatbed exposes load securement. Hooklift mode exposes arm and telescope. The adapter owns real joints, collision, cargo, input and persistence. Stock Groundwork's current launcher integration provides asset previews and does not publish that live adapter.

Use `gws_hooklift_profiles_v1` with the active carrier snapshot when populating the Equipment controls submenu. Its profile flags select the labels and directions from the template. A nearby, unlocked or foreign body contributes no profile. Before routing a selection, check that the latest snapshot still identifies the same truck and body at the same revision. Drive and Hooklift use their own mode values. The two body profiles both use Body mode.

For the Tarwick bulk tipper, call `gws_tipper_ram_pose_v1` for each side with the measured tub angle after the simulation step. Use the calibrated mount points and a negative angle about local X. Orient each barrel on the returned axis and place the three moving stages using their offsets along that axis. The barrel stays on the lower detachable frame and the rod eye follows the tub. Each side derives its pose from the measured geometry, including while the truck is moving or the body is detached.

The hooklift template includes `carrier.transfer.json`. Convert its samples to `GwsHookliftTransferSample` and call `gws_hooklift_transfer_pose_v1` at the current transfer phase. Use the returned time for all coordinated carrier tracks. Apply the roller-axle pose when the carrier's physical hook constraint holds the body. Feed the actual terrain support and hook alignment back into the next snapshot before applying a release or capture.

For a rigid mesh renderer, load `carrier.mechanism.glb` and bind its roots by the names in `mechanism_parts`. Sample each `mechanism_local` track at the same measured phase using `gws_hooklift_transfer_pose_v1`. Compose each child pose with its parent from `mechanism_parent_indices` before placing the mesh root in carrier space. A null parent means the pose is already in carrier space. Apply all parts in the same render tick. Use the `hook_position_m` reference to verify the pickup anchor. Hide the corresponding mechanism meshes on the carrier when the rigid parts are active.

Use `gws_hooklift_commit_attachment_v1` on the fresh proposal for release, capture, lock or unlock. If the simulation applied joint movement, obtain a new snapshot and proposal before committing ownership. The game callback compares the revision and current constraint and updates them atomically. Persist the same body ID, pose, mass and contents independently of constraint ownership, including while the body is free.

## Private Tarwick playtest

The native hooklift test launcher opens the isolated Groundwork 0.1.4.8 runtime under Scripts / Tools. Slot 10 starts with the bulk tipper mounted. Slot 8 has the flatbed mounted and the tipper parked. The private game uses the native control actions for the hooklift and keeps each body's identity, pose, dry weight and owner in the save.

Use J to lower or load the body. Once it rests on the ground, G releases it. With an empty carrier aligned with a parked body, G engages it and J lifts it onto the rails. I and K move the seated tipper, and Y toggles its tailgate. The game blocks hooklift movement with bulk cargo in the tipper while detached cargo persistence is being integrated.

The native Control Dial has an Equipment submenu. Keyboard and controller dispatch pass isolated tests. The DLL also exposes manual jib and body commands for a cooperating adapter. The private observer reads the current profile from a committed save.

## Build and test

Run build.cmd with the Visual Studio x64 Build Tools installed. It builds and tests the DLL in NativePTO/build/mod-api. The test drives the exported ABI with a simulated adapter and verifies input capture, pressure loss, lift, tip, telescope and body changes.
