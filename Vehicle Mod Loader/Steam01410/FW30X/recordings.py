"""Build the FW30X mixer from the verified release package."""
from hashlib import file_digest
from pathlib import Path
import sys
from zipfile import ZipFile

SOURCES = {
    "idle": "Engine_low_interior", "work": "Engine_load_interior",
    "exterior_idle": "Engine_low_exterior", "exterior_work": "Engine_load_exterior",
    "middle_in": "Engine_accel_interior", "middle_out": "Engine_accel_exterior",
    "tracks": "Bucket_empty_travel", "pressure": "Hydraulic_pressure",
    "lift": "Hydraulic_lift", "relief": "Hydraulic_relief",
}

if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    with source.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != "b3155ec04c7f16e0144b45478255bb14af40486354a769f87324bf3e0443ece4":
            raise ValueError("The FW30X build needs the release recordings. See docs/FW30X.md.")
        with ZipFile(stream) as archive:
            for stem, name in SOURCES.items():
                data = archive.read(f"audio/{name}.wav")
                if len(data) != 2304044 or data[36:40] != b"data":
                    raise ValueError(name)
                (output / f"ec950_{stem}.pcm").write_bytes(data[44:])
