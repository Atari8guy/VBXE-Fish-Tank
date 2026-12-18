# VBXE Fish Tank Simulator — Design Document

Nov 11, 2026 · Brett

> This is the original design plan, written before the build. The finished program differs in places (the management page is a VBXE overlay panel, 1 to 7 fish, settings saved only from the Save row); see the README for what FISHTANK.XEX actually does.

## Overview

An ambient aquarium for the Atari 8-bit with VBXE: animated fish swim around rocks, coral and a sunken pirate ship they can enter and leave. The user chooses how many fish, which species, and the rock colour.

- **Target:** any Atari 8-bit with VBXE and 64K. All art lives in the VBXE's 512KB, which sets the content limit. Disk-based, MyDOS and SpartaDOS X compatible.
- **Design goal:** the tank should look alive at a glance, with fish that behave differently by species, using the VBXE blitter and palette instead of the 6502 for drawing. Realism comes first: the highest resolution that keeps 256 colours, smooth animation and believable movement.
- **Scope:** an ambient toy only. No hunger, growth, breeding or fish deaths; feeding is just something fun to watch.

## User options

All options are set on the tank management page. Press Select to open it from the tank, and Select again to go back. Settings are saved to a small config file on disk so the tank comes back the same way next time.

| Option | Values | How it is implemented |
| --- | --- | --- |
| Number of fish | 3 to 7 fish, plus an optional school of 5 neon tetras (12 max) | Fish table entries enabled or disabled |
| Fish types | Pick count per species | Species ID per fish table entry |
| Fish colour variant | Per species, 2–4 variants | Palette range per variant, same sprite sheet |
| Rock colour | Grey, sandstone, red, dark slate, etc. | Rock/arch colour and gravel colour are separate options; each rewrites its own palette range, no redraw |
| Coral set | On/off, or 2–3 layouts | Baked into background; layout = which background image loads |
| Pirate ship | Centrepiece: pirate ship or rock arch (one or the other), left or right, or none | Ship composed into the background at start-up; waypoints and obstacle grid per position |
| Lighting | Day, dusk, night | Palette fade tables |
| Bubbles | On/off | PMG bubbles |
| Sound | On/off, volume | POKEY ambient loop |

The management page runs in ANTIC text mode with the overlay switched off. The tank pauses while it is open and rebuilds with the new settings when you return.

## Display architecture

The tank uses the VBXE SR overlay in wide mode (336×240, 256 colours, 1 byte per pixel), double-buffered, with the blitter doing all drawing. This is the highest resolution that keeps 256 colours; HR mode doubles the width but drops to 16 colours, which would cost more realism than it gains. Keep important art away from the outer 8 pixels in case a TV crops the edges.

- **Double buffering:** two 80,640-byte screen buffers in VRAM. As soon as a buffer is finished, its XDL address is written while the beam is still in the visible picture (before line 236), because real VBXE hardware takes the new address at the end of the picture; drawing into the other buffer starts only once vertical blank begins. If a frame finishes too late, the flip waits a frame. (Writing the address after vertical blank works in Altirra but flickers on real hardware.)
- **Redraw per frame:** copy the whole clean background into the back buffer, then blit the fish in depth order. No dirty-rectangle bookkeeping.
- **Full-background copy:** measured with FISHTEST at 0.44 frames for 320×160 (PAL, real hardware), so about 0.7 frames for the full 336×240 screen.
- **Frame rate:** 50 fps (PAL) / 60 fps (NTSC), updating every VBI. The background copy takes about 14 ms. On PAL that leaves about 6 ms per frame, roughly 100 blits of a 32×16 fish; on NTSC about 2.7 ms, roughly 45 blits. Both cover 12 fish plus the ship front layer and foreground coral, but NTSC is the tight case.
- **Blit lists:** build each frame's blits as a chained list in VRAM and start the blitter once, so the 6502 can do the AI for the next frame while it runs.

**VRAM memory map (512KB)**

| Range | Size | Contents |
| --- | --- | --- |
| $00000–$13AFF | 78.75KB | Screen buffer A (336×240) |
| $13B00–$275FF | 78.75KB | Screen buffer B |
| $27600–$3B0FF | 78.75KB | Clean background (rocks, sand, coral, ship back layer composed in at start-up) |
| $3B100–$7EFFF | \~271KB | Sprite sheets: fish frames, ship front layer, foreground coral, food |
| $7F000–$7FFFF | 4KB | XDL and blit lists |

Art is loaded into VRAM from disk at start-up through the MEMAC window, so 6502 RAM only holds code, the fish table, the obstacle grid and lookup tables.

## Layering and the pirate ship

The ship is split into a back half (baked into the background) and a front layer blitted every frame, so fish can be drawn between them and appear to be inside.

*Diagram: The ship front layer is what lets fish swim inside the ship (draw order · 6 layers, front at the top)*

- **Depth sort:** each fish has a depth byte. An insertion sort puts the fish in draw order each frame; since order barely changes between frames, it's nearly free.
- **Two fish groups:** fish flagged "inside/behind ship" are drawn before the ship front layer, all others after it.
- **Entering and leaving:** store the ship's door and porthole positions as waypoints. A fish in the Visit ship state heads to an entry waypoint, its flag switches to inside as it crosses, and it leaves through an exit waypoint where the flag switches back. No pixel collision checks are needed.
- **Ship interior:** a simple obstacle region in the grid keeps fish from swimming through the inside walls.
- **Art rule:** the ship front layer must use colour 0 (transparent) wherever a fish inside should show through: open doors, portholes, broken planks.

**Ship placement (left, right, or none):** keep the base background art without the ship, and leave clear sand at both ship positions. At start-up, blit the ship's back half into the clean background copy at the chosen side, and load that side's waypoints and obstacle cells. With no ship, the Visit ship state is turned off and shy fish hide among the rocks instead. Ship art is drawn once and mirrored by the blitter for the other side.

## Palette plan

Colour options and lighting effects all come from rewriting palette entries, so none of them cost any redrawing. That only works if every art asset sticks to fixed palette ranges, decided before any art is made.

| Index | Count | Use | Changed by |
| --- | --- | --- | --- |
| 0 | 1 | Transparent (blitter skip colour) | — |
| 1–31 | 31 | Water and background blues; a sub-range cycles for shimmer | Shimmer cycle, lighting |
| 32–63 | 32 | Sand and gravel | Lighting |
| 64–95 | 32 | Rocks | Rock colour option, lighting |
| 96–127 | 32 | Coral and plants; a few entries reserved for night glow | Lighting |
| 128–159 | 32 | Pirate ship, treasure chest | Lighting |
| 160–255 | 96 | Fish: 6 blocks of 16, one per species or colour variant | Fish colour option, lighting |

- **Rock colour:** each rock colour option is a stored 32-entry table copied into indices 64–95.
- **Fish colour variants:** a species' sprite is drawn using its own 16-entry block. A variant is either a second block (costs palette space) or a recolouring of the same block (all fish of that species change together). Decide per species.
- **Shimmer:** rotate 4–8 water entries every few frames to fake moving light on the sand.
- **Lighting:** keep a master palette in 6502 RAM and write a scaled copy during vertical blank for dusk/night fades. Glow entries are left bright at night.
- **Budget check:** 96 fish entries allow about 6 distinct fish palettes. All seven species fit, because the crab shares the clownfish block.

## Fish species and sprites

Species are data-driven: each one is a row of traits plus a sprite sheet, so adding a species means new art and one table entry, not new code.

**Starter species (proposed)**

| Species | Size (px) | Speed | Depth band | Schools | Shyness | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Neon tetra | 16×8 | Fast, darting | Mid | Yes | High | Optional school of exactly 5 |
| Clownfish | 32×18 | Medium | Mid, near coral | No | Medium | Hangs around coral |
| Angelfish | 32×40 | Slow, gliding | Mid to high | No | Low | Tall sprite, good for depth |
| Blue tang | 40×24 | Medium | Any | Loose | Low | Large, eye-catching |
| Catfish | 48×14 | Slow | Bottom only | No | Medium | Follows the sand line |
| Pufferfish | 32×24 | Slow | Mid | No | High | Hides in the ship often |
| Crab | 24×14 | Slow | Bottom only | No | High | Walks the sand; uses the clownfish colours |

**Frames per species**

- Swim cycle: 6–8 frames (tail and fin movement), for smooth, realistic motion.
- One facing only: the blitter mirrors a sprite with a negative source step X (confirmed by FISHTEST).
- Turn: 2–3 frames, played when the direction changes.
- Optional distance size: one smaller pre-drawn set for fish further back, since blitter zoom only works in whole multiples.

Rough size per species: about (8 + 3) frames × a 40×24 cell ≈ 10KB, or 20KB with a far-distance set. Seven species fit easily in the \~271KB sprite area.

## Fish behaviour

Each fish runs a small state machine, with species traits deciding how long it stays in each state and how it moves. Most of the realism comes from this, not from the art.

**States**

- **Wander:** pick a target point inside the species' depth band and drift toward it.
- **Hover:** stop, bob gently on a sine table, then pick a new target.
- **Turn:** play the turn frames before reversing direction.
- **School:** follow a leader at a fixed offset plus some jitter (schooling species only).
- **Visit ship:** go to the ship's entry waypoint, pass inside, leave by an exit waypoint. Shy species do this more.
- **Feed:** head for the nearest food flake; return to Wander when it's eaten or it sinks out of reach.
- **Startled:** after a glass tap, dart away fast for a short time, then calm back down to Wander.

**Fish table entry (per fish, in 6502 RAM)**

| Field | Bytes | Notes |
| --- | --- | --- |
| X, Y position | 4 | 8.8 fixed point |
| X, Y velocity | 2 | Signed, fractional |
| Target X, Y | 2 | Coarse (grid units) |
| Species, colour variant | 2 | Index into species table |
| State, state timer | 2 |  |
| Facing, anim frame, anim timer | 3 |  |
| Depth | 1 | Draw-order sort key; also marks inside/outside ship |
| Leader | 1 | Fish index when schooling, else $FF |
| Previous rectangle (×2 buffers) | 8 | Not needed with full-background copy; drop |

About 17 bytes per fish without the rectangle fields, so even 32 fish fit in under 600 bytes.

**Movement and collisions**

- Velocities ease toward the target (accelerate, then slow on approach) instead of moving at constant speed. This matters more than anything else for looking natural.
- Obstacles: a coarse 40×30 byte grid (8×8 pixel cells) marks rocks, coral and ship walls. Each fish checks one cell ahead per frame and steers away.
- Spread the AI work: update a third of the fish's decisions each frame and move all of them every frame.

## Ambient effects and sound

The ambient effects run on the Atari's own hardware (PMG, XDL, POKEY), so they cost no blitter time.

- **Bubbles:** players and missiles over the overlay, rising from an airstone or the treasure chest. Each one wobbles sideways on a sine table and is recycled at the surface. Set the overlay/PMG priority so the bubbles draw in front.
- **Surface ripple:** in the XDL, give each scanline of the top band of water its own overlay address, offset by 0–2 bytes from a moving sine table. That shifts each line by a pixel or two and makes a wavy surface.
- **Shimmer and lighting:** palette effects (see Palette plan).
- **Coral and plant sway:** 2–3 frame animations blitted every few frames, only for a few foreground pieces.
- **Sound:** a quiet POKEY filtered-noise hum for the filter, random bubble blips, and a short sound when food drops. All off by default, switched on in the menu.

## Interaction and controls

Interaction stays light: the tank is mainly something to watch, with a few ways to get a reaction from the fish.

| Input | Action |
| --- | --- |
| Joystick or ST mouse, move | Moves a small pointer (a player sprite) along the top of the tank |
| Fire / left button | Drops a few food flakes, which sink slowly; nearby fish switch to Feed |
| Space | Taps the glass; every fish goes Startled |
| L | Cycles lighting (day, dusk, night) |
| Select | Opens the tank management page; Select again returns to the tank |

- **Attract/screensaver mode:** with no input for a set time, hide the pointer and run indefinitely.
- **Food limit:** cap flakes at about 8 at once so the fish don't spend all their time feeding.

## Hardware limits and performance budget

Blitter time is not the limit: FISHTEST measured 333 blits of a 32×16 fish per PAL frame. With at most 12 fish in the tank, neither the blitter nor the 6502 will be a limit.

**Per-frame work**

- Background restore: one full-screen copy, about 0.7 frames.
- Fish draw: one blit per fish, plus ship front layer and foreground coral pieces that overlap a fish.
- 6502: AI, depth sort (insertion sort, 16 entries at most, nearly sorted each frame), building the blit list.

**VBXE limits to design around**

| Limit | Consequence | Workaround |
| --- | --- | --- |
| No alpha blending | No real translucency, no light falling on fish | Bake light shafts into background; shimmer by palette |
| Mirroring works (tested) | One facing per sprite is enough | Negative source step X (step Y flips vertically) |
| Zoom in whole multiples only | No smooth scaling with depth | Pre-drawn near/far size sets |
| No rotation | No tilting fish when they climb or dive | Optional extra up/down-angled frames for a few species |
| One overlay palette set for the tank | 96 entries for all fish colours | Share palette blocks between species (see Palette plan) |

If NTSC runs over budget, redraw only the foreground pieces a fish actually overlaps, then fall back to 30 fps on NTSC only.

## Milestones and open questions

The first milestone tests the two riskiest parts, the two-layer ship and the blitter budget, before any further art is made.

1. **Tech demo:** static background, one species swimming through the ship's two layers, double buffering, rock colour palette swap. Mirroring and blitter speed are already confirmed by FISHTEST.
2. **Behaviour:** full state machine, obstacle grid, schooling, 3 species.
3. **Tank dressing:** bubbles (PMG), surface ripple (XDL), shimmer, lighting fades, sound.
4. **Options:** management page on Select, all 7 species, tetra school, config saved to disk.
5. **Interaction:** pointer, feeding, glass tap, attract mode.
6. **Polish and release:** PAL/NTSC timing, testing on real VBXE hardware and in Altirra.

**Decided**

- Ambient toy only; no simulation layer.
- Fish: 3 to 7, plus an optional school of 5 neon tetras (12 max).
- Species: neon tetra, clownfish, angelfish, blue tang, catfish, pufferfish, crab. The crab uses the clownfish colours, so 6 palette blocks cover all 7.
- Realism first: 336×240 wide mode with 256 colours, 50 fps (60 on NTSC), 6–8 frame swim cycles.
- Memory: base 64K machine; the VBXE's 512KB holds all art and is the content limit.
- Centrepiece: pirate ship (aquarium-ornament style) or a large rock arch, one or the other, on the left or right, or none. The arch uses the rock colour option. Fish can swim in front of the arch, through its opening, or behind it (seen only through the far opening).
- Management page: Select opens it, Select again returns to the tank.
- Sprites: one facing only; the blitter mirrors them (FISHTEST: H-flip and V-flip pass).
- Redraw: full-background copy every update, no dirty rectangles. The ship front layer and foreground coral are baked into that copy; only the pieces overlapping a fish are blitted again (about 82KB per frame, \~14 ms) (FISHTEST: 0.44 frames per 320×160 copy, 333 fish blits per PAL frame).

**Open questions**

None right now. Milestone 1 (TANK1.XEX) runs on real hardware, with the centrepiece option. Milestone 2 (TANK2.XEX) is built: 8 fish (2 clownfish, 1 blue tang, 5 neon tetras) with on-board behaviour (wander, hover, school, coral hiding, centrepiece visits in three depths), and gravel that follows the rock colour. It uses about 15,000-17,600 6502 cycles per frame. Milestone 3 (TANK3.XEX) is built: player bubbles from an airstone (overlay priority $F0 so players are in front), a 16-line rippled surface band through per-line XDL addresses, rotating glints, day/dusk/night with fades (coral glows at night), and POKEY hiss, hum and bubble blips (M). The ANTIC playfield is switched off, which frees CPU time: about 22,000 6502 cycles per frame. Confirmed on real hardware (bubbles in front, positions right, overlay fine with the playfield off). Next: milestone 4 (management page, remaining four species). Later: compress the art (file is about 228KB).
