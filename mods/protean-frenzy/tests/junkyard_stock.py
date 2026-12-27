"""Check scripted names in the local map and every pose against Vampire/pack001."""
import argparse
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from junkyard_claws import BASE, LABEL, digest
from mdl import anims, bones, i, samples, seqs


def original(game):
    with (game / "Vampire/pack001.vpk").open("rb") as stream:
        stream.seek(-9, 2)
        count, index = struct.unpack("<II", stream.read(8))
        stream.seek(index)
        for _ in range(count):
            size, = struct.unpack("<I", stream.read(4))
            name = stream.read(size).decode()
            pos, length = struct.unpack("<II", stream.read(8))
            if name.lower() == BASE.split("/", 1)[1]:
                stream.seek(pos)
                return stream.read(length)
    raise ValueError("Original Claws model missing")


def attack(model):
    q = seqs(model)[LABEL]
    index, = struct.unpack_from("<h", model, q + 56)
    assert 0 <= index < len(anims(model))
    raw = list(anims(model).values())[index]
    assert struct.unpack_from("<fii", model, raw + 4) == (30., 0, 25)
    return samples(model, raw)


def check(game, candidate):
    bsp = (game / "Unofficial_Patch/maps/sm_junkyard_1.bsp").read_bytes()
    offset, size = struct.unpack_from("<II", bsp, 8)
    scripts = [ent for ent in re.findall(rb"\{[^{}]+\}", bsp[offset:offset+size])
               if b'"m_iszPlay" "claws_attack_med"' in ent]
    names = {re.search(rb'"targetname" "([^"]+)"', ent)[1] for ent in scripts}
    assert names == {b"flee_into_junkyard", b"throw_third_car", b"tip_car_stack",
                     b"killer_attack", b"killer_start_fire"}
    stock = original(game)
    assert digest(stock) == "c7b515d36d2b5dab50bd2eea178e2e455a589ef35359b565cfcf9e95e726fac8"
    before, after = attack(stock), attack(candidate)
    skeleton = bones(candidate)
    assert len(before) == len(after) == 55
    error = 0.
    for j, bone in enumerate(bones(stock)):
        assert all(bone[k] == skeleton[j][k] for k in ("name", "parent", "base"))
        for frame in range(25):
            for k in range(7):
                delta = abs(before[j][frame][k] - after[j][frame][k])
                error = max(delta, error)
                assert delta <= abs(skeleton[j]["scale"][k]) * .501 + 1e-7, (j, frame, k)
    print("PASS: 5 scripts, 55 bones, 25 frames at 30 fps, max channel error", error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    check(args.game, (args.candidate / BASE).read_bytes())
