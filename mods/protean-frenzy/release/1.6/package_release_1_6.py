"""Package only the qualified, clean 1.6 gameplay tree."""
import argparse
import json
import os
from datetime import datetime
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "1.4"))
from package_release_1_4 import CORE, CLAW_MODELS, checked_read, digest, require, verify_names, hash_members

PINS = json.loads((HERE / "game-files.json").read_text())
NATIVE_SHA = PINS[CORE]


def release_time(value=None):
    # Both archives use local wall time at the two-second precision of ZIP.
    now = datetime.now() if value is None else datetime.fromisoformat(value)
    require(now.tzinfo is None and 1980 <= now.year <= 2107, "Expected local ZIP time")
    return now.replace(microsecond=0, second=now.second & ~1)


def write_release(archive, files, stamp):
    verify_names(list(files))
    expected = {name: digest(files[name]) for name in sorted(files)}
    date = stamp.timetuple()[:6]
    with ZipFile(archive, "x") as bundle:
        for name in expected:
            member = ZipInfo(name, date)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            bundle.writestr(member, files[name], compress_type=ZIP_DEFLATED, compresslevel=6)
    require(hash_members(archive) == expected, "ZIP contents differ from input")
    with ZipFile(archive) as bundle:
        require(all(row.date_time == date for row in bundle.infolist()), "ZIP timestamps differ")
    os.utime(archive, (archive.stat().st_atime, stamp.timestamp()))
    return expected


def package(root, output, stamp=None):
    verify_names(list(PINS))
    names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(names - {"README.txt"} == set(PINS) and len(PINS) == 13, "Unexpected payload")
    require({p for p in names if p.endswith(".mdl")} == CLAW_MODELS, "Unexpected model")
    require(not any(p.lower().endswith(".bsp") or "/maps/" in p.lower() for p in names),
            "Map resources must come from the game")
    require({Path(p).stem for p in names if "/particles/" in p} ==
            {"pfi_stealth_"+pair for pair in ("ff", "fm", "mf", "mm")} |
            {"pfi_wound_blood", "pfi_claws_stock"}, "Unexpected particle set")
    files = {name: checked_read(root, name, sha) for name, sha in PINS.items()}
    for name, data in files.items():
        if "/pfi_stealth_" in name:
            require(data.count(b'pfi_wound_blood"') == 2, "Missing blood reference")
    manual = (HERE / "game-readme.txt").read_text(encoding="ascii").replace("\n", "\r\n")
    require(manual.startswith("Protean & Frenzy Improved 1.6\r\n"), "Wrong release manual")
    files["README.txt"] = manual.encode("ascii")
    return write_release(output, files, stamp or release_time())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--timestamp", help="Local ISO timestamp for a reproducible repack")
    options = parser.parse_args()
    members = package(options.root, options.output, release_time(options.timestamp))
    print(json.dumps({"members": len(members), "archive_sha256": digest(options.output.read_bytes())}))
