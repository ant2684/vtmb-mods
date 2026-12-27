"""Owned Steam regression. Run with a copy of Junkyard Start and a clean 1.5 baseline."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
MODULE = HERE.parents[1]
sys.path[:0] = [str(MODULE / "tools"), str(MODULE / "_support")]
from junkyard_claws import BASE, LABEL, PIN, verify
from process_reader import Process, k
from transaction import Transaction, running_games, sha, dump

def build(zig, out):
    src = out / "bootstrap.c"
    src.write_bytes((HERE / "clean_bootstrap.c").read_bytes() + b"\n" +
                    (HERE / "loading_continue.c").read_bytes())
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(out / "zig-global"),
               ZIG_LOCAL_CACHE_DIR=str(out / "zig-local"))
    subprocess.run([zig, "cc", "-target", "x86-windows-gnu", "-O2", "-shared",
                    "-s", '-DPFI_TARGET_MAP="sm_junkyard_1"', src, "-o",
                    out / "bootstrap.vtm"], check=True, env=env)


def observe(proc, session):
    from sequence_observer import native_sequence
    start = time.monotonic()
    log = session / "timeline.txt"
    rows, names = [], {}
    while not log.exists() and proc.poll() is None and time.monotonic() - start < 55:
        time.sleep(.08)
    assert log.exists(), "bootstrap did not reach loaded map"
    reader = Process(proc.pid)
    try:
        base = reader.modules["vampire.dll"]
        table = reader.u(base + 0x566458)
        slots = reader.read(table, 8192 * 12)
        actors = {}
        for j in range(8192):
            ent = struct.unpack_from("<I", slots, j*12+4)[0]
            if not ent:
                continue
            ptr = reader.u(ent + 0x26c)
            if ptr:
                name = reader.read(ptr, 20).split(b"\0")[0]
                if name in (b"first_killer", b"first_car"):
                    actors[name] = (j, ent)
            cls = reader.u(ent + 0x11c)
            if cls and reader.read(cls, 7) == b"player\0":
                actors[b"player"] = (j, ent)
        j, actor = actors[b"first_killer"]
        car, player = actors[b"first_car"][1], actors[b"player"][1]
        while time.monotonic() - start < 70 and proc.poll() is None:
            if "done" in log.read_text():
                break
            if reader.u(table + j*12 + 4) == actor:
                seq = reader.u(actor + 0x6f0)
                if seq not in names:
                    names[seq] = native_sequence(reader.read, base, actor, seq)
                def pos(ent):
                    return struct.unpack("<fff", reader.read(ent+0x404, 12))
                rows.append(dict(t=round(time.monotonic()-start,3), seq=seq, label=names[seq],
                                 cycle=reader.f(actor+0x6f8), actor=pos(actor), car=pos(car),
                                 player=pos(player), yaw=reader.f(player+0x2070)))
            time.sleep(.013)
    finally:
        k.CloseHandle(reader.h)
        dump(session / "observations.json", rows)
    print(names, len(rows), flush=True)
    assert "done" in log.read_text() and rows
    return rows


def check_warning(session, mode):
    console = (session / "generated/loader.log").read_bytes()
    assert b"[con]" in console and b"p5_probe.start()" in console
    warning = b'first_killer: unknown scripted sequence "claws_attack_med"'
    assert (warning in console) == (mode == "before"), mode


def run(opts):
    game = opts.game.resolve()
    patch = game / "Unofficial_Patch"
    out = opts.output.resolve()
    assert not out.is_relative_to(game)
    out.mkdir(exist_ok=True, parents=True)
    session = out / (opts.mode + "-" + str(time.time_ns()))
    session.mkdir()
    cfg = json.loads(opts.config.read_text())
    sys.path.append(cfg["native_dependencies"])
    build(cfg["zig"], out)
    seed = patch / "save/Vampire-035.sav"
    assert sha(seed) == "d11ef64499a4a89a059d0026eb185ff892707f9df1442f804b93160c965d2fc7"
    assert sha(game/BASE) == PIN
    candidate = out / "candidate" / BASE
    verify((game/BASE).read_bytes(), candidate.read_bytes())
    assert sha(game/"Bin/loader/protean-frenzy-improved.vtm") == "24928089566ecf47e56b84cbf9cdd7edc6875ce37b76c508981eaa61c8bb70f4"
    helper = game / "Bin/loader/zz-junkyard-test.vtm"
    probe = patch / "python/p5_probe.py"
    owned = patch / "save/JunkyardOwned.sav"
    config = patch / "cfg/junkyard_owned.cfg"
    assert not any(p.exists() for p in (helper, probe, owned, config))
    tx = Transaction(game, session)
    tx.begin()
    proc = None
    try:
        for tree in ("Bin/loader", "Unofficial_Patch/screenshots", "Vampire/screenshots", "screenshots"):
            tx.trees.append(tree)
        extra = [p for tree in tx.trees[-4:] for p in (game/tree).rglob("*") if p.is_file()]
        extra.extend([game/BASE, game/"p5_owned_python_errors.txt", game/"loader.log"])
        for p in extra:
            rel = str(p.relative_to(game))
            tx.single.append(rel)
            if p.is_file():
                dst = session/"backup"/rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
                assert sha(p) == sha(dst)
                tx.records[rel] = dict(sha256=sha(p), mtime_ns=p.stat().st_mtime_ns)
        dump(session/"transaction.json", dict(game=str(game), trees=tx.trees, single=tx.single,
                                             files=tx.records, directories=tx.directories))
        assert not running_games()
        if opts.mode != "final":
            ini = game/"Bin/loader/loader.ini"
            settings = ini.read_bytes()
            for key in (b"Write Log", b"Log Console"):
                assert settings.count(key+b" = 0") == 1
                settings = settings.replace(key+b" = 0", key+b" = 1")
            ini.write_bytes(settings)
        if opts.mode != "before":
            shutil.copy2(candidate, game/BASE)
            assert sha(game/BASE) == sha(candidate)
        shutil.copy2(out/"bootstrap.vtm", helper)
        content = (HERE/"junkyard_probe.py").read_text()
        probe.write_text(content.replace("__ROOT__", session.as_posix()).replace(
            "__SHOTS__", str(int(opts.shots))).replace("__SIDE__", str(int(opts.side))), encoding="ascii")
        shutil.copy2(seed, owned)
        assert sha(owned) == sha(seed)
        turn, speed = ("left", 157) if opts.side else ("right", 125)
        developer = int(opts.mode != "final")
        config.write_text(f'alias jyturn "+{turn}"\nalias jystop "-{turn}"\ncl_yawspeed {speed}\n'
                          f'developer {developer}\nhideconsole\n', encoding="ascii")
        cmd = [str(game/"Vampire.exe"), "-game", "Unofficial_Patch", "-dev", "-novid",
               "-console"]
        if opts.mode != "final":
            cmd.append("-condebug")
        cmd.extend(["+exec", config.name, "+load", owned.stem])
        proc = subprocess.Popen(cmd, cwd=game)
        dump(session/"launch.json", dict(pid=proc.pid, command=cmd, model=sha(game/BASE)))
        print(session, proc.pid, flush=True)
        rows = observe(proc, session)
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=12)
        tx.restore()
        print("RESTORED", session, flush=True)
        backup = (session/"backup").resolve()
        assert backup.parent == session and session.parent == out
        shutil.rmtree(backup)
    attack = [r for r in rows if r["label"] == LABEL]
    distance = max(sum((a-b)**2 for a,b in zip(r["car"], rows[0]["car"]))**.5 for r in rows)
    print("attack samples", len(attack), "car travel", distance)
    if opts.mode != "final":
        check_warning(session, opts.mode)
    if opts.mode == "before":
        assert not attack and any(r["label"] == "ragdoll" for r in rows) and distance > 100
    else:
        assert not any(r["label"] == "ragdoll" for r in rows)
        assert attack and attack[0]["cycle"] < .25 and max(r["cycle"] for r in attack) > .8
        assert distance > 100
        assert any(sum((a-b)**2 for a,b in zip(r["car"], rows[0]["car"])) > 50**2 for r in attack)
        assert any(r["t"] > attack[-1]["t"] and r["label"] == "run" for r in rows)
    dump(session/"result.json", dict(samples=len(attack), travel=distance, mode=opts.mode,
                                     model=sha(candidate) if opts.mode != "before" else PIN))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("game", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("mode", choices=["before", "diagnostic", "final"])
    ap.add_argument("--side", action="store_true", help="Secondary camera after the trigger")
    ap.add_argument("--shots", action="store_true")
    ap.add_argument("--config", type=Path, default=MODULE/"local.json")
    run(ap.parse_args())
