# Preview 27 launcher audio hotfix - draft notes

Status: proposed source and release copy. Do not treat this page as a published download until the Preview 27 assets and catalogue are verified on GitHub.

Windows x64 launcher for Groundwork Simulator Steam 0.1.4.10, build 27121279. The normal Fleet Setup installs the launcher and the same eleven mod and map package bytes as Preview 26. The standalone launcher and uninstaller are also supplied. Existing saves remain in their profiles.

The rebuilt vehicle runtime retries the custom Volvo audio output after a device-open failure. It keeps the game's native excavator cues available until the custom stream is ready, preventing a silent excavator during that failure. This change applies to the EC530EL and EC950EL runtime adapter; it does not change either vehicle package or its rig.

The exact candidate loaded an EC950EL in a copied isolated save. A 19.93-second speaker capture matched the embedded custom idle recording twice, approximately seven seconds apart. Native readiness and fallback tests passed, and both embedded PCM resources matched the source bytes. Work-speed, hydraulic, slew and track audio were not exercised in that live save; EC530EL audio was not auditioned there. The user elected to ship this narrow hotfix with work sound unverified.

The other fleet gameplay issues remain as recorded for Preview 26. This hotfix does not claim to correct EC950EL bucket linkage or scooping, MAN hooklift/cameras, Scania loaded coupling, L120H audio, mirrors, or two-player co-op. The release gate records those open checks without marking them as passed.

After the release assets exist, check all seventeen asset names and SHA-256 values, then point the GitHub mod catalogue at the Preview 27 tag. The eleven package hashes must remain equal to Preview 26. Preserve Preview 26 as rollback.
