"""Restore named Junkyard playback on the released 1.5 Claws resource."""
from pathlib import Path
import argparse
import hashlib
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_support"))
from mdl import i, put, seqs, anims, cs

SOURCE = "pfi_frenzy_claws_attack_med"
LABEL = "claws_attack_med"
SIZE = 764
# v2531 sequence-relative offsets. Nested trace offsets remain relative
# to their own records and the whole tail moves as a unit.
OFFSETS = (0, 4, 24, 664, 704, 712, 740, 744, 748)
BASE = "Unofficial_Patch/models/character/shared/male/claws.mdl"
PIN = "aa04ae0c2f6de3e1dc9227ea308caa4878e74c386e720b85bb15f9194f690098"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def restore_label(data):
    assert digest(data) == PIN
    table = seqs(data)
    assert LABEL not in table and len(table) == i(data, 272)
    source = table[SOURCE]
    end = i(data, 276) + len(table) * SIZE
    out = bytearray(data[:end] + data[source:source + SIZE] + data[end:])
    for q in table.values():
        assert i(data, q + 568) == i(data, q + 668) == 0
        for field in OFFSETS:
            value = i(data, q + field)
            if value > 0:
                assert end <= q + value < len(data)
                put(out, q + field, value + SIZE)
    # An explicit lookup shares the original tracks, timing and trace data.
    # Empty activity (as on combo continuations) keeps it out of AI and
    # player activity selection, including the AI's zero-weight candidates.
    for field in OFFSETS:
        if i(data, source + field) > 0:
            put(out, end + field, source + i(out, source + field) - end)
    put(out, end, i(out, end) + len(SOURCE) - len(LABEL))
    put(out, end + 4, i(out, end) + len(LABEL))
    put(out, end + 16, 0)
    put(out, 272, len(table) + 1)
    put(out, 140, len(out))
    result = bytes(out)
    verify(data, result)
    return result


def verify(data, result):
    old, new = seqs(data), seqs(result)
    assert list(new) == [*old, LABEL] and len(new) == i(result, 272)
    assert anims(result) == anims(data)
    q = new[LABEL]
    assert cs(result, q + i(result, q + 4)) == "" and i(result, q + 16) == 0
    assert i(result, q + 12) == -1
    assert result[q + SIZE:] == data[q:]
    # Compare each descriptor in its original coordinate system.
    for name, pos in new.items():
        ref = old[SOURCE if name == LABEL else name]
        row = bytearray(result[pos:pos + SIZE])
        for field in OFFSETS:
            if name == LABEL and field in (0, 4):
                put(row, field, i(data, ref + field))
            elif i(row, field) > 0:
                put(row, field, pos + i(row, field) - SIZE - ref)
        if name == LABEL:
            put(row, 16, i(data, ref + 16))
        assert row == data[ref:ref + SIZE], name
    prefix = bytearray(result[:i(data, 276)])
    for k in (140, 272):
        put(prefix, k, i(data, k))
    assert prefix == data[:len(prefix)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with ZipFile(args.release) as archive:
        source = archive.read(BASE)
    target = args.output / BASE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(restore_label(source))
    verify(source, target.read_bytes())
    print(target, digest(target.read_bytes()))
