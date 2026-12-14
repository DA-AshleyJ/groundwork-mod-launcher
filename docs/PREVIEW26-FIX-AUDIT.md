# Groundwork post-Preview 25 integration audit

**Historical integration audit.** The baseline and candidate statuses below were recorded before Preview 26 was published. For current availability and known issues, see the [Preview 26 release notes](https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-26).

Snapshot: 11 December 2026. This is an evidence inventory for a developer, not a release attestation. Recheck the public tag, Steam build and local process state before acting.

## Public baseline

- Public GitHub latest: `launcher-preview-25`, commit `c6f96f8837cb07eb18ff4508fdefb7f4c81f38f4`, Steam 0.1.4.10 build 27121279. Release: https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/tag/launcher-preview-25
- The published catalogue at https://raw.githubusercontent.com/DA-AshleyJ/groundwork-mod-launcher/main/downloads/mod-catalogue.json has ten packages, all tagged Preview 25. The public release asset API returns those ten plus the fleet installer, portable launcher, uninstaller and three checksum files: 16 assets.
- The new Windows UI candidate carries **the same ten package bytes** as Preview 25. It is not a gameplay-fix release.

| Package ID | Public SHA-256 |
| --- | --- |
| `volvo-ec530el` | `7b9bd9ee281705e8b31478b286b36cc093f0eda343025c3a81d706f242f720a7` |
| `volvo-ec950el` | `2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6` |
| `volvo-l120h` | `fa09462adf085257ecdff509b6130492c549b5aa463503d14bf9a9bda1195d82` |
| `scania-xt-6x4` | `ee59f14b6ab535e896bbe01deebf80f8661a144d402ccc47c75244f4ea36c269` |
| `man-hooklift` | `07b6def5806eb712a2180fc77ed2a4d811d662ac41a9917333fa6dd855097ae8` |
| `uk-aggregate-tipper` | `ca2e4ce3516eda8592df9ae9957d0cca11fe60d22d2fcd4e09c61d33b0fd4b71` |
| `groundwork-pto` | `82b6f4011f9cc235832645fcbaf8b9f559b450dd124d435bf95100523123acee` |
| `groundwork-control-dial` | `f010f058a7be2d728691813d7760398b0ba6ccded4c6f2dc8e21614b277cf179` |
| `blackridge-quarry` | `171bd7b55a10dbba3143b3c0c77f4b7e9708d18edfef62c80f9af3a9312354a7` |
| `high-fell-quarries-v7` | `06fb9bd8baeb524b775e8726b644c3561883b3fc85f4221c7b44cff6d77cc017` |

Only the UK tipper declares `requires: ["groundwork-pto"]` in the catalogue. Tarwick's catalogue row says `requires: []`; `GitHubCatalogue.AddDependency` adds PTO for Tarwick separately. Preserve both routes when revising dependency handling.

## New UI candidate

- Clean source chain: `c6f96f8 -> e0639a6 -> 410cd99 -> 4a9a3cc`. The current clean worktree is `/srv/groundwork/work/launcher-ui-integration-20261211/source`; the staged kit is `/srv/groundwork/work/releases/windows-ui-20261211-4a9a3cc`.
- `DEPLOYMENT.txt` says Windows hover, click, focus, wheel and keyboard checks passed. It was installed locally. No full runtime rebuild, live gameplay or co-op check passed. The source retains `GitHubCatalogue.LauncherPreview = 25`; do not advertise it as Preview 26 until the release build, catalogue and assets agree.
- Fleet setup SHA-256 `76dc6f97de8e5a5b8c2584555ff0225ad891e53527df58ad2c99db2e8671b00f`; portable launcher SHA-256 `2dbc67ea908b335bb49ecef43977fd84868b974784cf277480420323b4e1412e`. Other assets are in that kit's `artifacts.json`.
- Exact release checker: `python3 /srv/groundwork/work/release-process/check_release_gate.py /srv/groundwork/work/releases/windows-ui-20261211-4a9a3cc/release-gate.json` returned exit 1 with eight blockers: launch/dealer, excavator audio, X96 scoop, Tarwick hooklift/cameras, Rookden loaded coupling/turn, Q19 custom audio, save/reload and redistribution rights. Packaging identity and network stage passed. Do not publish this kit as a completed fleet update.

## Private gameplay candidates, not yet release-ready

| Area | Source / artifact | Proved | Still required |
| --- | --- | --- | --- |
| X96 tooth cut | `/srv/groundwork/work/qa/volvo-integration-preview26` commit `5bf2ed01952021fa308f71b6cabc095ee02cbc3c` combines tooth commit `1b66345` with Dunfell audio. Private Windows receipt is available from the project owner. Candidate DLL `9ad0fcb5189ccd682b2ee69722e3a9a659323f20657bd6e5334ed25ccf370fd7`. | One same-frame GPU/native tooth fit 14.3 mm; 1,001 synthetic poses and five fallback guards; one autoscoop increased HUD load. | A second materially different same-frame tooth/query pose; zero terrain edit and credit while teeth clear; positive edit/fill on first visible tooth contact, full width, dump and reload. The source cut anchor is not proved rigid across curl. |
| X96 linkage | `/srv/groundwork/work/qa/ec950-full-linkage-20261209/private-gpu-capture`. | Actual rendered p3 rod eye misses h1 rocker by 1.252 m at mid-curl and 1.160 m full tuck; h1/h2 bore centres within 10 mm. | Locate the per-frame native endpoint writer and bind a corrected X96-only ram/link solver, then check both poses and full travel live. The mesh-only candidate was rejected. |
| Dunfell audio | Combined source `5bf2ed0`, component cue override `a3c357c`; private Windows receipt available from the project owner. | Exact-ID native cue routing suppresses six stock continuous loops for X54/X96 and preserves EX76 fallback in eight guarded cases. PCM/mute route and 180-second seam fixtures pass. | In-game audition on both Dunfell excavators, master mute/device/pause/vehicle-switch/restart. Two shared bucket-impact one-shots intentionally remain stock per Ashley. Review redistribution rights for MP3-derived private audio before publication. |
| X54 cab eye | Component `4cf3930`, private package SHA-256 `8cd7f74be7916940781a3ad3b8e8e0e88793281eded38df2e9b2fe49952d9fdb`; `/srv/groundwork/work/qa/ec530-cab-preview25`. | Package validation and native camera routing/fallback fixtures. | Live seated view must show readable screen, monitor and joysticks without clipping across normal camera movement. |
| Mirrors / rear monitor | `/srv/groundwork/work/qa/mirror-far-terrain-20261210/RECEIPT.md`, candidate `135679f`. | Offline terrain sidecar and CPU frame benchmark (about 6–8 ms). | Full scene materials, buildings, trees, fences, vehicles and players are **not implemented**. No safe second Bevy camera/render target path identified; no live candidate test. Exclude from any claim of a full-scene fix. |
| Tarwick hooklift | See `/srv/groundwork/work/release-process/CURRENT.md`, Tarwick transport private proof and `74023a4c` lift candidate. | Model-specific native fixtures, arm/body pose tests and a private isolated lift candidate. | Complete real load, transport, set-down, release/re-engage, tip and reopen; cab view and collision signoff. Do not merge rejected earlier mesh/track candidate or assume fixture proves live behaviour. |
| Rookden + UK tipper | `/srv/groundwork/work/qa/scania-uk-load-01410.KFmz9s` and CURRENT.md. | Model-fitted contact boxes plus steering/PTO fixtures. | Same realistic empty and loaded route: stable hitch, grounded truck/trailer, turns, reverse, brake, steering lock and reopen. Ashley reported lifting/tipping in play. |
| Q19 audio | `/srv/groundwork/work/qa/l120h-audio-routing-qa-20261208`. | Four model-specific native loops selected in a private candidate. | Nine other clips remain unbound; in-game audible idle/drive/load/hydraulic transitions, mixer settings and stock isolation. |
| Cragmere crane | Dirty maintained branch `crane/dr64-adapter`; private QA under `/srv/groundwork/work/liebherr-ltm1050-20261210`. | Several isolated live drive/lift/dealer/cab checks described in CURRENT.md. | Hosted release gates, physical controller, load/rated telemetry and donor redistribution rights. Preserve branch; do not silently fold it into the fleet release. |

## Integration rule

Carry the verified UI commits forward in an isolated branch. A private source-only UI+Dunfell merge exists at `941b3f0999a225142e4805826f45a909405312cf`; no installer has been built from it. Candidate gameplay source can be merged for private combined QA, but its release-gate rows remain pending until the exact installer-built bytes pass the named player journeys. The current maintained repo `/srv/groundwork/source/groundwork-mod-launcher` is dirty on `crane/dr64-adapter`; do not reset, pull over or build a public fleet from it. Keep Preview 25 available as rollback and verify GitHub upload names and SHA-256 after any signed-off publication.

## Rights update (11 December 2026)

Ashley confirmed that he holds redistribution rights for the supplied excavator audio used by this candidate. The in-game audio checks above remain pending for the exact release build.
