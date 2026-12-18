#!/usr/bin/env python3
"""Verifies TANK5.XEX (feeding, glass tap, auto light) and everything TANK4 did: management page (pixels vs reference, navigation, settings),
roster changes, config file save/load, fish drawing and depth rules, bubbles off."""
import sys, os, numpy as np, importlib.util
from PIL import Image
spec = importlib.util.spec_from_file_location("gen", "gen.py"); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
import emu

lab = {}
for line in open(os.environ.get("LAB", "fishtank.lab")):
    p = line.split()
    if len(p) == 3 and len(p[1]) == 4:
        try: lab[p[2].upper()] = int(p[1], 16)
        except ValueError: pass
R = lambda n: emu.ram[lab[n.upper()]]
def arr(name, n):
    a = lab[name.upper()]
    return [emu.ram[a + i] for i in range(n)]
MODE = sys.argv[1] if len(sys.argv) > 1 else "session"
if MODE == "reload":
    emu.FILES["D:FISHTANK.CFG"] = open("cfg_saved.bin", "rb").read()
if MODE in ("feed", "long"):        # a full tank: 7 fish of every kind + the school, sound on
    emu.FILES["D:FISHTANK.CFG"] = bytes([70, 84, 1, 0, 0, 0, 0, 0, 1, 1, 2, 1, 1, 1, 1, 1, 1])
run, _ = emu.load_xex(sys.argv[2] if len(sys.argv)>2 else "FISHTANK.XEX")

# scripted input: show number -> list of (what, value)
ev = {}
def at(n, *acts): ev.setdefault(n, []).extend(acts)
if MODE == "session":
    at(60, ("consol", 5)); at(62, ("consol", 7))                      # SELECT: open
    for n in (80, 85, 90): at(n, ("stick", 13)); at(n + 1, ("stick", 15))   # down x3 -> gravel
    at(100, ("stick", 7)); at(101, ("stick", 15))                   # gravel: sandstone
    for n in (110, 112, 114): at(n, ("key", 0x0E))                   # up x3 (arrow keys)
    at(120, ("stick", 7)); at(121, ("stick", 15))                   # centrepiece: rock arch
    at(130, ("key", 0x0F)); at(135, ("key", 0x07))                  # position: left
    for n in (140, 142, 144, 146): at(n, ("key", 0x0F))             # down to bubbles
    at(150, ("key", 0x07))                                          # bubbles: off
    at(160, ("key", 0x0F)); at(162, ("strig", 0)); at(163, ("strig", 1))   # sound: on (fire)
    at(170, ("key", 0x0F)); at(172, ("key", 0x07)); at(174, ("key", 0x06)); at(176, ("key", 0x06))  # clownfish: refused, 1, 0? (min 3)
    for n in (180, 182, 184, 186, 188): at(n, ("key", 0x0F))        # down to crab
    at(190, ("key", 0x07))                                          # crab: 2
    at(194, ("key", 0x0F)); at(196, ("key", 0x07))                  # tetras: on
    at(200, ("key", 0x0F)); at(202, ("key", 0x0C))                  # save row: RETURN saves
    at(205, ("key", 0x06))                                          # (left on it saves again)
    at(210, ("consol", 5)); at(212, ("consol", 7))                  # SELECT: close (saves)
    at(1500, ("key", 0x1C))                                         # Esc
elif MODE == "feed":
    at(50, ("key", 0x38))                                            # F
    at(600, ("key", 0x38))
    at(900, ("key", 0x2D))                                           # T: knock
    at(1000, ("strig", 0)); at(1001, ("strig", 1))                   # fire: feed
    at(1300, ("key", 0x21))                                          # space: knock
    at(3200, ("key", 0x1C))
elif MODE == "auto":
    for n in (20, 22, 24): at(n, ("key", 0x3A))                      # D x3: Auto
    at(3000, ("key", 0x1C))
elif MODE == "long":
    at(1500, ("key", 0x00)); at(3000, ("key", 0x3E)); at(4500, ("key", 0x00)); at(6000, ("key", 0x3E))
    at(6500, ("key", 0x1C))
else:
    at(30, ("consol", 5)); at(32, ("consol", 7))
    at(60, ("consol", 5)); at(62, ("consol", 7))
    at(200, ("key", 0x1C))

snap = {}
orig = emu.run_blitter
def on_blit(addr):
    if (addr >> 8) in (0x7F0, 0x7F4):
        b = 0 if (addr >> 8) == 0x7F0 else 1
        nf = R("NF")
        xs = [lo | hi << 8 for lo, hi in zip(arr("D_XL", nf), arr("D_XH", nf))]
        fish = list(zip(arr("F_SP", nf), xs, arr("D_Y", nf), [f - 10 * s for f, s in zip(arr("D_FR", nf), arr("F_SP", nf))],
                        [bool(v) for v in arr("D_FC", nf)], arr("D_DEP", nf)))
        fl = [(xl | xh << 8, y, v) for a_, xl, xh, y, v in zip(arr("K_ACT", 8), arr("K_XL", 8), arr("K_XH", 8), arr("K_Y", 8), arr("K_VAR", 8)) if a_]
        snap[b] = (R("CFG"), fish, fl)
    orig(addr)
emu.run_blitter = on_blit

bad, menu_frames, hist, notes = [], 0, [], []
cnt = [0]
def on_xdl(a, v):
    global menu_frames
    if a - emu.BASE != 3: return
    n = cnt[0]; cnt[0] += 1
    xa = emu.state["xdl"][0] | emu.state["xdl"][1] << 8 | v << 16
    b = 0 if xa == 0x7E000 else 1
    base = 0 if b == 0 else 0x13B00
    buf = emu.VR[base:base + 336 * 240].reshape(240, 336).astype(int)
    cfg, fish, fl = snap[b]
    ref = g.compose_multi(cfg, fish, as_index=True)
    g.draw_flakes(ref, fl)
    track(n)
    sets = arr("SET", 15)
    if R("MENU"):
        menu_frames += 1
        g.render_panel(ref, R("MSEL"), sets)
    d = int((buf != ref).sum())
    if d: bad.append((n, bool(R("MENU")), d))
    hist.append((n, cfg, fish, bool(R("MENU"))))
    for (nn, what) in [(n, None)]:
        pass
    for what, val in ev.get(n, []):
        if what == "consol": emu.state["consol"] = val
        elif what == "stick": emu.ram[0x278] = val
        elif what == "strig": emu.ram[0x284] = val
        elif what == "key": emu.state["key"] = val
    if n in (59, 70, 215, 700, 1490):
        notes.append((n, R("MENU"), R("NF"), arr("SET", 15), [hex(emu.ram[a_]) for a_ in (0xD201, 0xD205)],
                      sum(1 for p_ in range(4) for r in range(256) if emu.ram[0x7C00 + p_ * 256 + r])))
# behaviour log
stack = [0]; stk = {}; runs_ = {}; long_ = []
eat, prevh, flk_max, taps, aph_seen, scared = {}, None, [0], [], [], []
def track(n):
    global prevh
    nf = R("NF"); sp = arr("F_SP", nf); h = arr("F_HUN", nf)
    if prevh and len(prevh) == nf:
        for i in range(nf):
            if h[i] == prevh[i] - 1 and R("FEEDREQ") == 0:
                eat[g.SPECIES[sp[i]]] = eat.get(g.SPECIES[sp[i]], 0) + 1
    prevh = h
    flk_max[0] = max(flk_max[0], sum(1 for a_ in arr("K_ACT", 8) if a_))
    st = arr("F_ST", nf)
    xs = [lo | hi << 8 for lo, hi in zip(arr("D_XL", nf), arr("D_XH", nf))]; ys = arr("D_Y", nf); dp = arr("D_DEP", nf)
    cen = [(xs[i] + g.SPW[g.SPECIES[sp[i]]][0] // 2, ys[i] + g.SPW[g.SPECIES[sp[i]]][1] // 2) for i in range(nf)]
    ind = [i for i in range(nf) if st[i] != 2 and dp[i] == 0]
    now_ = set()
    for a_ in ind:
        for b_ in ind:
            if a_ < b_ and abs(cen[a_][0] - cen[b_][0]) < 10 and abs(cen[a_][1] - cen[b_][1]) < 6:
                stack[0] += 1; k_ = tuple(sorted((st[a_], st[b_]))); stk.setdefault(k_, 0); stk[k_] += 1
                now_.add((a_, b_))
    for p_ in now_: runs_[p_] = runs_.get(p_, 0) + 1
    for p_ in list(runs_):
        if p_ not in now_:
            long_.append(runs_.pop(p_))
    sc = sum(1 for i in range(nf) if st[i] != 2 and emu.ram[lab["F_ACC"] + i] != g_spacc[sp[i]])
    scared.append(sc)
    if MODE == "auto":
        if not aph_seen or aph_seen[-1][1] != R("APH"): aph_seen.append((n, R("APH"), R("ELV")))
        if R("LMODE") == 3 and n % 200 == 100:         # fast-forward the clock
            emu.ram[lab["ATL"]] = 1; emu.ram[lab["ATH"]] = 0
g_spacc = [int(round(g.SPECIES_PARAMS[nm]["acc"] * 256)) for nm in g.SPECIES]
emu.mem.subscribe_to_write([emu.BASE + 3], on_xdl)
emu.call(run, limit=10**11)

print(f"[{MODE}] frames shown: {cnt[0]} (with the page open: {menu_frames})  pixel mismatches: {len(bad)} {bad[:5]}")
names = g.SET_NAMES
for (n, m, nf, sets, aud, pm) in notes:
    print(f"  frame {n}: page {'open' if m else 'closed'}, fish {nf}, sound regs {aud}, bubble rows {pm}")
    print("     settings:", dict(zip(names, sets)))
print("  CIO:", [c if c[0] != "saved" else ("saved", c[1], list(c[2])) for c in emu.CIO_LOG])
for c in emu.CIO_LOG:
    if c[0] == "saved":
        open("cfg_saved.bin", "wb").write(c[2])
# depth changes invisible, all species
viol = 0
for k in range(1, len(hist)):
    n, cfg, fish, m = hist[k]; _, pcfg, pfish, pm_ = hist[k - 1]
    if cfg != pcfg or len(fish) != len(pfish) or m or pm_: continue
    for f0, f1 in zip(pfish, fish):
        if f0[0] == f1[0] and f0[5] != f1[5]:
            for st in (f0, f1):
                if (g.compose_multi(cfg, [st[:5] + (f0[5],)], as_index=True) != g.compose_multi(cfg, [st[:5] + (f1[5],)], as_index=True)).any():
                    viol += 1
print("  visible depth changes:", viol)
deps = {}
for n, cfg, fish, m in hist:
    for f in fish:
        if f[5]: deps.setdefault((cfg, g.SPECIES[f[0]]), set()).add(f[5])
print("  depths used (cfg, species):", {k: sorted(v) for k, v in deps.items()})
print("  stacked fish (pair-frames):", stack[0], "by states (0 move 1 hover 3 feed):", stk)
print("  overlaps lasting over 25 frames:", sorted(v for v in long_ if v > 25), " of", len(long_))
print("  flakes eaten by species:", eat, " most flakes at once:", flk_max[0])
if scared:
    runs = [i for i in range(1, len(scared)) if scared[i] and not scared[i - 1]]
    print("  scares start at frames:", runs, " frames with scared fish:", sum(1 for v in scared if v), " most at once:", max(scared))
if aph_seen: print("  auto light phases (frame, phase, level):", aph_seen)
print("  exit: overlay", emu.state["vc"], " SDMCTL", hex(emu.ram[0x22F]))
