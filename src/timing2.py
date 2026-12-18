#!/usr/bin/env python3
"""Flicker check: is a buffer ever being drawn while it is on screen?
Runs an xex with the timing model and tests two ideas of when VBXE picks
up a new display address: at the end of the picture (line 248, as real
hardware appears to) and at the top of the picture (line 8)."""
import sys, os, importlib
import emu
emu.TIMING = True
emu.DMA = float(os.environ.get("DMA", "1.25"))
xex = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
if os.environ.get("FULL"):    # a full tank: 7 fish + the school
    emu.FILES["D:FISHTANK.CFG"] = bytes([70, 84, 1, 0, 0, 0, 0, 0, 1, 1, 2, 1, 1, 1, 1, 1, 1])
run, _ = emu.load_xex(xex)
shows = [0]
def on_xdl(a, v):
    if a - emu.BASE == 3:
        shows[0] += 1
        if shows[0] == 30: emu.state["key"] = 0x3E      # arch scene (more fish visits)
        if os.environ.get("FEED") and shows[0] in (40, 200): emu.state["key"] = 0x38   # food
        if shows[0] == N: emu.state["key"] = 0x1C
emu.mem.subscribe_to_write([emu.BASE + 3], on_xdl)
ticks = []
emu.mem.subscribe_to_write([0x7635], lambda a, v: ticks.append(emu.now()))    # fcnt: one per world step
emu.call(run, limit=10**10)
L, F = emu.LINE, emu.LINE * emu.LINES
xdls = [(t, a) for (k, a, t) in [(e[0], e[1], e[2]) for e in emu.events if e[0] == "xdl"]]
blits = [(e[2], e[3], 0 if e[1] == 0x7F000 else 1) for e in emu.events if e[0] == "blit" and e[1] in (0x7F000, 0x7F400)]
def xdl_at(t):
    cur = None
    for (tt, a) in xdls:
        if tt <= t: cur = a
        else: break
    return None if cur is None else (0 if cur == 0x7E000 else 1)
end = max(e for (_, e, _) in blits)
nframes = int(end // F) + 1
for name, latch_line in [("latched at line 248 (real VBXE?)", 248), ("latched at line 8 (Altirra-like)", 8)]:
    bad = 0
    torn_frames = set()
    for f in range(1, nframes):
        lt = (f - 1) * F + latch_line * L if latch_line == 248 else f * F + 8 * L
        shown = xdl_at(lt)
        if shown is None: continue
        v0, v1 = f * F + 8 * L, f * F + 248 * L        # visible lines of frame f
        for (s, e, b) in blits:
            if b == shown and s < v1 and e > v0:
                bad += 1; torn_frames.add(f)
    st = sorted(s for (s, e, b) in blits); rate = (len(st) - 1) / ((st[-1] - st[0]) / F)
    tk = [t for t in ticks if t >= st[0] * 1.0 and t <= st[-1]]
    steps = (len(tk) - 1) / ((tk[-1] - tk[0]) / F) * (60 if emu.NTSC else 50) if len(tk) > 1 else 0
    print(f"   world steps per second: {steps:.1f} (should be about 50)")
    print(f"{xex}: {name}: frames with a buffer drawn while on screen: {len(torn_frames)} of {nframes - 1}   (frames drawn per second: {rate * (60 if emu.NTSC else 50):.1f} of {60 if emu.NTSC else 50})")
