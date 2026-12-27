"""Read-only scan for named Claws calls bypassing the activity collector."""
import argparse
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import re
import struct
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_support"))
from mdl import cs, i, seqs


def packed_models(game):
    result = {}
    for layer in ("Vampire", "Unofficial_Patch"):
        for archive in sorted((game / layer).glob("pack*.vpk")):
            with archive.open("rb") as f:
                f.seek(-9, 2)
                count, index = struct.unpack("<II", f.read(8))
                f.seek(index)
                for _ in range(count):
                    length, = struct.unpack("<I", f.read(4))
                    name = f.read(length).decode("latin1").lower().replace("\\", "/")
                    offset, size = struct.unpack("<II", f.read(8))
                    if name.endswith(".mdl"):
                        result[name] = archive, offset, size
    return result


def requirements(profile):
    # Resolve the actual actor, since some characters supply local clips.
    for path in sorted((profile / "maps").glob("*.bsp")):
        with path.open("rb") as f:
            header = f.read(16)
            assert header[:4] == b"VBSP", path
            offset, length = struct.unpack_from("<II", header, 8)
            f.seek(offset)
            data = f.read(length)
        entities = [dict(re.findall(rb'"([^"]+)"\s*"([^"]*)"', row.lower()))
                    for row in re.findall(rb"\{[^{}]+\}", data)]
        models = defaultdict(set)
        for row in entities:
            if b"targetname" in row and row.get(b"model", b"").endswith(b".mdl"):
                models[row[b"targetname"]].add(row[b"model"].decode())
        for row in entities:
            if row.get(b"classname") != b"scripted_sequence":
                continue
            for key, label in row.items():
                if key.startswith(b"m_isz") and label.startswith(b"claws_"):
                    actor = row[b"m_iszentity"]
                    assert models[actor], (path, actor)
                    for model in sorted(models[actor]):
                        yield path.stem, row.get(b"targetname", actor).decode(), model, label.decode()
        if path.stem.lower() == "sm_beachhouse_1":
            code = (profile / "python/santamonica/santamonica.py").read_text("latin1")
            fn = code.split("def randomFighterAttack(", 1)[1].split("\ndef ", 1)[0]
            for actor in sorted(set(re.findall(rb'randomFighterAttack\((\d+)\)', data))):
                target = b"fighter_" + actor
                assert models[target]
                for model in sorted(models[target]):
                    for label in re.findall(r'(?m)^\s*fighter\.SetAnimation\("(claws_\w+)"\)', fn):
                        yield path.stem, target.decode(), model, label


def check(game, overlay=None, stock=False):
    profile = game / "Unofficial_Patch"
    packed = packed_models(game)

    @lru_cache(None)
    def model_info(name):
        data = None
        if overlay and name in overlay:
            data = overlay[name]
        elif not (stock and name.endswith("/claws.mdl")):
            for layer in (profile, game / "Vampire"):
                path = layer / name
                if path.is_file():
                    data = path.read_bytes()
                    break
        if data is None:
            archive, offset, size = packed[name]
            with archive.open("rb") as f:
                f.seek(offset)
                data = f.read(size)
        assert data[:4] == b"IDST" and i(data, 4) == 2531, name
        labels = {s.lower() for s in seqs(data)} if i(data, 272) else set()
        children = []
        for j in range(i(data, 404)):
            q = i(data, 408) + 116 * j
            children.append(cs(data, q + i(data, q)).lower().replace("\\", "/"))
        return labels, children

    @lru_cache(None)
    def available(model):
        found, seen, stack = set(), set(), [model]
        while stack:
            name = stack.pop()
            if name in seen:
                continue
            seen.add(name)
            labels, children = model_info(name)
            found.update(labels)
            stack.extend(children)
        return found

    calls = list(requirements(profile))
    assert any(row[0] == "sm_junkyard_1" for row in calls)
    assert any(row[0] == "sm_beachhouse_1" for row in calls)
    failed = []
    for level, scene, actor, label in calls:
        if label.lower() not in available(actor):
            failed.append((level, scene, label))
    print(f"{len(calls)} named calls, {len(failed)} unresolved", failed)
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--stock-claws", action="store_true")
    group.add_argument("--zip-claws", type=Path)
    args = parser.parse_args()
    overlay = {}
    if args.zip_claws:
        with ZipFile(args.zip_claws) as z:
            for sex in ("male", "female"):
                path = f"models/character/shared/{sex}/claws.mdl"
                overlay[path] = z.read("Unofficial_Patch/" + path)
    sys.exit(int(bool(check(args.game, overlay, args.stock_claws))))
