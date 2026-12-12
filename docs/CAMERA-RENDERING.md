# Volvo cab cameras

The EC530EL and EC950EL have independent side mirrors and a rear monitor. Each screen receives a 256 × 160 texture. The rear pass samples at that full resolution. The smaller mirror views use a 160 × 100 ray grid. The surface tags and texture records must stay distinct on the two machines. Existing EC950EL vehicle packages need the new mirror surfaces.

The game thread samples nearby machines and trailers from the simulation. A separate camera worker draws the nearest vehicles within 96 metres using simplified bodies, windows, wheels and equipment. It reads a snapshot rather than keeping pointers into the simulation between ticks. The mirrors use the cab heading and slew angle. The excavator body, terrain and other vehicles can block the line of sight.

The renderer uses the selected worksite's surface colours and placed scenery, plus live ground elevations and soil samples. Some objects share a simplified shape or preset paint. It does not reproduce the main game's materials, lighting or players. The lower instrument is drawn separately from the camera views.

## Checks

Run the Windows native tests in [Steam01410/tests](../Vehicle%20Mod%20Loader/Steam01410/tests/). The mirror fixture places a DT-44 and a K440 behind the cab, moves the truck, turns the cab, blocks the view with a trailer and checks the EC950EL left and right outputs. The monitor fixture exercises all eight assist states, signed readings and bucket volume. The fleet verifier also checks the vehicle package's mirror glass, texture tags and UVs.
