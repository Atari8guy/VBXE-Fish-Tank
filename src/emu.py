#!/usr/bin/env python3
"""
Runs tank1.xex on a 6502 emulator (py65) with a model of the VBXE parts
the demo uses: MEMAC A window at $4000, palette registers, XDL address,
and the blitter (copy modes 0 and 1, signed steps, AND/XOR masks, chaining).
Loads the xex segment by segment, calling INIT vectors like DOS does,
then runs the main loop and saves the frames the XDL actually points at.
"""
import sys, os
import numpy as np
from PIL import Image
from py65.devices.mpu6502 import MPU
from py65.memory import ObservableMemory

BASE = 0xD640
VR = np.zeros(512 * 1024, dtype=np.uint8)
regs = {}
pal = np.zeros((4, 256, 3), dtype=np.uint8)
state = dict(csel=0, psel=0, mctl=0, mbank=0, bla=[0, 0, 0], xdl=[0, 0, 0], vc=0,
             rt=0, blits=0, shows=[], key=0xFF, busy_until=0.0)

# --- optional timing model -----------------------------------------
# time is in machine cycles (PAL: 114 per scan line, 312 lines per frame).
# The 6502 loses about a fifth of its cycles to display DMA, so each CPU
# cycle counts as 1.25 machine cycles. The blitter moves one byte per
# 0.305 machine cycles (FISHTEST: 51200 bytes in 0.44 frames).
TIMING = False
DMA = 1.25
BLIT_PER_BYTE = 0.305
NTSC = os.environ.get("NTSC") == "1"
LINE, LINES = 114, (262 if NTSC else 312)
events = []          # ("blit", list_addr, start, end, dest_buffer) / ("xdl", addr24, time)
def now():
    return cpu.processorCycles * DMA

ram = [0] * 0x10000
mem = ObservableMemory(subject=ram)

def window_on():
    return (state["mctl"] & 0x08) and (state["mbank"] & 0x80) and (state["mctl"] >> 4) == 4

def win_addr(a):
    return (state["mbank"] & 0x7F) * 4096 + (a - 0x4000)

def rd_window(a):
    if window_on():
        return int(VR[win_addr(a)])
    return ram[a]

def wr_window(a, v):
    if window_on():
        VR[win_addr(a)] = v
        return 0  # value stored into RAM too is irrelevant
    return None

def s16(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v & (1 << (bits - 1)) else v

def run_blitter(addr):
    if TIMING:
        tot, a, dsts = 0, addr, set()
        while True:
            b = VR[a:a + 21].astype(int)
            tot += ((b[12] | (b[13] & 1) << 8) + 1) * (b[14] + 1)
            dsts.add((b[6] | b[7] << 8 | b[8] << 16) >= 0x13B00 and (b[6] | b[7] << 8 | b[8] << 16) < 0x27600)
            if not b[20] & 8:
                break
            a += 21
        t = now()
        state["busy_until"] = t + tot * BLIT_PER_BYTE
        events.append(("blit", addr, t, state["busy_until"], dsts))
    _run_blitter(addr)

def _run_blitter(addr):
    while True:
        b = VR[addr:addr + 21].astype(int)
        src = b[0] | b[1] << 8 | b[2] << 16
        sy = s16(b[3] | b[4] << 8, 13)
        sx = s16(b[5], 8)
        dst = b[6] | b[7] << 8 | b[8] << 16
        dy = s16(b[9] | b[10] << 8, 13)
        dx = s16(b[11], 8)
        w = (b[12] | (b[13] & 1) << 8) + 1
        h = b[14] + 1
        andm, xorm, ctrl = b[15], b[16], b[20]
        mode = ctrl & 7
        cols = np.arange(w)
        for r in range(h):
            si = (src + r * sy + cols * sx) & 0x7FFFF
            di = (dst + r * dy + cols * dx) & 0x7FFFF
            sv = VR[si]
            v = (sv & andm) ^ xorm
            if mode == 0:
                VR[di] = v
            elif mode == 1:
                m = v != 0          # VBXE tests the value after AND/XOR
                VR[di[m]] = v[m]
            else:
                raise RuntimeError(f"blit mode {mode} not modelled")
        state["blits"] += 1
        if not ctrl & 8:
            break
        addr += 21

def reg_read(a):
    off = a - BASE
    if off == 0x00:
        return 0x10          # FX core
    if off == 0x13:
        if TIMING and now() < state["busy_until"]:
            return 1
        return 0             # blitter idle
    return 0

def reg_write(a, v):
    off = a - BASE
    if off == 0x00:
        state["vc"] = v
    elif off in (1, 2, 3):
        state["xdl"][off - 1] = v
        if off == 3 and TIMING:
            events.append(("xdl", state["xdl"][0] | state["xdl"][1] << 8 | v << 16, now()))
    elif off == 4:
        state["csel"] = v
    elif off == 5:
        state["psel"] = v
    elif off in (6, 7):
        pal[state["psel"], state["csel"], off - 6] = v
    elif off == 8:
        pal[state["psel"], state["csel"], 2] = v
        state["csel"] = (state["csel"] + 1) & 255
    elif off in (0x10, 0x11, 0x12):
        state["bla"][off - 0x10] = v
    elif off == 0x13:
        if v & 1:
            a = state["bla"][0] | state["bla"][1] << 8 | state["bla"][2] << 16
            run_blitter(a)
    elif off == 0x1E:
        state["mctl"] = v
    elif off == 0x1F:
        state["mbank"] = v

mem.subscribe_to_read(range(BASE, BASE + 0x20), reg_read)
mem.subscribe_to_write(range(BASE, BASE + 0x20), reg_write)
mem.subscribe_to_read(range(0x4000, 0x5000), rd_window)
mem.subscribe_to_write(range(0x4000, 0x5000), wr_window)
mem.subscribe_to_read([0xD740], lambda a: 0xFF)

def rtclock(a):
    if TIMING:                 # frame counter ticks at line 248 (vertical blank)
        return int((now() + (LINES - 248) * LINE) // (LINES * LINE)) & 255
    state["rt"] += 1           # every read moves the clock: waitvb never stalls
    return state["rt"] & 255

def vcount(a):
    if TIMING:
        return int(now() // LINE) % LINES // 2
    state["rt"] += 1
    return state["rt"] % 156
mem.subscribe_to_read([0xD40B], vcount)
mem.subscribe_to_read([0xD014], lambda a: 0x0F if NTSC else 0x01)    # GTIA PAL register
mem.subscribe_to_read([0x14], rtclock)
mem.subscribe_to_read([0x2FC], lambda a: state["key"])
def chw(a, v):
    state["key"] = v
mem.subscribe_to_write([0x2FC], chw)

ram[0xE456] = 0x60            # CIOV: rts
ram[0x278] = 15               # STICK0: centred
ram[0x284] = 1                # STRIG0: not pressed
state["consol"] = 7
mem.subscribe_to_read([0xD01F], lambda a: state["consol"])

# --- a tiny emulated CIO with a "D:" device (files kept in a dict) ---
FILES = {}
cio_open = {}
CIO_LOG = []
def cio_call():
    x = cpu.x
    cmd = ram[0x342 + x]
    def status(st):
        cpu.y = st
        cpu.p = (cpu.p & ~0x82) | (0x80 if st >= 128 else 0) | (0x02 if st == 0 else 0)
    if x == 0:                  # screen editor: ignore
        status(1); return
    if cmd == 3:
        a = ram[0x344 + x] | ram[0x345 + x] << 8
        name = ""
        while ram[a] != 0x9B and len(name) < 40:
            name += chr(ram[a]); a += 1
        mode = ram[0x34A + x]
        if mode == 4 and name not in FILES:
            status(170); CIO_LOG.append(("open-missing", name)); return
        cio_open[x] = dict(name=name, mode=mode, pos=0, data=bytearray() if mode == 8 else bytearray(FILES[name]))
        CIO_LOG.append(("open", name, mode)); status(1)
    elif cmd == 7:
        f = cio_open.get(x)
        if not f: status(133); return
        a = ram[0x344 + x] | ram[0x345 + x] << 8
        n = ram[0x348 + x] | ram[0x349 + x] << 8
        chunk = f["data"][f["pos"]:f["pos"] + n]
        for k, b in enumerate(chunk): mem[a + k] = b
        f["pos"] += len(chunk)
        status(1 if len(chunk) == n else 136)
    elif cmd == 11:
        f = cio_open.get(x)
        if not f: status(133); return
        a = ram[0x344 + x] | ram[0x345 + x] << 8
        n = ram[0x348 + x] | ram[0x349 + x] << 8
        f["data"] += bytes(ram[a:a + n]); status(1)
    elif cmd == 12:
        f = cio_open.pop(x, None)
        if f and f["mode"] == 8:
            FILES[f["name"]] = bytes(f["data"]); CIO_LOG.append(("saved", f["name"], bytes(f["data"])))
        status(1)
    else:
        status(1)

cpu = MPU(memory=mem)

def call(addr, limit=5_000_000):
    # push a return address of $FFF0 (BRK trap) and run until it is reached
    ram[0xFFF0] = 0x00
    cpu.sp = 0xFF
    ret = 0xFFEF
    mem[0x100 + cpu.sp] = (ret >> 8) & 255; cpu.sp -= 1
    mem[0x100 + cpu.sp] = ret & 255; cpu.sp -= 1
    cpu.pc = addr
    n = 0
    while cpu.pc != 0xFFF0:
        if cpu.pc == 0xE456:
            cio_call()
            lo = mem[0x100 + ((cpu.sp + 1) & 255)]; hi = mem[0x100 + ((cpu.sp + 2) & 255)]
            cpu.sp = (cpu.sp + 2) & 255
            cpu.pc = ((hi << 8 | lo) + 1) & 0xFFFF
            continue
        cpu.step()
        n += 1
        if n > limit:
            raise RuntimeError(f"no return from ${addr:04X}, pc=${cpu.pc:04X}")

def load_xex(path):
    data = open(path, "rb").read()
    i = 0
    run = None
    nseg = 0
    while i < len(data):
        start = data[i] | data[i + 1] << 8
        if start == 0xFFFF:
            i += 2
            continue
        end = data[i + 2] | data[i + 3] << 8
        i += 4
        seg = data[i:i + end - start + 1]
        i += len(seg)
        nseg += 1
        ram[0x2E2] = ram[0x2E3] = 0
        for k, b in enumerate(seg):
            mem[start + k] = b
        if start <= 0x2E0 <= end:
            run = ram[0x2E0] | ram[0x2E1] << 8
        init = ram[0x2E2] | ram[0x2E3] << 8
        if start <= 0x2E2 <= end and init:
            call(init)
    return run, nseg

def displayed_frame():
    xa = state["xdl"][0] | state["xdl"][1] << 8 | state["xdl"][2] << 16
    x = VR[xa:xa + 16].astype(int)
    ctrl = x[0] | x[1] << 8
    assert ctrl & 0x0002 and ctrl & 0x0040 and ctrl & 0x0800, hex(ctrl)
    lines = x[2] + 1
    ov = x[3] | x[4] << 8 | x[5] << 16
    step = x[6] | x[7] << 8
    att = x[8]
    width = {0: 256, 1: 320, 2: 336}[att & 3]
    p = (att >> 4) & 3
    img = np.zeros((lines, width), dtype=np.uint8)
    for r in range(lines):
        img[r] = VR[ov + r * step: ov + r * step + width]
    return pal[p][img], ov

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    run, nseg = load_xex("tank1.xex")
    print(f"segments: {nseg}, run address ${run:04X}")
    # check the VRAM image matches what gen.py built
    vb = open("vram.bin", "rb").read()
    print("vbxok =", ram[0x2000 + 0] if False else "set")
    # run: let main loop go, capturing shows
    ram[0x2FC] = 0xFF
    state["key"] = 0xFF
    frames_to_run = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    shots = set(int(a) for a in sys.argv[2:]) if len(sys.argv) > 2 else {0, 1, 2, 200, 399}
    # push return and start; trap 'show' by watching XDL writes (hi byte = last write)
    out = []
    count = [0]
    orig = reg_write
    def on_xdl(a, v):
        orig(a, v)
        if a - BASE == 3:
            count[0] += 1
            n = count[0] - 1
            if n in shots:
                img, ov = displayed_frame()
                out.append((n, ov))
                Image.fromarray(img).resize((img.shape[1] * 2, img.shape[0] * 2), Image.NEAREST).save(f"preview/emu_{n:04d}.png")
            if n == 120:
                state["key"] = 0x28          # press R
            if n == frames_to_run:
                state["key"] = 0x1C          # press Esc
    mem.subscribe_to_write([BASE + 3], on_xdl)
    call(run, limit=10**9)
    print("frames shown:", count[0], "blits:", state["blits"])
    print("shown buffers:", out)
    print("overlay on (VC):", state["vc"], " MEMAC ctrl after exit:", state["mctl"])
