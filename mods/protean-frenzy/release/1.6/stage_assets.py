"""Stage qualified effects and sounds from an extracted game package or local game."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE/"game-files.json").read_text())


def stage(root, output):
    files = {}
    for name, expected in PINS.items():
        if "/particles/" not in name and "/sound/" not in name:
            continue
        path = root/name
        if name.endswith("/pfi_wound_blood.txt") and not path.exists():
            # The four qualified 1.5 leaves were identical.
            leaves = {path.with_name("pfi_wound_blood_"+pair+".txt").read_bytes()
                      for pair in ("ff", "fm", "mf", "mm")}
            if len(leaves) != 1:
                raise ValueError("Refusing to merge different blood definitions")
            data = leaves.pop()
        else:
            data = path.read_bytes()
        if "/pfi_stealth_" in name:
            leaf = b"pfi_wound_blood"
            data = data.replace(leaf + b"_" + path.stem[-2:].encode(), leaf)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Unsupported input " + name)
        files[name] = data
    for name, data in files.items():
        component = "StealthBlood" if "/particles/" in name else "StealthSound"
        target = output/"Components"/component/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.root, args.output)
