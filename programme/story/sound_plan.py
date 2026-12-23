"""Which sound plays when, as the sound manager of the game does it (Common.Sound.AlterAdx2Manager, libil2cpp).

Music   PlayAdvBgm 0x244e620: a cue that already plays is left alone (GetAdvBgmPlayerForPlay 0x244e750 returns nothing), it does NOT start anew; another cue starts in addition - only the music of the menus is stopped (StopBgm 0x244d114), never the music of the scene.
        StopAdvBgm 0x244e7b4: stops exactly the cue that is named; a name that does not play changes nothing.
Effects PlayAdvSe 0x244ead4: AttachFader (libcri 0xc5294) stops the same cue at once, then it starts from the beginning; other cues go on. StopAdvSe 0x244ebb0: by name, with fade.
        Sheet and cue are two arguments: the cue is looked up in the sheets loaded so far; a cue that is not there (e.g. a space in the name) is silent.
Volume  SetBgmVolume 0x244cda8 / SetSeVolume 0x244d6d0 set the volume of the whole CATEGORY (CriAtomExCategory.SetVolume): the script volume of a new sound also applies to all sounds of the category that are still playing.
        Script volume 0 -> 1.0 (fcsel), times the sound setting. The smallest float (bits 1) is not 0 and stays: silent (no part of the game changes the denormal mode of the processor).
"""
import struct


def f32(bits): return struct.unpack('<f', struct.pack('<I', int(bits) & 0xFFFFFFFF))[0]


def script_volume(bits):
    v = f32(bits); return 1.0 if v == 0 else v


def music(events, total, setting, exists):
    """[(cue, start, stop, fade in s, fade out s)], [(time, category volume)]; exists(cue) = the cue sheet is there."""
    out, on, level = [], {}, []
    for e in events:
        if e['k'] != 'audio' or e['op'] not in ('BGM_START', 'BGM_STOP'): continue
        a = e['args']
        if e['op'] == 'BGM_START':
            if len(a) < 4: raise ValueError('BGM_START with %d arguments (expected 4)' % len(a))
            if a[1] in on or not (a[0] == a[1] and exists(a[1])): continue
            level.append((e['t'], script_volume(a[3]) * setting)); on[a[1]] = (e['t'], int(a[2]) / 1000.0)
        elif a and a[0] in on:
            t, fi = on.pop(a[0]); out.append((a[0], t, e['t'], fi, (int(a[1]) if len(a) > 1 else 0) / 1000.0))
        elif not a or not a[0]: raise ValueError('BGM_STOP without a name')
    for n, (t, fi) in on.items(): out.append((n, t, total, fi, 0.0))
    return sorted(out, key=lambda x: x[1]), level


def effects(events, total, setting, exists):
    """[(cue, start, stop, fade out s, cut)], [(time, category volume)]; stop = begin of the fade, cut = time at which the same cue starts anew (or None)."""
    out, on, level, last, loaded = [], {}, [], {}, set()
    for e in events:
        if e['k'] != 'audio' or e['op'] not in ('SE_START', 'SE_STOP'): continue
        a = e['args']
        if e['op'] == 'SE_START':
            if len(a) < 2: raise ValueError('SE_START with %d arguments' % len(a))
            if exists(a[0]): loaded.add(a[0])
            n = a[1]
            if n not in loaded: continue
            level.append((e['t'], script_volume(a[2] if len(a) > 2 else 0) * setting))
            if n in on: out.append([n, on.pop(n), e['t'], 0.0, e['t']])
            elif n in last and last[n][2] + last[n][3] > e['t']: last[n][4] = e['t']
            on[n] = e['t']
        elif a and a[0] in on:
            last[a[0]] = [a[0], on.pop(a[0]), e['t'], (int(a[1]) if len(a) > 1 else 0) / 1000.0, None]; out.append(last[a[0]])
        elif not a or not a[0]: raise ValueError('SE_STOP without a name')
    for n, t in on.items(): out.append([n, t, total, 0.0, None])
    return sorted(map(tuple, out), key=lambda x: x[1]), level
