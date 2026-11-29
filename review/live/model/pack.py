"""Pack the upstream float32 vectors as signed bytes with one scale per token."""
import json
import shutil
import struct
import sys
from pathlib import Path


def pack(source, destination):
    with (source / "model.safetensors").open("rb") as raw, destination.open("wb") as out:
        size, = struct.unpack("<Q", raw.read(8))
        metadata = json.loads(raw.read(size))["embeddings"]
        rows, width = metadata["shape"]
        if metadata["dtype"] != "F32" or metadata["data_offsets"] != [0, rows * width * 4]:
            raise ValueError("Expected a contiguous float32 embedding table")
        out.write(struct.pack("<II", rows, width))
        for _ in range(rows):
            row = struct.unpack(f"<{width}f", raw.read(4 * width))
            scale = max(map(abs, row)) / 127 or 1.0
            out.write(struct.pack(f"<f{width}b", scale, *(round(v / scale) for v in row)))


if __name__ == "__main__":
    root = Path(__file__).parent
    source = Path(sys.argv[1])
    pack(source, root / "vectors.bin")
    shutil.copyfile(source / "vocab.txt", root / "vocab.txt")
