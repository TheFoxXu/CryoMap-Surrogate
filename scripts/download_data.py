"""Fetch the original chart with checksum validation and atomic replacement."""
import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = "https://shicryogenics.com/wp-content/uploads/2021/02/RDK-408S_RoHS_Capacity_Map.pdf"
SHA256 = "aa029891810e3cdc3144216e995be555282f375d0e8500fc26c325dc1f8ee814"

def download(destination: Path, local_source: Path | None = None) -> Path:
    if destination.exists() and sha256(destination.read_bytes()).hexdigest() == SHA256:
        return destination
    if local_source is None:
        with urlopen(URL, timeout=30) as response:
            data = response.read()
    else:
        data = local_source.read_bytes()
    if sha256(data).hexdigest() != SHA256:
        raise ValueError("PDF content differs from the audited chart. Review calibration before use.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".pdf.tmp")
    temporary.write_bytes(data)
    temporary.replace(destination)
    return destination

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-source", type=Path)
    args = parser.parse_args()
    print(download(ROOT / "cryocoolers/RDK-408S/data/raw/capacity_map.pdf", args.local_source))
