"""Download the DesInventar Sentinel export for Nepal.

DesInventar publishes a static per-country zip. No key, no manual export needed.

Output: data/raw/desinventar_npl.xml   (the <fichas> disaster records)
        data/raw/desinventar_npl_regions.xml  (level lookup, if present)
"""
from __future__ import annotations

import sys
import time
import zipfile

import requests

from config import RAW

URL = "https://www.desinventar.net/DesInventar/download/DI_export_npl.zip"
ATTEMPTS = 4
CONNECT_TIMEOUT = 30    # seconds
READ_TIMEOUT = 150      # seconds, per socket read (desinventar.net is often slow)
BACKOFF = 20            # seconds before retry 2; doubles each time


def download(dest):
    """Stream the zip to dest, retrying with exponential backoff.

    requests' exceptions (timeouts, connection and HTTP errors) are all OSError
    subclasses, so one except covers them. Raises the last error if every attempt fails.
    """
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with requests.get(URL, stream=True, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)) as r:
                r.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 16):
                        f.write(chunk)
            return
        except OSError as e:
            print(f"  attempt {attempt}/{ATTEMPTS} failed: {e}", file=sys.stderr)
            if attempt == ATTEMPTS:
                raise
            time.sleep(BACKOFF * 2 ** (attempt - 1))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    cached = RAW / "desinventar_npl.xml"
    tmp = RAW / "DI_export_npl.zip.part"
    print(f"downloading {URL}")
    try:
        download(tmp)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        if cached.exists():
            print(f"  ! DesInventar unreachable after {ATTEMPTS} attempts ({e}); "
                  f"using cached {cached.name}, not refreshed this run")
            return
        raise SystemExit(f"DesInventar download failed after {ATTEMPTS} attempts "
                         f"and no cached copy exists: {e}")

    try:
        with zipfile.ZipFile(tmp) as zf:
            print("  archive members:", zf.namelist())

            shapes = RAW / "desinventar_shapes"
            shapes.mkdir(exist_ok=True)

            for name in zf.namelist():
                low = name.lower()
                data = zf.read(name)
                if low.endswith(".xml"):
                    cached.write_bytes(data)
                    print(f"  -> desinventar_npl.xml  ({len(data):,} bytes) from {name}")
                elif low.endswith((".shp", ".dbf", ".shx", ".prj")):
                    # village.shp / district.shp / regions.shp — used by aggregate.py to
                    # resolve DesInventar level codes to real coordinates.
                    (shapes / name.split("/")[-1]).write_bytes(data)
                    print(f"  -> desinventar_shapes/{name.split('/')[-1]}  ({len(data):,} bytes)")
    finally:
        tmp.unlink(missing_ok=True)

    if not cached.exists():
        print("  ! could not identify the main data XML — inspect the members above",
              file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
