"""Build the FW46X mixer from the verified release package."""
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
        if file_digest(stream, "sha256").hexdigest() != "1acabb50d5d37d902fe75bbd3d260a9cf031ca534278c5c13885ee529761f760":
            raise ValueError("The FW46X build needs the release recordings. See docs/FW46X.md.")
        with ZipFile(stream) as archive:
            for stem, name in SOURCES.items():
                data = archive.read(f"audio/{name}.wav")
                if len(data) != 2304044 or data[36:40] != b"data":
                    raise ValueError(name)
                (output / f"ec950_{stem}.pcm").write_bytes(data[44:])
