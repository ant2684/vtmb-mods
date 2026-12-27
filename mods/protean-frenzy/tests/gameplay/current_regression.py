"""Run on an isolated game copy in OUTPUT/game, using local copies of nominated saves."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

from junkyard_regression import HERE, MODULE, Process, k, observe, Transaction, sha, dump, running_games

MAPS = dict(junkyard="sm_junkyard_1", beach="sm_beachhouse_1", reload="sm_beachhouse_1",
            wound="sm_warehouse_1", births="sm_warehouse_1")
PARTICLES = MODULE.parents[1] / "experiments/protean-stealth-presentation/observe_particles.c"
PINS = json.loads((MODULE / "release/1.6/game-files.json").read_text())
ALIASES = """developer 0
alias jyturn "+right"
alias jystop "-right"
cl_yawspeed 125
alias tvsave "save PFITelevision"
sv_cheats 1
alias p5_female "vgender_int Female"
alias p5_camera "thirdperson; r_drawparticles 1"
alias p5_cast "vdiscipline_int protean"
alias p5_duck "+duck"
alias p5_unduck "-duck"
alias p5_use "+use"
alias p5_unuse "-use"
hideconsole
"""


def build(cfg, out, mode):
    src = out / "bootstrap.c"
    src.write_bytes((HERE / "clean_bootstrap.c").read_bytes() + b"\n" +
                    (HERE / "loading_continue.c").read_bytes())
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(out / "build/cache-global"),
               ZIG_LOCAL_CACHE_DIR=str(out / "build/cache"))
    cc = [cfg["zig"], "cc", "-target", "x86-windows-gnu", "-O2", "-shared", "-s"]
    subprocess.run(cc + [f'-DPFI_TARGET_MAP="{MAPS[mode]}"', src, "-o", out / "bootstrap.vtm"],
                   check=True, env=env)
    if mode == "births":
        subprocess.run(cc + ["-DPFI_RUNTIME_PARTICLES", "-DPFI_WOUND_BIRTH_ONLY", PARTICLES,
                             "-o", out / "births.vtm"], check=True, env=env)


def hooks(reader):
    server = reader.modules["vampire.dll"]
    client = reader.modules["client.dll"]
    plugin = reader.modules["protean-frenzy-improved.vtm"]
    size = reader.u(plugin + reader.u(plugin+60) + 24 + 56)
    sites = [(server+0x8dac0, 0xe9)] + [(client+rva, 0xe8) for rva in (0x93bda, 0xb0e38, 0xb116f)]
    for site, opcode in sites:
        target = (site + 5 + reader.u(site+1)) & 0xffffffff
        assert reader.read(site, 1)[0] == opcode and plugin <= target < plugin+size, hex(site)
    return server


def monitor(proc, session, mode):
    from sequence_observer import native_sequence
    tv = mode in ("beach", "reload")
    log = session / ("timeline.txt" if tv else "probe.log")
    start = time.monotonic()
    while not log.exists() and proc.poll() is None and time.monotonic()-start < 60:
        time.sleep(.05)
    assert log.exists(), "Load failed"
    reader = Process(proc.pid)
    rows, labels, actors = [], {}, {}
    try:
        base = hooks(reader)
        table = reader.u(base + 0x566458)
        slots = reader.read(table, 8192 * 12)
        for j in range(8192):
            ent = struct.unpack_from("<I", slots, j*12+4)[0]
            if not ent:
                continue
            ptr = reader.u(ent + (0x26c if tv else 0x11c))
            if ptr:
                name = reader.read(ptr, 16).split(b"\0")[0]
                if name in ((b"fighter_1", b"fighter_2") if tv else (b"player",)):
                    actors[name.decode()] = (j, ent)
        assert len(actors) == (2 if tv else 1), actors
        while proc.poll() is None and time.monotonic()-start < 78:
            if "DONE" in log.read_text() or "ERROR" in log.read_text():
                break
            for name, (j, ent) in actors.items():
                assert reader.u(table + j*12 + 4) == ent
                seq = reader.u(ent+0x6f0)
                if (name, seq) not in labels:
                    labels[name, seq] = native_sequence(reader.read, base, ent, seq)
                label = labels[name, seq]
                rows.append(dict(actor=name, seq=seq, label=label, cycle=reader.f(ent+0x6f8)))
                if not tv:
                    (session/"gate.txt").write_text(label+"|"+hex(reader.u(ent+0x1538)))
            time.sleep(.016)
    finally:
        k.CloseHandle(reader.h)
        dump(session/"observations.json", rows)
        print(labels, log.read_text()[-500:], flush=True)
    assert "DONE" in log.read_text()
    if mode == "beach":
        time.sleep(1.5)  # Let the save finish with no scheduled callbacks left.
    if mode == "reload":
        assert len(rows) >= 2 and all(r["seq"] == 873 and r["label"] == "claws_attack_low" for r in rows[:2])
    if tv:
        for name in actors:
            for key in ("claws_attack_low", "claws_attack_medcombo"):
                cycles = [r["cycle"] for r in rows if r["actor"] == name and r["label"] == key]
                assert cycles and max(cycles)-min(cycles) > .08, (name, key)
    else:
        assert "STEALTH_RETURN" in log.read_text() and "STEALTH_ENTER" in log.read_text()
    return dict(samples=len(rows), sequences=sorted(set(labels.values())))


def run(out, mode):
    cfg = json.loads((out/"local.json").read_text())
    sys.path.append(cfg["native_dependencies"])
    game = (out/"game").resolve()
    assert game.parent == out and game != Path(cfg["game"]).resolve()
    patch = game/"Unofficial_Patch"
    session = out / (mode+"-"+str(time.time_ns()))
    session.mkdir()
    print(session, flush=True)
    for path, digest in PINS.items():
        assert sha(game/path) == digest, path
    build(cfg, out, mode)
    seed = None if mode == "beach" else out/"reload.sav" if mode == "reload" else Path(cfg["seeds"]["wound" if mode == "births" else mode])
    owned = patch/"save/PFIReview.sav"
    config = patch/"cfg/pfi_review.cfg"
    probe = patch/"python/p5_probe.py"
    helpers = {"bootstrap.vtm": game/"Bin/loader/zz-pfi-test.vtm"}
    if mode == "births":
        helpers["births.vtm"] = game/"Bin/loader/zz-pfi-births.vtm"
    extra = ["p5_owned_python_errors.txt", "pfi_runtime_particles.jsonl", "pfi_child_trace.log", "loader.log"]
    assert not any(p.exists() for p in (owned, config, probe, *helpers.values(), *(game/n for n in extra)))
    tx = Transaction(game, session)
    tx.begin()
    proc = None
    try:
        tx.single.extend(extra)
        tx.single.extend(str(p.relative_to(game)) for p in helpers.values())
        for src, dst in helpers.items():
            shutil.copy2(out/src, dst)
        template = "junkyard" if mode == "junkyard" else "tv" if mode in ("beach", "reload") else "wound"
        content = (HERE/(template+"_probe.py")).read_text()
        probe.write_text(content.replace("__ROOT__", session.as_posix()).replace("__LOG__",
            (session/"probe.log").as_posix()).replace("__SHOTS__", "0").replace("__SIDE__", "0")
            .replace("__SAVE__", str(int(mode=="beach"))), encoding="ascii")
        owned.parent.mkdir(exist_ok=True)
        if seed:
            shutil.copy2(seed, owned)
            assert sha(owned) == sha(seed)
        config.write_text(ALIASES, encoding="ascii")
        assert not running_games()
        # No display mode overrides or engine logging.
        cmd = [str(game/"Vampire.exe"), "-game", "Unofficial_Patch", "-dev", "-novid",
               "-console", "+exec", config.name]
        cmd.extend(["+load", owned.stem] if seed else ["+map", MAPS[mode]])
        proc = subprocess.Popen(cmd, cwd=game)
        dump(session/"launch.json", dict(pid=proc.pid, command=cmd))
        if mode == "junkyard":
            rows = observe(proc, session)
            reader = Process(proc.pid)
            try:
                hooks(reader)
            finally:
                k.CloseHandle(reader.h)
            attack = [r for r in rows if r["label"] == "claws_attack_med"]
            assert {r["seq"] for r in rows if r["label"] == "idle01"} <= {1, 1531}
            assert attack and attack[0]["cycle"] < .25 and max(r["cycle"] for r in attack) > .8
            assert any(r["t"] > attack[-1]["t"] and r["label"] == "run" for r in rows)
            assert not any(r["label"] == "ragdoll" for r in rows)
            travel = max(sum((a-b)**2 for a,b in zip(r["car"], rows[0]["car"]))**.5 for r in attack)
            assert travel > 50
            result = dict(samples=len(attack), travel=travel, idle=sorted({r["seq"] for r in rows if r["label"] == "idle01"}))
        else:
            result = monitor(proc, session, mode)
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=12)
        tx.restore()
        backup = (session/"backup").resolve()
        assert backup.parent == session and session.parent == out
        shutil.rmtree(backup)
    if mode == "beach":
        saved = session/"generated/Unofficial_Patch/save/PFITelevision.sav"
        shutil.copy2(saved, out/"reload.sav")
        assert sha(saved) == sha(out/"reload.sav")
    if mode == "births":
        events = [json.loads(s) for s in (session/"generated/pfi_runtime_particles.jsonl").read_text().splitlines()]
        result["births"] = sum(e["kind"] == "birth" and e["name"] == "pfi_wound_blood" for e in events)
        assert result["births"] and any(e["kind"] == "update" for e in events)
    for path, digest in PINS.items():
        assert sha(game/path) == digest, path
    print(mode, result, flush=True)
    dump(session/"result.json", result)


if __name__ == "__main__":
    for mode in sys.argv[2:]:
        run(Path(sys.argv[1]).resolve(), mode)
