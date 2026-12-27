"""Construct current shared Claws without adding any sequence slots."""
import struct
from frenzy_models import PREFIX, merge, verify_pools
from compact_models import text, cells, activity
from mdl import seqs, anims, i, put

PUBLIC = {'claws_block', 'claws_preblock', 'claws_attack_med', 'claws_attack_far',
          'claws_attack_med_right', 'claws_attack_far_left', 'claws_attack_low',
          'claws_attack_jump', 'claws_attack_lowcombo'}
ENTRY = struct.Struct('<Iii64s')


def events(sex):
    # Preserve the qualified 1.5 event cycles bit for bit.
    impact = {'mm': 0x3e1cd42e, 'mf': 0x3e1cd42e, 'fm': 0x3e139a86, 'ff': 0x3e260dd6}
    strike = {'mm': 0x3ddd67c9, 'mf': 0x3ddd67c9, 'fm': 0x3dcaf478, 'ff': 0x3defdb19}
    result = {}
    for height, other in [('short', 'f'), ('tall', 'm')]:
        pair = other + sex[0]
        victim = (ENTRY.pack(impact[pair], 5118, 0, b'Bip01 Spine2;pfi_stealth_' + pair.encode()) +
                  ENTRY.pack(impact[pair], 5118, 0, b'Bip01 Spine1;pfi_claws_stock'))
        for prefix in ('', PREFIX):
            result[prefix+'stealth_success_victim_'+height+'attacker'] = victim
        result['stealth_success_attacker_'+height+'victim'] = b''.join((
            ENTRY.pack(0x3db88127, 4050, 0, b'Stealth_Kill'),
            ENTRY.pack(strike[sex[0]+other], 5004, 0, b'Weapons/Melee/Claws/pfi_claws_in.wav'),
            ENTRY.pack(0x3ebe79ce, 5004, 0, b'Weapons/Melee/Claws/pfi_claws_out.wav'),
            ENTRY.pack(0x3f4f914c, 4051, 0, b'')))
    return result


def build(player, stock, sex):
    assert set(seqs(stock)) - set(seqs(player)) == PUBLIC
    return merge(player, stock, public=PUBLIC, overrides=events(sex))


def verify_current(player, stock, sex, current):
    baseline = merge(player, stock)
    report = verify_pools(player, stock, baseline)
    assert current == build(player, stock, sex)
    assert i(current, 272) == len(seqs(current)) == 100
    assert set(seqs(stock)) <= set(seqs(current))
    assert b'stealth_claws_emitter' not in current
    assert anims(current) == anims(baseline)
    assert current[144:i(current, 276)] == baseline[144:i(baseline, 276)]
    overrides = events(sex)
    def public_name(name):
        return name[len(PREFIX):] if name and name.startswith(PREFIX) and name[len(PREFIX):] in PUBLIC else name
    for (before, q), (after, r) in zip(seqs(baseline).items(), seqs(current).items()):
        assert q == r and public_name(before) == after
        assert activity(current, r) == activity(baseline, q)
        assert cells(current, r) == cells(baseline, q)
        left, right = bytearray(baseline[q:q+764]), bytearray(current[r:r+764])
        for k in (0,4,20,24,664,704,712,740,744,748):
            put(left,k,0)
            put(right,k,0)
        assert left == right, before
        for k in (744,748):
            link = text(current,r,k)
            assert link == public_name(text(baseline,q,k))
            assert not link or link in seqs(current)
        def table(data, pos):
            start = pos + i(data, pos+24)
            return data[start:start+ENTRY.size*i(data,pos+20)]
        assert table(current,r) == overrides.get(before, table(baseline,q))
    return dict(report, restored_labels=sorted(PUBLIC), event_tables=len(overrides),
                stable_indices=True)
