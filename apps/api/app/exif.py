"""Read metadata (EXIF, incl. GPS) from an evidence file with exiftool (ADR 0020).

Core runs exiftool here, not a plugin, because the bytes are core-owned evidence; it still goes through the
allowlisted run_process path (golden rule 2). exiftool is declared by passive_intel, so Profile → Tools installs it.
"""
import json
from pathlib import Path

from .sdk import ProcessError, run_process

PEOPLE = ("Author", "Creator", "LastModifiedBy", "Artist", "OwnerName", "By-line", "Credit")
SOFTWARE = ("Producer", "CreatorTool", "Software", "Make", "Model")
KEEP = ("Make", "Model", "LensModel", "DateTimeOriginal", "CreateDate", "ModifyDate", "ImageDescription", "Title",
        "Author", "Creator", "Artist", "Copyright", "Software", "Producer", "Company", "PageCount",
        "GPSLatitude", "GPSLongitude", "GPSAltitude", "GPSDateTime")
TOOLISH = ("microsoft", "adobe", "word", "excel", "acrobat", "pdf", "office", "lightroom", "photoshop", "gimp",
           "canon", "nikon", "sony", "apple", "iphone", "samsung", "libreoffice")


async def read_exif(path: Path) -> dict:
    """{metadata, gps, people, software} for one file. Raises RuntimeError if exiftool is missing/unreadable."""
    if not path.exists():
        raise FileNotFoundError(str(path))
    try:
        proc = run_process(["exiftool", "-json", "-n", "-charset", "utf8", str(path)], allow={"exiftool"})
    except ProcessError as exc:
        raise RuntimeError("exiftool is not installed (Profile → Tools → exiftool).") from exc
    lines = [ln.text async for ln in proc]
    try:
        meta = (json.loads("\n".join(lines)) or [{}])[0]
    except (ValueError, IndexError):
        meta = {}
    metadata = {k: meta[k] for k in KEEP if meta.get(k) not in (None, "")}
    people, software = [], []
    for k in PEOPLE:
        v = str(meta.get(k) or "").strip()
        if v and v.lower() not in TOOLISH and len(v) <= 80 and v not in people:
            people.append(v)
    for k in SOFTWARE:
        v = str(meta.get(k) or "").strip()
        if v and v not in software:
            software.append(v[:120])
    gps = None
    lat, lon = meta.get("GPSLatitude"), meta.get("GPSLongitude")
    try:
        if lat not in (None, "") and lon not in (None, ""):
            latf, lonf = float(lat), float(lon)
            gps = {"lat": latf, "lon": lonf, "value": f"{latf:.6f}, {lonf:.6f}",
                   "maps_url": f"https://www.google.com/maps?q={latf:.6f},{lonf:.6f}"}
    except (TypeError, ValueError):
        gps = None
    return {"metadata": metadata, "gps": gps, "people": people, "software": software}
