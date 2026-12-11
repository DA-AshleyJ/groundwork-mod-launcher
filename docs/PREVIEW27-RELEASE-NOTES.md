# Launcher Preview 27 — Volvo audio hotfix

Windows x64 launcher for Groundwork Simulator Steam 0.1.4.10 (build 27121279). Fleet Setup contains the same eleven mod and map package bytes as Preview 26. The standalone launcher and uninstaller are included. Existing save profiles are preserved.

The vehicle runtime now retries a failed custom Volvo audio output and leaves native excavator cues available until the custom stream is ready. This addresses the failure path that could leave the EC530EL or EC950EL silent.

The rebuilt DLL contains the two custom PCM loops. In an isolated EC950EL save, a 19.93-second speaker capture confirmed the custom idle loop reaching the active output. EC530EL idle and live work-speed, hydraulic, slew and track audio were not verified in-game; Ashley elected to ship this hotfix with those sound checks open.

The mod packages are unchanged. This release does not claim fixes for EC950EL bucket/linkage/scooping, MAN hooklift/cameras, Scania loaded coupling, L120H audio, mirrors or co-op. The release gate records the other pending gameplay and redistribution checks. Preview 26 remains available for rollback.
