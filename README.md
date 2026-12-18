# VBXE Fish Tank

An ambient aquarium for Atari 8-bit computers with a VBXE card. Fish swim around rocks, coral and a sunken pirate ship (or a rock arch) that they swim into and out of. Feed them, tap on the glass, or leave it running through a slow day and night.

![The settings page over the tank](fishtank_panel.png)

## Running it

- **Needs:** an Atari 8-bit with VBXE (FX core) and 64K. PAL or NTSC.
- **Load:** `FISHTANK.XEX` from DOS or the FujiNet XEX launcher (tested with SpartaDOS X and FujiNet).
- **Settings file:** `D:FISHTANK.CFG`, written only when you choose **Save settings** on the settings page, and loaded at start-up.

## Keys

| Key | Does |
| --- | --- |
| SELECT | Open / close the settings page (joystick or arrow keys to choose and change, fire or RETURN on **Save settings** to save) |
| F or fire | Feed the fish |
| T or space | Knock on the glass |
| S | Centrepiece: pirate ship, rock arch, none |
| L | Centrepiece on the left / right |
| R | Rock and arch colour |
| G | Gravel colour |
| D | Lighting: day, dusk, night, auto (slow day-night cycle, food each morning) |
| B | Bubbles on / off |
| M | Sound on / off |
| Esc | Back to DOS |

## What's in the tank

- **Fish:** clownfish, blue tang, angelfish, pufferfish, catfish and crab (1 to 7 in all), plus an optional school of 5 neon tetras.
- **Display:** 336×240 in 256 colours, drawn by the VBXE blitter at 50 fps (PAL) or 60 fps (NTSC), double-buffered.
- **Effects:** rippling surface, shimmering light, player/missile bubbles, lighting fades, coral that glows at night, POKEY bubble and knock sounds.

## Building from source

Everything is in `src/`.

```
python3 gen.py                      # art, palette, tables and the packed VRAM image (numpy, Pillow, scipy)
mads fishtank.asm -o:FISHTANK.XEX
```

`gen.py` writes `tables4.inc`, `vramload4.inc` and `vramlz.bin` (the packed art). Run it before assembling, or take `vramlz.bin` from `fishtank_source.zip`, which holds the complete set of build files; either way the result matches the released `FISHTANK.XEX` byte for byte. It needs the DejaVu Sans font (`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`).

Checks (they run the program in a small Python 6502/VBXE emulator, `emu.py`, built on py65):

```
python3 check5.py session|reload|feed|auto|long     # every frame compared with a reference picture
DMA=1.12 [NTSC=1] [FULL=1] [FEED=1] python3 timing2.py FISHTANK.XEX 400   # frame rate and tearing
```

## Files

| Path | What |
| --- | --- |
| `FISHTANK.XEX` | The program |
| `src/fishtank.asm` | 6502 source (MADS) |
| `src/gen.py`, `src/lz.py` | Art and table generator; the packer for the VRAM image |
| `src/tables4.inc`, `src/vramload4.inc` | Generated files used by the build (`vramlz.bin` is generated too) |
| `fishtank_source.zip` | The full source set as released, including `vramlz.bin` |
| `src/emu.py`, `src/check5.py`, `src/timing2.py` | Emulator and test scripts |
| `docs/DESIGN.md` | The original design document |
| `fishtank_panel.png` | Screenshot of the settings page |

Written with Claude (AI-assisted).
