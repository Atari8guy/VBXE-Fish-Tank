; ------------------------------------------------------------------
; FISHTANK.XEX - VBXE fish tank for the Atari 8-bit (final, milestone 6)
;
; Milestone 6:
;   - the VRAM image is packed (lz.py) and unpacked into VBXE memory by
;     the loader, 4K at a time: the file is about a third of the size
;   - NTSC: detected from GTIA; the picture runs at up to 60 Hz while the
;     fish, bubbles, lighting and clock keep their 50 Hz pace
;   - a hovering fish that finds itself on top of another moves on;
;     fish waiting under food wait at different depths
;
; Milestone 5:
;   - feeding (F or fire): six flakes float, sink and settle on the
;     gravel; each fish claims its own flake; bottom dwellers eat what
;     reaches the gravel
;   - knock on the glass (T or space): fish in the open dart away
;   - lighting Auto: day, dusk, night, dawn, with breakfast each morning
;   - settings are saved only from the Save settings row on the page
;   - sound: bubble blips, the knock and a plop for food
;
; Milestone 4:
;   - SELECT opens a settings panel drawn over the tank (fish pause, the
;     water keeps moving); joystick or arrow keys to choose and change,
;     SELECT again to close
;   - seven species: clownfish, blue tang, neon tetras (school of 5),
;     angelfish, pufferfish, catfish and crab; 1 to 7 fish plus the school
;   - bubbles can be switched off
;
; Milestone 3 (tank dressing):
;
;   - bubbles: a stream from the airstone, drawn with the four players
;     (in front of the overlay); each bubble wobbles inside its byte
;   - surface ripple: the top 16 lines each get their own start address
;     in the XDL, offset 0-4 px from a moving sine table
;   - shimmer: the 8 glint colours on the surface rotate
;   - lighting: day, dusk, night with a gradual fade; coral glows at night
;   - sound: bubble blips (POKEY)
;
; Milestone 2 behaviour (unchanged):
;
;   - 8 fish: 2 clownfish, 1 blue tang, a school of 5 neon tetras
;   - each fish runs a small state machine on the 6502:
;       MOVE   - swim to a target with eased steering
;       HOVER  - pause and bob in place
;       FOLLOW - school members keep station on the lead tetra
;     and picks its next target: a random spot in its depth band,
;     hiding by the foreground coral, or a visit to the centrepiece
;   - visits: through the ship's bow hole, past the window and out of
;     the stern hole; behind the arch, into its opening and out to the
;     front. Routes are mirrored when the centrepiece is on the left.
;   - three depths: in front, inside/through, behind. Fish change depth
;     only at route points checked by gen.py to be invisible.
;   - the blit list is built fresh every frame; the 6502 works on the
;     next frame while the blitter draws the current one
;
; Keys:  S   = centrepiece: pirate ship, rock arch, none
;        L   = centrepiece on the left / right
;        R   = rock and arch colour (grey, sandstone, red, slate)
;        G   = gravel colour (grey, sandstone, red, slate)
;        D   = day / dusk / night / auto (a slow day-night cycle, food each morning)
;        F or fire = feed the fish
;        T or space = tap on the glass
;        M   = sound on / off
;        B   = bubbles on / off
;        SELECT = management page
;        Esc = back to DOS
;
; Build:  python3 gen.py
;         mads tank4.asm -o:tank4.xex
; ------------------------------------------------------------------

RTCLOK  = $12
ATRACT  = $4D
CRSINH  = $2F0
COLOR4  = $2C8
CH      = $2FC
RANDOM  = $D20A
VCOUNT  = $D40B         ; scan line / 2
LATEV   = 118           ; after line 236 a new display address may miss this frame
VBLV    = 126           ; line 252: in vertical blank on PAL and NTSC
CIOV    = $E456
ICCOM   = $342
ICBAL   = $344
ICBLL   = $348

; VBXE register offsets from base ($D640 or $D740), used as (vbx),y
VC      = $00
XDLA    = $01
CSEL    = $04
PSEL    = $05
CR      = $06
CG      = $07
CB      = $08
BLA     = $10
BLGO    = $13
MCTL    = $1E
MBANK   = $1F

WIN     = $4000         ; MEMAC window, 4K

KEY_R   = $28
KEY_G   = $3D
KEY_D   = $3A
KEY_M   = $25
KEY_B   = $15
KEY_UP  = $0E
KEY_DN  = $0F
KEY_LT  = $06
KEY_RT  = $07
KEY_RET = $0C
STICK0  = $278
STRIG0  = $284
CONSOL  = $D01F
ICBAH   = $345
ICBLH   = $349
ICAX1   = $34A
ICAX2   = $34B
SET     = $7650         ; settings (what the config file holds)
SVST    = SET+NSET      ; save row status: 0 ready, 1 saved, 2 disk error
CFGBUF  = $7660         ; 3-byte header + settings
changed = $7680
firep   = $7681
wasm    = $7682         ; page was open at the top of this pass
PANELL  = $F8           ; panel blit list at LISTV + $800 (page $F8 of bank 7)

; Atari hardware for bubbles and sound
SDMCTL  = $22F
GPRIOR  = $26F
PCOLR0  = $2C0
HPOSP0  = $D000
SIZEP0  = $D008
GRACTL  = $D01D
PMBASE  = $D407
AUDF1   = $D200
AUDC1   = $D201
AUDF2   = $D202
AUDC2   = $D203
AUDF3   = $D204
AUDC3   = $D205
AUDCTL  = $D208
SKCTL   = $D20F
PMMEM   = $7800         ; player/missile memory (single-line), players at +$400
PMOFS   = 8             ; overlay line 0 is scan line 8
NBUB    = 8
KEY_S   = $3E
KEY_L   = $00
KEY_ESC = $1C

ST_MOVE   = 0
ST_HOVER  = 1
ST_FOLLOW = 2
ST_FEED   = 3             ; heading for a food flake
NFLK      = 8             ; food flakes at once
KEY_F   = $38
KEY_T   = $2D
KEY_SP  = $21
AUDF4   = $D206
AUDC4   = $D207
F_FOOD  = $72B0         ; flake this fish is after
F_HUN   = $72C0         ; flakes it still wants
K_ACT   = $72D0         ; flake: 0 none, 1 floating, 2 sinking, 3 on the gravel
K_XL    = $72D8
K_XH    = $72E0
K_Y     = $72E8
K_YF    = $72F0
K_T     = $72F8         ; float time / resting depth / time left on the gravel
K_VAR   = $7690         ; which flake picture
K_SP    = $7698         ; sink speed (1/256 px a frame)
K_OWN   = $76A0         ; fish that has claimed it ($FF = nobody)
nfl     = $7683         ; flakes in the water
feedreq = $7684
tapreq  = $7685
tapt    = $7686         ; knock sound, frames left
aph     = $7687         ; auto lighting: phase 0 day, 1 dusk, 2 night, 3 dawn
atl     = $7688         ; seconds left in the phase
ath     = $7689
adiv    = $768A         ; frames into this second
elv     = $768B         ; lighting level in use (0 day, 1 dusk, 2 night)
fire0   = $768C         ; fire was down last frame
tpxl    = $768D         ; where the glass was tapped
tpxh    = $768E
ntsc    = $76A8         ; 1 on a 60 Hz machine
tick6   = $76A9         ; NTSC step credit (5 per vertical blank, 6 per step)
lastrt  = $76AB
skipf   = $76AA         ; this pass: nothing moves
PALREG  = $D014         ; GTIA: 1 = PAL, 15 = NTSC
CORALT    = 96          ; below this (and no visit), head for the coral

; --- zero page ----------------------------------------------------
vbx     = $80
bp      = $82           ; where the next BCB goes (in the window)
last    = $84           ; the BCB written last
buf     = $86           ; buffer whose list is being built
pending = $7630           ; a frame is being drawn and waits to be shown
shown   = $7631
rockn   = $7648
rockreq = $7632
cfg     = $7641
cent    = $7642           ; 0 ship, 1 arch, 2 none
side    = $7643           ; 0 right, 1 left
mirror  = $7644
visitor = $7645           ; fish on a visit, $FF = none
rng     = $D6           ; 2 bytes
fi      = $92           ; current fish
nb      = $93           ; BCBs emitted this frame
s0      = $94           ; emit: source
s1      = $95
s2      = $96
ssy     = $97           ; emit: source step Y
ssx     = $98           ; emit: source step X
d0      = $99           ; emit: destination
d1      = $9A
d2      = $9B
ew      = $9C           ; emit: width, height
eh      = $9D
fxl     = $9E           ; fish rectangle
fxh     = $9F
fy      = $A0
fw      = $A1
fh      = $A2
ix0     = $A3           ; 2 bytes
t0      = $A5           ; 2 bytes
u0      = $A7           ; 2 bytes
cw      = $A9
iy0     = $AA
t1      = $AB
chh     = $AC
m1      = $AD
m2      = $AE
prod    = $AF           ; 2 bytes
aP0     = $B1           ; axis: position (frac, lo, hi)
aP1     = $B2
aP2     = $B3
aV0     = $B4           ; axis: velocity 8.8
aV1     = $B5
aT0     = $B6           ; axis: target
aT1     = $B7
aVM0    = $B8           ; axis: max speed 8.8
aVM1    = $B9
aACC    = $BA
aNACC   = $BB
aD0     = $BC           ; axis: target - position (before the step)
aD1     = $BD
sgn     = $BE
mm0     = $BF
mm1     = $C0
des0    = $C1
des1    = $C2
e0      = $C3
e1      = $C4
tmp     = $C5
tmp2    = $C6
src     = $C7           ; 2 bytes
dpth    = $C9
spi     = $CA           ; species of the current fish
ddx0    = $CB           ; x distance kept for the arrival test
ddx1    = $CC
ccxl    = $CD           ; centre point for set_target
ccxh    = $CE
ccy     = $CF
rptr    = $D0           ; 2 bytes: route of the current centrepiece
rlen    = $D2
rebuilt = $7646
aGS     = $7647           ; axis: steering gain as a shift count (3 = d*8, 5 = d*32)
gravn   = $7649
gravreq = $7633
lmode   = $7634           ; 0 day, 1 dusk, 2 night
fcnt    = $7635           ; frame counter
swi     = $7636           ; palette sweep position (0 = idle when swon = 0)
swon    = $7637
rph     = $7638           ; ripple phase
gph     = $7639           ; glint phase
snd     = $763A           ; sound on
bt      = $763B           ; frames to the next bubble
blt     = $763C           ; blip time left
blf     = $763D           ; blip pitch
pR      = $E1           ; scale-table pointers for the current light
pG      = $E3
pB      = $E5
gR      = $E7
gG      = $E9
gB      = $EB
mp      = $ED           ; master palette pointer (2)
wp      = $EF           ; window pointer (2)
rp      = $F1           ; ripple row pointer (2)
v0      = $F3
v1      = $F4
v2      = $F5
pm      = $F6           ; player memory pointer (2)
; --- milestone 4 (zero page freed by moving counters to RAM)
eand    = $87           ; emit: AND mask
exor    = $88           ; emit: XOR mask
emode   = $89           ; emit: blit mode (0 copy, 1 skip colour 0)
nf      = $8A           ; number of fish
menu    = $8B           ; management page open
msel    = $8C           ; selected row
mtx     = $8D           ; text x (2)
mty     = $8F           ; text y
sptr    = $90           ; string pointer (2)
bub     = $D5           ; bubbles on
stkt    = $D8           ; stick repeat timer
stkl    = $D9           ; last stick direction
selp    = $DA           ; SELECT was down last frame
rowtmp  = $DB
dirty   = $DC           ; fish counts changed while the page was open
gi      = $DD
vtmp    = $DE
hilite  = $DF
bsh     = $763E           ; bubble: shift
bhh     = $763F           ; bubble: height
bcnt    = $7640

; --- fish arrays (16 bytes each, NFISH used) ----------------------
F_SP    = $7000
F_PXF   = $7010
F_PXL   = $7020
F_PXH   = $7030
F_PYF   = $7040
F_PYL   = $7050
F_VXL   = $7060
F_VXH   = $7070
F_VYL   = $7080
F_VYH   = $7090
F_TXL   = $70A0
F_TXH   = $70B0
F_TY    = $70C0
F_ST    = $70D0
F_TIM   = $70E0
F_RTE   = $70F0
F_DEP   = $7100
F_FACE  = $7110
F_TURN  = $7120
F_PHA   = $7130
F_LEAD  = $7140
F_OFX   = $7150
F_OFY   = $7160
F_VML   = $7170
F_VMH   = $7180
F_ACC   = $7190
D_XL    = $71A0         ; what is drawn this frame
D_XH    = $71B0
D_Y     = $71C0
D_FR    = $71D0
D_FC    = $71E0
D_DEP   = $71F0

; bubbles
B_ACT   = $7200
B_YF    = $7210
B_Y     = $7220
B_VL    = $7230
B_VH    = $7240
B_PH    = $7250
B_SZ    = $7260
B_PL    = $7270
B_ROW   = $7280         ; row drawn last frame ($FF = none)
B_HT    = $7290         ; height drawn last frame
F_PYH   = $72A0         ; y position high byte (0, or $FF when it went above the top)
MPAL    = $7300         ; master palette (what full daylight looks like), 768 bytes

; ==================================================================
        org $2000

start   lda vbxok
        bne go
        mwa #nfmsg ICBAL
        mwa #40 ICBLL
        mva #9 ICCOM
        ldx #0
        jmp CIOV

go      mva #1 CRSINH
        mwa #clrch ICBAL        ; clear the text screen under the overlay
        mwa #1 ICBLL
        mva #$0B ICCOM
        ldx #0
        jsr cioq
        mva #0 COLOR4

        ldx #NSET-1             ; settings: defaults, then the saved file
@       lda defset,x
        sta SET,x
        dex
        bpl @-
        jsr loadcfg
        jsr getset
        mva #0 rockreq
        sta gravreq
        sta fcnt
        sta rph
        sta gph
        sta blt
        mva #20 bt
        jsr initpal             ; master palette, daylight, written in full
        jsr initpm              ; bubbles
        jsr sndoff

        lda #LISTV/4096         ; frame lists stay mapped in the window
        jsr bank

        lda RANDOM
        ora #1
        sta rng
        lda RANDOM
        sta rng+1
        mva #$FF visitor
        mva #0 buf
        sta pending
        sta shown
        sta menu
        sta msel
        sta selp
        sta changed
        sta firep
        mva #15 stkl
        mva #1 fire0
        lda PALREG              ; which TV system?
        and #$0E
        beq @+
        lda #1
@       sta ntsc
        mva #0 tick6
        mva RTCLOK+2 lastrt
        mva #0 feedreq
        sta tapreq
        sta tapt
        sta nfl
        ldx #NFLK-1
@       sta K_ACT,x
        dex
        bpl @-
        jsr buildroster
        jsr initfish
        jsr setcfg
        mva #0 rebuilt

; --- main loop ----------------------------------------------------
; The blitter draws buffer B while the 6502 works out the next frame
; for buffer A; then B is shown and the roles swap.
loop    lda #0                  ; NTSC: the world moves on 5 of every 6
        sta skipf               ; vertical blanks, keeping its PAL (50 Hz) pace
        lda ntsc
        beq lg_x
        lda RTCLOK+2            ; vertical blanks since the last pass, x 5
        tax
        sec
        sbc lastrt
        stx lastrt
        sta tmp
        asl
        asl
        clc
        adc tmp
        clc
        adc tick6
        cmp #36                 ; (catch up at most 5 steps)
        bcc @+
        lda #35
@       cmp #6
        bcs @+
        inc skipf               ; not enough time has passed: stand still
        bcc lg_s
@       sbc #6
lg_s    sta tick6
lg_x    lda menu                ; fish pause while the page is open
        bne lmen
        lda skipf
        bne lbld
        lda feedreq
        beq @+
        mva #0 feedreq
        jsr feed
@       lda tapreq
        beq @+
        mva #0 tapreq
        jsr tap
@       jsr flakes
        jsr ai_all
lbld    jsr build               ; blit list for 'buf'
lmen    jsr bwait               ; previous frame finished drawing
        lda pending
        beq lp0
        ; Show it. VBXE takes the display address at the end of the
        ; visible frame, so write it while the beam is still in the
        ; picture; if we are too late for that, wait for the next frame.
        lda buf                 ; its XDL first: rippled surface lines
        eor #1
        jsr ripple
        lda VCOUNT
        cmp #LATEV
        bcc @+
        jsr wait_top
@       lda buf
        eor #1
        jsr show
        jsr wait_vbl            ; the buffer we draw next is now free
lp0     lda menu                ; start drawing straight away, so the
        sta wasm                ; blitter has the whole frame
        bne @+
        jsr startlist
@       lda skipf
        bne lp_v
        jsr vblwork             ; palette, glints, bubbles, sound
lp_v    mva #0 ATRACT
        jsr selectkey           ; SELECT opens / closes the page
        lda menu
        bne lp_m
        lda wasm
        bne lp_c                ; page just closed: nothing was started
        jsr keys
        bcs quit
        jmp lp_f
lp_m    jsr menuinput           ; page open: both buffers hold it,
        lda menu                ; keep flipping between them
        beq lp_c
lp_f    mva #1 pending
        lda buf
        eor #1
        sta buf
        jmp loop
lp_c    mva #0 pending          ; 'buf' is not on screen: draw it next
        jmp loop

quit    jsr bwait
        jsr sndoff
        lda #0                  ; players off, text screen back
        sta GRACTL
        sta HPOSP0
        sta HPOSP0+1
        sta HPOSP0+2
        sta HPOSP0+3
        mva #$22 SDMCTL
        ldy #VC                 ; overlay off, MEMAC off, back to DOS
        lda #0
        sta (vbx),y
        ldy #MBANK
        sta (vbx),y
        ldy #MCTL
        sta (vbx),y
        sta CRSINH
        rts

; ==================================================================
; FISH BEHAVIOUR
; ==================================================================

; Build the roster from the settings: individual fish in drawing order,
; then the school (a leader and four followers) if it is switched on
buildroster
        ldx #0
        ldy #0
br1     sty gi
        lda rostset,y           ; how many of this species
        tay
        lda SET,y
        sta vtmp
        ldy gi
        lda rostsp,y
        sta tmp
br2     lda vtmp
        beq br3
        lda tmp
        sta F_SP,x
        lda #$FF
        sta F_LEAD,x
        inx
        dec vtmp
        jmp br2
br3     ldy gi
        iny
        cpy #NROST
        bne br1
        lda SET+13              ; neon tetra school
        beq br5
        stx tmp2                ; leader
        lda #TETRA
        sta F_SP,x
        lda #$FF
        sta F_LEAD,x
        inx
        ldy #0
br4     lda #TETRA
        sta F_SP,x
        lda tmp2
        sta F_LEAD,x
        lda folx,y
        sta F_OFX,x
        lda foly,y
        sta F_OFY,x
        inx
        iny
        cpy #4
        bne br4
br5     stx nf
        mva #$FF visitor
        rts

initfish
        ldx #0
if1     stx fi
        lda F_SP,x
        sta spi
        lda #0
        sta F_PYH,x
        sta F_PXF,x
        sta F_PYF,x
        sta F_VXL,x
        sta F_VXH,x
        sta F_VYL,x
        sta F_VYH,x
        sta F_DEP,x
        sta F_TURN,x
        sta F_HUN,x
        lda #$FF
        sta F_RTE,x
        cpx #NFLK
        bcs @+
        sta K_OWN,x             ; (fish and flakes both start at 0)
@
        jsr rnd
        ldx fi
        sta F_PHA,x
        and #1
        sta F_FACE,x
        jsr random_center       ; start somewhere in its band
        jsr set_target
        ldx fi
        lda F_TXL,x
        sta F_PXL,x
        lda F_TXH,x
        sta F_PXH,x
        lda F_TY,x
        sta F_PYL,x
        lda F_LEAD,x
        cmp #$FF
        bne if_fol
        ldy spi
        lda spvl,y
        sta F_VML,x
        lda spvh,y
        sta F_VMH,x
        lda spacc,y
        sta F_ACC,x
        mva #ST_HOVER F_ST,x
        jsr rnd
        ldx fi
        and #63
        clc
        adc #1
        sta F_TIM,x
        jmp if2
if_fol  mva #ST_FOLLOW F_ST,x
        lda #FOLVL
        sta F_VML,x
        lda #FOLVH
        sta F_VMH,x
        lda #FOLACC
        sta F_ACC,x
        jsr follow_target       ; start in formation
        ldx fi
        lda F_TXL,x
        sta F_PXL,x
        lda F_TXH,x
        sta F_PXH,x
        lda F_TY,x
        sta F_PYL,x
if2     ldx fi
        jsr draw_state
        ldx fi
        inx
        cpx nf
        beq @+
        jmp if1
@       rts

ai_all  ldx #0
@       jsr ai_one
        ldx fi
        inx
        cpx nf
        bne @-
        rts

; One fish, index X
ai_one  stx fi
        lda F_SP,x
        sta spi
        lda F_ST,x
        cmp #ST_FOLLOW
        bne ai_nf
        jsr follow_target
        ldx fi
        jmp ai_move
ai_nf   cmp #ST_FEED
        beq ai_fd
        lda nfl                 ; food in the water: look for a flake now and
        beq ai_nh               ; then (each fish on its own 8th frame)
        lda F_RTE,x
        cmp #$FF
        bne ai_nh               ; not while visiting the centrepiece
        lda F_HUN,x
        beq ai_nh
        ldy spi                 ; not while fleeing a knock
        lda F_ACC,x
        cmp spacc,y
        bne ai_nh
        txa
        eor fcnt
        and #7
        bne ai_nh
        jsr seekfood
        ldx fi
        lda F_ST,x
        cmp #ST_FEED
        bne ai_nh
ai_fd   txa                     ; re-aim at the flake every 4th frame
        eor fcnt
        and #3
        bne @+
        jsr feedfish
        ldx fi
@       jmp ai_move
ai_nh   lda F_ST,x
        cmp #ST_HOVER
        bne ai_move
        lda F_RTE,x             ; resting in the open: too close to another
        cmp #$FF                ; fish? (each fish checks every 8th frame)
        bne ai_hv
        txa
        eor fcnt
        and #7
        cmp #4
        bne ai_hv
        jsr crowd
        ldx fi
        lda F_ST,x
        cmp #ST_HOVER
        bne ai_draw             ; it has moved off
ai_hv   dec F_TIM,x
        bne ai_draw
        jsr choose_next
        ldx fi
        jmp ai_draw
ai_move jsr physics
        ldx fi
        bcc ai_draw
        lda F_ST,x
        cmp #ST_MOVE
        bne ai_draw
        mva #ST_HOVER F_ST,x    ; arrived: hover
        ldy spi                 ; (after a scare: normal acceleration again)
        lda spacc,y
        sta F_ACC,x
        lda F_RTE,x
        cmp #$FF
        beq ai_hw
        jsr route_ofs           ; route step: its own hover time
        iny
        iny
        iny
        iny
        lda (rptr),y
        clc
        adc #1
        sta F_TIM,x
        jmp ai_draw
ai_hw   jsr rnd
        ldx fi
        ldy spi
        and sphov,y
        clc
        adc #1
        sta F_TIM,x
ai_draw jmp draw_state

; rptr / rlen = the route species 'spi' takes for this centrepiece
routeptr
        lda cent
        cmp #2
        bcs rp_none
        asl
        asl
        asl
        sec
        sbc cent                ; cent * 7
        clc
        adc spi
        tay
        lda rtl,y
        sta rptr
        lda rth,y
        sta rptr+1
        lda rtn,y
        sta rlen
        rts
rp_none lda #0
        sta rlen
        rts

; Y = offset of fish X's current route step (rte * 7)
route_ofs
        jsr routeptr
        lda F_RTE,x
        asl
        asl
        asl
        sec
        sbc F_RTE,x
        tay
        rts

; Hover over: next route step, or a new wander target
choose_next
        ldy spi                 ; usual acceleration (after a scare)
        lda spacc,y
        sta F_ACC,x
        jsr routeptr
        lda F_RTE,x
        cmp #$FF
        beq cn_wand
        clc
        adc #1
        cmp rlen
        bcs cn_end
        sta F_RTE,x
        jmp start_step
cn_end  lda #$FF
        sta F_RTE,x
        sta visitor
cn_wand jsr rnd
        sta tmp2
        lda cent                ; visit the centrepiece?
        cmp #2
        bcs cn_nov
        lda visitor
        cmp #$FF
        bne cn_nov
        lda rlen                ; this species has a safe route here?
        beq cn_nov
        ldy spi
        lda tmp2
        cmp spvp,y
        bcs cn_nov
        ldx fi
        stx visitor
        lda #0
        sta F_RTE,x
        jmp start_step
cn_nov  ldy spi                 ; hide by the coral?
        lda spcor,y
        beq cn_rand
        lda tmp2
        cmp #CORALT
        bcs cn_rand
        mva #<CORALCX ccxl
        mva #>CORALCX ccxh
        mva #CORALCY ccy
        jmp cn_set
cn_rand jsr random_center
cn_set  jsr set_target
        ldx fi
        ldy spi
        lda spvl,y
        sta F_VML,x
        lda spvh,y
        sta F_VMH,x
        mva #ST_MOVE F_ST,x
        rts

; Begin route step F_RTE of fish X: depth changes here, as it leaves
start_step
        jsr route_ofs
        lda (rptr),y
        sta ccxl
        iny
        lda (rptr),y
        sta ccxh
        iny
        lda (rptr),y
        sta ccy
        iny
        lda (rptr),y
        sta F_DEP,x
        iny
        iny
        lda (rptr),y
        sta F_VML,x
        iny
        lda (rptr),y
        sta F_VMH,x
        lda mirror              ; left-hand centrepiece: x -> 336 - x
        beq @+
        lda #<SCRW
        sec
        sbc ccxl
        sta ccxl
        lda #>SCRW
        sbc ccxh
        sta ccxh
@       jsr set_target
        ldx fi
        mva #ST_MOVE F_ST,x
        rts

; Random centre point in the species' band -> ccxl/ccxh/ccy
random_center
        jsr rnd
        sta m1
        ldy spi
        lda spxhr,y
        sta m2
        jsr mul8
        lda prod+1              ; 0 .. half-range-1, doubled
        asl
        sta ccxl
        lda #0
        rol
        sta ccxh
        ldy spi
        lda ccxl
        clc
        adc spxmin,y
        sta ccxl
        bcc @+
        inc ccxh
@       jsr rnd
        sta m1
        ldy spi
        lda spyr,y
        sta m2
        jsr mul8
        ldy spi
        lda prod+1
        clc
        adc spymin,y
        sta ccy
        rts

; Target (top-left) of fish fi = centre point - half size
set_target
        ldx fi
        ldy spi
        lda ccxl
        sec
        sbc sphw,y
        sta F_TXL,x
        lda ccxh
        sbc #0
        sta F_TXH,x
        lda ccy
        sec
        sbc sphh,y
        sta F_TY,x
        rts

; School member: target = leader position + offset (mirrored with the
; leader's facing), kept on screen
follow_target
        ldy F_LEAD,x
        lda F_OFX,x
        sta tmp
        lda F_FACE,y
        beq @+
        lda #0
        sec
        sbc tmp
        sta tmp
@       lda #0                  ; sign-extend the offset
        bit tmp
        bpl @+
        lda #$FF
@       sta tmp2
        lda F_PXL,y
        clc
        adc tmp
        sta F_TXL,x
        lda F_PXH,y
        adc tmp2
        sta F_TXH,x
        bpl @+
        lda #0                  ; off the left edge
        sta F_TXL,x
        sta F_TXH,x
@       lda F_OFY,x
        sta tmp2
        lda F_PYL,y
        clc
        adc tmp2
        bit tmp2
        bmi ft_neg
        bcs ft_top              ; past 255: clamp to the bottom
        bcc ft_y
ft_neg  bcs ft_y                ; no borrow: fine
        lda #0                  ; went above the top
ft_y    sta F_TY,x
        ldy spi
        cmp spmy,y
        bcc ft_x
        beq ft_x
        bcs ft_t2
ft_top  ldy spi
ft_t2   lda spmy,y
        sta F_TY,x
ft_x
        lda spmxl,y             ; and not past the right edge
        cmp F_TXL,x
        lda spmxh,y
        sbc F_TXH,x
        bcs @+
        lda spmxl,y
        sta F_TXL,x
        lda spmxh,y
        sta F_TXH,x
@       rts

; Steer fish fi towards its target on both axes.
; Carry set = arrived (snapped onto the target, velocity zero).
physics ldx fi
        lda #3                  ; normal fish: ease in over ~32 px
        ldy F_ST,x
        cpy #ST_FOLLOW
        bne @+
        lda #5                  ; school members: keep station tightly
@       sta aGS
        lda F_ACC,x
        sta aACC
        lda #0
        sec
        sbc aACC
        sta aNACC
        lda F_VML,x
        sta aVM0
        lda F_VMH,x
        sta aVM1
; --- ax axis, working on the fish arrays directly (X = fish)
        lda F_TXL,x              ; d = target - position
        sec
        sbc F_PXL,x
        sta aD0
        lda F_TXH,x
        sbc F_PXH,x
        sta aD1
        sta sgn
        bpl xa_pos
        lda #0
        sec
        sbc aD0
        sta mm0
        lda #0
        sbc aD1
        sta mm1
        jmp xa_sh
xa_pos lda aD0
        sta mm0
        lda aD1
        sta mm1
xa_sh asl mm0                ; desired speed = d * 8 (school: d * 32)
        rol mm1
        asl mm0
        rol mm1
        asl mm0
        rol mm1
        lda aGS
        cmp #5
        bne xa_g
        asl mm0
        rol mm1
        asl mm0
        rol mm1
xa_g lda mm0                 ; ... no more than vmax
        cmp aVM0
        lda mm1
        sbc aVM1
        bcc xa_c1
        mva aVM0 mm0
        mva aVM1 mm1
xa_c1 lda sgn
        bpl xa_c2
        lda #0
        sec
        sbc mm0
        sta des0
        lda #0
        sbc mm1
        sta des1
        jmp xa_e
xa_c2 mva mm0 des0
        mva mm1 des1
xa_e lda des0                ; e = desired - v, within +-accel
        sec
        sbc F_VXL,x
        sta e0
        lda des1
        sbc F_VXH,x
        sta e1
        bmi xa_en
        bne xa_cp
        lda e0
        cmp aACC
        bcc xa_ok
        beq xa_ok
xa_cp mva aACC e0
        mva #0 e1
        jmp xa_ok
xa_en cmp #$FF
        bne xa_cn
        lda e0
        cmp aNACC
        bcs xa_ok
xa_cn mva aNACC e0
        mva #$FF e1
xa_ok lda F_VXL,x             ; v += e
        clc
        adc e0
        sta F_VXL,x
        lda F_VXH,x
        adc e1
        sta F_VXH,x
        ldy #0                  ; position += v
        lda F_VXH,x
        bpl @+
        dey
@       lda F_PXF,x
        clc
        adc F_VXL,x
        sta F_PXF,x
        lda F_PXL,x
        adc F_VXH,x
        sta F_PXL,x
        tya
        adc F_PXH,x
        sta F_PXH,x
        mva aD0 ddx0
        mva aD1 ddx1
; --- ay axis, working on the fish arrays directly (X = fish)
        lda F_TY,x              ; d = target - position
        sec
        sbc F_PYL,x
        sta aD0
        lda #0
        sbc F_PYH,x
        sta aD1
        sta sgn
        bpl ya_pos
        lda #0
        sec
        sbc aD0
        sta mm0
        lda #0
        sbc aD1
        sta mm1
        jmp ya_sh
ya_pos lda aD0
        sta mm0
        lda aD1
        sta mm1
ya_sh asl mm0                ; desired speed = d * 8 (school: d * 32)
        rol mm1
        asl mm0
        rol mm1
        asl mm0
        rol mm1
        lda aGS
        cmp #5
        bne ya_g
        asl mm0
        rol mm1
        asl mm0
        rol mm1
ya_g lda mm0                 ; ... no more than vmax
        cmp aVM0
        lda mm1
        sbc aVM1
        bcc ya_c1
        mva aVM0 mm0
        mva aVM1 mm1
ya_c1 lda sgn
        bpl ya_c2
        lda #0
        sec
        sbc mm0
        sta des0
        lda #0
        sbc mm1
        sta des1
        jmp ya_e
ya_c2 mva mm0 des0
        mva mm1 des1
ya_e lda des0                ; e = desired - v, within +-accel
        sec
        sbc F_VYL,x
        sta e0
        lda des1
        sbc F_VYH,x
        sta e1
        bmi ya_en
        bne ya_cp
        lda e0
        cmp aACC
        bcc ya_ok
        beq ya_ok
ya_cp mva aACC e0
        mva #0 e1
        jmp ya_ok
ya_en cmp #$FF
        bne ya_cn
        lda e0
        cmp aNACC
        bcs ya_ok
ya_cn mva aNACC e0
        mva #$FF e1
ya_ok lda F_VYL,x             ; v += e
        clc
        adc e0
        sta F_VYL,x
        lda F_VYH,x
        adc e1
        sta F_VYH,x
        ldy #0                  ; position += v
        lda F_VYH,x
        bpl @+
        dey
@       lda F_PYF,x
        clc
        adc F_VYL,x
        sta F_PYF,x
        lda F_PYL,x
        adc F_VYH,x
        sta F_PYL,x
        tya
        adc F_PYH,x
        sta F_PYH,x
        lda F_PYH,x             ; above the top?
        sta aP2
        lda #0
        sta F_PYH,x
        ldy spi                 ; keep inside the screen
        lda aP2
        beq ph_y1
        lda #0                  ; went above the top
        sta F_PYL,x
        beq ph_y2
ph_y1   lda spmy,y
        cmp F_PYL,x
        bcs ph_y3
        sta F_PYL,x
ph_y2   lda #0
        sta F_PYF,x
        sta F_VYL,x
        sta F_VYH,x
ph_y3   lda F_PXH,x
        bpl ph_x1
        lda #0                  ; off the left edge
        sta F_PXL,x
        sta F_PXH,x
        beq ph_x2
ph_x1   lda spmxl,y
        cmp F_PXL,x
        lda spmxh,y
        sbc F_PXH,x
        bcs ph_x3
        lda spmxl,y
        sta F_PXL,x
        lda spmxh,y
        sta F_PXH,x
ph_x2   lda #0
        sta F_PXF,x
        sta F_VXL,x
        sta F_VXH,x
ph_x3
        ; arrived? |dx| <= 1, |dy| <= 1, |vx| and |vy| < 26 (0.1 px)
        lda ddx0
        ldy ddx1
        jsr near1
        bcc ph_no
        lda aD0
        ldy aD1
        jsr near1
        bcc ph_no
        lda F_VXL,x
        ldy F_VXH,x
        jsr slow
        bcc ph_no
        lda F_VYL,x
        ldy F_VYH,x
        jsr slow
        bcc ph_no
        lda F_TXL,x             ; snap onto the target
        sta F_PXL,x
        lda F_TXH,x
        sta F_PXH,x
        lda F_TY,x
        sta F_PYL,x
        lda #0
        sta F_PXF,x
        sta F_PYF,x
        sta F_VXL,x
        sta F_VXH,x
        sta F_VYL,x
        sta F_VYH,x
        sec
        rts
ph_no   clc
        rts

; carry set if A/Y (lo/hi, signed) is within -1..1
near1   cpy #0
        bne @+
        cmp #2
        bcc n1_y
        clc
        rts
@       cpy #$FF
        bne n1_n
        cmp #$FF
        beq n1_y
n1_n    clc
        rts
n1_y    sec
        rts

; carry set if A/Y (8.8, signed) is within -25..25
slow    cpy #0
        bne @+
        cmp #26
        bcc sl_y
        clc
        rts
@       cpy #$FF
        bne sl_n
        cmp #231
        bcs sl_y
sl_n    clc
        rts
sl_y    sec
        rts

; One axis of steering:
;   d   = target - position
;   des = clamp(d * 8, +-vmax)          (arrive gently: d/32 px per frame)
;   v  += clamp(des - v, +-accel)
;   pos += v
axis    lda aT0
        sec
        sbc aP1
        sta aD0
        lda aT1
        sbc aP2
        sta aD1
        sta sgn
        bpl ax_pos
        lda #0
        sec
        sbc aD0
        sta mm0
        lda #0
        sbc aD1
        sta mm1
        jmp ax_sh
ax_pos  lda aD0
        sta mm0
        lda aD1
        sta mm1
ax_sh   asl mm0
        rol mm1
        asl mm0
        rol mm1
        asl mm0
        rol mm1
        lda aGS
        cmp #5
        bne @+
        asl mm0
        rol mm1
        asl mm0
        rol mm1
@       lda mm0                 ; clamp to vmax
        cmp aVM0
        lda mm1
        sbc aVM1
        bcc ax_c1
        mva aVM0 mm0
        mva aVM1 mm1
ax_c1   lda sgn
        bpl ax_c2
        lda #0
        sec
        sbc mm0
        sta des0
        lda #0
        sbc mm1
        sta des1
        jmp ax_e
ax_c2   mva mm0 des0
        mva mm1 des1
ax_e    lda des0                ; e = des - v
        sec
        sbc aV0
        sta e0
        lda des1
        sbc aV1
        sta e1
        bmi ax_en
        bne ax_cp
        lda e0
        cmp aACC
        bcc ax_ok
        beq ax_ok
ax_cp   mva aACC e0
        mva #0 e1
        jmp ax_ok
ax_en   cmp #$FF
        bne ax_cn
        lda e0
        cmp aNACC
        bcs ax_ok
ax_cn   mva aNACC e0
        mva #$FF e1
ax_ok   lda aV0                 ; v += e
        clc
        adc e0
        sta aV0
        lda aV1
        adc e1
        sta aV1
        ldy #0                  ; pos += v (sign-extended)
        lda aV1
        bpl @+
        dey
@       lda aP0
        clc
        adc aV0
        sta aP0
        lda aP1
        adc aV1
        sta aP1
        tya
        adc aP2
        sta aP2
        rts

; Facing, turn animation, swim frames and what to draw for fish fi
draw_state
        ldx fi
        lda F_SP,x
        sta spi
        tay
        lda spnf,y              ; the crab walks sideways: never turns
        beq @+
        lda #0
        sta F_TURN,x
        sta F_FACE,x
        jmp ds_turn
@       lda F_TURN,x
        bne ds_turn
        lda F_VXH,x             ; vx >= +0.1 px: face right
        bmi ds_neg
        bne ds_pos
        lda F_VXL,x
        cmp #26
        bcc ds_turn
ds_pos  lda F_FACE,x
        beq ds_turn
        lda #0
        sta F_FACE,x
        lda #8
        sta F_TURN,x
        bne ds_turn
ds_neg  cmp #$FF                ; vx <= -0.1 px: face left
        bne ds_n2
        lda F_VXL,x
        cmp #231
        bcs ds_turn
ds_n2   lda F_FACE,x
        bne ds_turn
        lda #1
        sta F_FACE,x
        lda #8
        sta F_TURN,x
ds_turn lda F_VXH,x             ; tail beats faster when swimming fast
        beq ds_sp1
        cmp #$FF
        beq ds_sp2
        lda #12
        bne ds_sp3
ds_sp2  lda #0
        sec
        sbc F_VXL,x
        jmp ds_sp4
ds_sp1  lda F_VXL,x
ds_sp4  lsr
        lsr
        lsr
        lsr
        lsr
ds_sp3  clc
        adc #3
        adc F_PHA,x
        sta F_PHA,x
        lda F_TURN,x
        beq ds_swim
        lda #8                  ; turning: narrow frames, flip half way
        sec
        sbc F_TURN,x
        tay
        lda turnseq,y
        sta tmp
        lda F_TURN,x
        cmp #5
        bcc ds_new
        lda F_FACE,x
        eor #1
        jmp ds_sf
ds_new  lda F_FACE,x
ds_sf   sta D_FC,x
        dec F_TURN,x
        jmp ds_fr
ds_swim lda F_PHA,x
        lsr
        lsr
        lsr
        lsr
        lsr
        sta tmp
        lda F_FACE,x
        sta D_FC,x
ds_fr   ldy spi
        lda spfrb,y
        clc
        adc tmp
        sta D_FR,x
        lda F_PXL,x
        sta D_XL,x
        lda F_PXH,x
        sta D_XH,x
        lda F_DEP,x
        sta D_DEP,x
        lda F_PYL,x
        sta tmp
        lda F_ST,x              ; gentle bob while hovering (not on a route)
        cmp #ST_HOVER
        bne ds_y
        lda F_RTE,x
        cmp #$FF
        bne ds_y
        lda F_TIM,x
        and #63
        tay
        lda bobtab,y
        clc
        adc tmp
        ldy spi
        cmp spmy,y              ; keep it on screen
        bcc @+
        beq @+
        lda tmp
@       sta tmp
ds_y    lda tmp
        sta D_Y,x
        rts

; 16-bit Galois LFSR -> A
rnd     lsr rng+1
        ror rng
        bcc @+
        lda rng+1
        eor #$B4
        sta rng+1
@       lda rng
        rts

; prod = m1 * m2 (8 x 8 -> 16 bit)
mul8    lda #0
        ldy #8
        lsr m1
ml1     bcc ml2
        clc
        adc m2
ml2     ror
        ror m1
        dey
        bne ml1
        sta prod+1
        mva m1 prod
        rts

; ==================================================================
; DRAWING: build this frame's blit list
; ==================================================================
; Order: fish behind the centrepiece (each followed by the whole
; centrepiece clipped to it), fish inside/through (each followed by
; the front layer clipped to it), fish in front, then the coral
; clipped to every fish.
build   lda #$FF
        sta eand
        lda #0
        sta exor
        lda #1
        sta emode
        lda #0
        sta last
        lda buf
        asl
        asl
        clc
        adc #>WIN
        sta last+1
        sta bp+1
        lda #21
        sta bp
        ldy #20                 ; background copy chains on (for now)
        lda #8
        sta (last),y
        mva #0 nb
        lda visitor             ; only a visiting fish can be behind / inside
        cmp #$FF
        beq bd_one
        lda #2
        sta dpth
        jsr bdepth
        lda #1
        sta dpth
        jsr bdepth
bd_one  lda #0
        sta dpth
        jsr bdepth
        ldx #0                  ; coral over every fish it covers
bc1     lda D_XH,x              ; quick test: anywhere near the coral?
        bne bc2
        lda D_XL,x
        cmp #CORX1
        bcs bc2
        ldy F_SP,x
        lda D_Y,x
        clc
        adc sph,y
        cmp #CORY0+1
        bcc bc2
        stx fi
        jsr fishrect
        ldx #1
        jsr clipblit
        ldx fi
bc2     inx
        cpx nf
        bne bc1
        ldx #0                  ; food flakes, over everything
bk1     lda K_ACT,x
        bne @+
        jmp bk2
@       stx fi
        ldy K_Y,x               ; destination
        lda ylo,y
        clc
        adc K_XL,x
        sta d0
        lda ymid,y
        adc K_XH,x
        sta d1
        lda yhi,y
        adc #0
        sta d2
        jsr addbuf
        lda nb
        cmp #FSLOTS
        bcs bk2
        lda K_VAR,x
        tax
        ldy #0                  ; one BCB, written straight into the list
        lda flk0,x
        sta (bp),y
        iny
        lda flk1,x
        sta (bp),y
        iny
        lda flk2,x
        sta (bp),y
        iny
        lda #FLKW
        sta (bp),y
        ldy #5
        lda #1
        sta (bp),y
        iny
        lda d0
        sta (bp),y
        iny
        lda d1
        sta (bp),y
        iny
        lda d2
        sta (bp),y
        ldy #12
        lda #FLKW-1
        sta (bp),y
        ldy #14
        lda #FLKH-1
        sta (bp),y
        ldy #20
        lda #9
        sta (bp),y
        mwa bp last
        lda bp
        clc
        adc #21
        sta bp
        bcc @+
        inc bp+1
@       inc nb
        ldx fi
bk2     inx
        cpx #NFLK
        jne bk1
        ldy #20                 ; end the chain
        lda (last),y
        and #7
        sta (last),y
        rts

bdepth  ldx #0
bd1     lda D_DEP,x
        cmp dpth
        bne bd2
        stx fi
        jsr fishrect
        jsr emitfish
        lda dpth
        beq bd3
        cmp #1
        bne bd4
        ldx #0                  ; inside/through: front layer over it
        jsr clipblit
        jmp bd3
bd4     ldx #2                  ; behind: the back layer, then the front, over it
        jsr clipblit
        ldx #0
        jsr clipblit
bd3     ldx fi
bd2     inx
        cpx nf
        bne bd1
        rts

; Fish fi's rectangle -> fxl/fxh, fy, fw, fh
fishrect
        ldx fi
        ldy F_SP,x
        lda spw,y
        sta fw
        lda sph,y
        sta fh
        lda D_XL,x
        sta fxl
        lda D_XH,x
        sta fxh
        lda D_Y,x
        sta fy
        rts

; Blit fish fi (mirrored when facing left)
emitfish
        ldx fi
        ldy D_FR,x
        lda flo,y
        sta s0
        lda fmid,y
        sta s1
        lda fhi,y
        sta s2
        lda fw
        sta ssy
        lda #1
        sta ssx
        lda D_FC,x
        beq @+
        lda fw                  ; facing left: start at the right edge
        sec
        sbc #1
        clc
        adc s0
        sta s0
        bcc ef1
        inc s1
        bne ef1
        inc s2
ef1     lda #$FF
        sta ssx
@       ldy fy
        lda ylo,y
        clc
        adc fxl
        sta d0
        lda ymid,y
        adc fxh
        sta d1
        lda yhi,y
        adc #0
        sta d2
        jsr addbuf
        mva fw ew
        mva fh eh
        jmp emitf

; Add the buffer base to d0-d2
addbuf  lda buf
        beq @+
        lda d0
        clc
        adc #BUFB&$FF
        sta d0
        lda d1
        adc #[BUFB/256]&$FF
        sta d1
        lda d2
        adc #BUFB/65536
        sta d2
@       rts

; Sprite X (0 front layer, 1 coral, 2 whole centrepiece) clipped to the
; fish rectangle; emits nothing if they don't overlap.
clipblit
        lda sprw,x
        bne @+
        rts                     ; no centrepiece
@       lda fxl                 ; ix0 = max(fish x, sprite x0)
        cmp sprx0l,x
        lda fxh
        sbc sprx0h,x
        bcs @+
        lda sprx0l,x
        sta ix0
        lda sprx0h,x
        sta ix0+1
        jmp cb1
@       mva fxl ix0
        mva fxh ix0+1
cb1     lda fxl                 ; t = fish x + width
        clc
        adc fw
        sta t0
        lda fxh
        adc #0
        sta t0+1
        lda sprx0l,x            ; u = sprite x0 + width
        clc
        adc sprw,x
        sta u0
        lda sprx0h,x
        adc #0
        sta u0+1
        lda t0                  ; ix1 = min(t, u)
        cmp u0
        lda t0+1
        sbc u0+1
        bcc @+
        mva u0 t0
        mva u0+1 t0+1
@       lda t0                  ; cw = ix1 - ix0, must be > 0
        sec
        sbc ix0
        sta cw
        lda t0+1
        sbc ix0+1
        bne cb_no
        lda cw
        bne cb_y
cb_no   rts
cb_y    lda fy                  ; iy0 = max(fish y, sprite y0)
        cmp spry0,x
        bcs @+
        lda spry0,x
@       sta iy0
        lda fy                  ; iy1 = min(fish y + height, y0 + h)
        clc
        adc fh
        sta t1
        lda spry0,x
        clc
        adc sprh,x
        cmp t1
        bcs @+
        sta t1
@       lda t1                  ; chh = iy1 - iy0, must be > 0
        sec
        sbc iy0
        beq cb_no
        bcc cb_no
        sta chh
        lda iy0                 ; src = sprite + (iy0-y0)*w + (ix0-x0)
        sec
        sbc spry0,x
        sta m1
        lda sprw,x
        sta m2
        jsr mul8
        lda ix0                 ; column inside the sprite
        sec
        sbc sprx0l,x
        ldy sprmir,x
        beq cb_c
        sta vtmp                ; mirrored: read from (w-1) - column backwards
        lda sprw,x
        sec
        sbc #1
        sec
        sbc vtmp
cb_c    clc
        adc prod
        sta prod
        bcc @+
        inc prod+1
@       lda spral,x
        clc
        adc prod
        sta s0
        lda spram,x
        adc prod+1
        sta s1
        lda sprah,x
        adc #0
        sta s2
        lda sprw,x
        sta ssy
        lda #1
        ldy sprmir,x
        beq @+
        lda #$FF
@       sta ssx
        ldy iy0                 ; dst = iy0*336 + ix0 (+ buffer base)
        lda ylo,y
        clc
        adc ix0
        sta d0
        lda ymid,y
        adc ix0+1
        sta d1
        lda yhi,y
        adc #0
        sta d2
        jsr addbuf
        mva cw ew
        mva chh eh
        lda menu                ; panel lists use the full writer
        beq emitf
        ; fall into emit

; Frame lists: the constant fields are pre-filled (gen.py); write the rest
emitf   lda nb
        cmp #FSLOTS
        bcs ef_x                ; list full (cannot really happen)
        ldy #0
        lda s0
        sta (bp),y
        iny
        lda s1
        sta (bp),y
        iny
        lda s2
        sta (bp),y
        iny
        lda ssy
        sta (bp),y
        ldy #5
        lda ssx
        sta (bp),y
        iny
        lda d0
        sta (bp),y
        iny
        lda d1
        sta (bp),y
        iny
        lda d2
        sta (bp),y
        ldy #12
        ldx ew
        dex
        txa
        sta (bp),y
        ldy #14
        ldx eh
        dex
        txa
        sta (bp),y
        ldy #20
        lda #9                  ; mode 1 (skip colour 0) + next
        sta (bp),y
        mwa bp last
        lda bp
        clc
        adc #21
        sta bp
        bcc @+
        inc bp+1
@       inc nb
ef_x    rts

; Write one whole BCB at bp (panel lists)
emit    ldy #0
        lda s0
        sta (bp),y
        iny
        lda s1
        sta (bp),y
        iny
        lda s2
        sta (bp),y
        iny
        lda ssy
        sta (bp),y
        iny
        lda #0
        sta (bp),y
        iny
        lda ssx
        sta (bp),y
        iny
        lda d0
        sta (bp),y
        iny
        lda d1
        sta (bp),y
        iny
        lda d2
        sta (bp),y
        iny
        lda #<SCRW
        sta (bp),y
        iny
        lda #>SCRW
        sta (bp),y
        iny
        lda #1
        sta (bp),y
        iny
        ldx ew
        dex
        txa
        sta (bp),y
        iny
        lda #0
        sta (bp),y
        iny
        ldx eh
        dex
        txa
        sta (bp),y
        iny
        lda eand                ; AND mask
        sta (bp),y
        iny
        lda exor                ; XOR mask
        sta (bp),y
        iny
        lda #0
        sta (bp),y              ; collision mask
        iny
        sta (bp),y              ; zoom
        iny
        sta (bp),y              ; pattern
        iny
        lda emode               ; mode + next
        ora #8
        sta (bp),y
        mwa bp last
        lda bp
        clc
        adc #21
        sta bp
        bcc @+
        inc bp+1
@       inc nb
        rts

; ==================================================================
; BLITTER, DISPLAY, SCENE, KEYS, PALETTE
; ==================================================================

; Start this buffer's list (LISTV + buf*$400); don't wait
startlist
        lda buf
        asl
        asl
        clc
        adc #[LISTV/256]&$FF
        ldy #BLA+1
        sta (vbx),y
        dey
        lda #LISTV&$FF
        sta (vbx),y
        ldy #BLA+2
        lda #LISTV/65536
        sta (vbx),y
        ldy #BLGO
        lda #1
        sta (vbx),y
        rts

; Run the scene-builder list at page A of bank $07 and wait
blitgo  ldy #BLA+1
        sta (vbx),y
        dey
        lda #0
        sta (vbx),y
        ldy #BLA+2
        lda #BUILDV/65536
        sta (vbx),y
        ldy #BLGO
        lda #1
        sta (vbx),y
bwait   ldy #BLGO
@       lda (vbx),y
        bne @-
        rts

; Wait until the beam is in the upper part of the next picture
wait_top
        lda VCOUNT
        cmp #100
        bcs wait_top
        rts

; Wait for the vertical blank (line 252 on)
wait_vbl
        lda VCOUNT
        cmp #VBLV
        bcc wait_vbl
        rts

; Display buffer A (0/1); first time, overlay on
show    sta tmp
        ldy #XDLA
        lda #XDLV&$FF
        sta (vbx),y
        iny
        lda tmp
        clc
        adc #[XDLV/256]&$FF
        sta (vbx),y
        iny
        lda #XDLV/65536
        sta (vbx),y
        lda shown
        bne @+
        ldy #VC
        lda #1
        sta (vbx),y
        inc shown
@       rts

keys    lda STRIG0              ; fire: feed the fish
        bne kf_up
        lda fire0
        bne kf_x
        mva #1 fire0
        sta feedreq
        jmp kf_x
kf_up   mva #0 fire0
kf_x    lda CH
        cmp #$FF
        beq k_none
        ldx #$FF
        stx CH
        and #$3F
        cmp #KEY_F
        bne @+
        mva #1 feedreq
        clc
        rts
@       cmp #KEY_T
        beq k_tap
        cmp #KEY_SP
        bne @+
k_tap   mva #1 tapreq
        clc
        rts
@       ldx #NHOT-1
@       cmp hotkey,x
        beq k_hit
        dex
        bpl @-
        cmp #KEY_ESC
        bne k_none
        sec
        rts
k_hit   ldy hotset,x            ; the setting this key steps on
        jsr stepset
        clc
        rts
k_none  clc
        rts
hotkey  dta KEY_S, KEY_L, KEY_R, KEY_G, KEY_D, KEY_B, KEY_M
hotset  dta 0, 1, 2, 3, 4, 5, 6
NHOT    = 7

; Step setting Y forward (wrapping) and apply it
stepset lda SET,y
        clc
        adc #1
        cmp setnv,y
        bcc @+
        lda #0
@       sta SET,y
        jmp applyset

; cfg = cent*2 + side (no centrepiece: 4); rebuild the scene
setcfg  lda cent
        cmp #2
        bne @+
        lda #4
        bne sc1
@       asl
        ora side
sc1     sta cfg
        tax
        lda cfgofs,x
        tax
        ldy #0                  ; centrepiece front -> sprite 0, back -> sprite 2
@       lda cfgdesc,x
        sta sprx0l,y
        lda cfgdesc+1,x
        sta sprx0h,y
        lda cfgdesc+2,x
        sta spry0,y
        lda cfgdesc+3,x
        sta sprw,y
        lda cfgdesc+4,x
        sta sprh,y
        lda cfgdesc+5,x
        sta spral,y
        lda cfgdesc+6,x
        sta spram,y
        lda cfgdesc+7,x
        sta sprah,y
        lda cfgdesc+8,x
        sta sprmir,y
        txa
        clc
        adc #9
        tax
        iny
        iny
        cpy #4
        bne @-
        lda cfg
        cmp #4
        beq @+
        and #1
@       eor #0
        sta mirror
        lda cfg
        cmp #4
        bne @+
        mva #0 mirror
@       ldx #0                  ; any visit in progress is called off
sc3     lda F_RTE,x
        cmp #$FF
        beq sc4
        lda #$FF
        sta F_RTE,x
        lda #ST_HOVER
        sta F_ST,x
        lda #1
        sta F_TIM,x
sc4     lda #0
        sta F_DEP,x
        sta D_DEP,x
        inx
        cpx nf
        bne sc3
        mva #$FF visitor
        mva #1 rebuilt
        jsr bwait
        lda cfg                 ; build the background: BUILDV + cfg*$100
        clc
        adc #[BUILDV/256]&$FF
        jmp blitgo

; ==================================================================
; PALETTE AND LIGHTING
; ==================================================================
; MPAL holds every colour as it looks in full daylight (with the rock
; and gravel choices applied). What is written to the VBXE is MPAL
; scaled per channel through the 'scale' table by the current light
; levels: normal levels for most colours, glow levels for the coral.
LCUR    = $7600         ; current levels: R,G,B normal, R,G,B glow
LTGT    = $7606         ; levels being faded towards
AIRCC   = 44+AIRX/2     ; colour clock of the airstone (wide overlay starts at 44)

initpal lda #<paltab            ; MPAL = generated palette
        sta src
        lda #>paltab
        sta src+1
        lda #<MPAL
        sta mp
        lda #>MPAL
        sta mp+1
        ldx #3
        ldy #0
@       lda (src),y
        sta (mp),y
        iny
        bne @-
        inc src+1
        inc mp+1
        dex
        bne @-
        jsr mrock
        jsr mgrav
        jsr lightset            ; straight away, no fade
        ldx #5
@       lda LTGT,x
        sta LCUR,x
        dex
        bpl @-
        jsr startsweep
@       jsr sweep               ; whole palette now
        lda swon
        bne @-
        jmp sparks

; Rock colours (variant rockn) into MPAL 64-95
mrock   ldx rockn
        lda rlo,x
        clc
        adc #<rocktab
        sta src
        lda rhi,x
        adc #>rocktab
        sta src+1
        lda #<[MPAL+ROCK0*3]
        sta mp
        lda #>[MPAL+ROCK0*3]
        sta mp+1
        jmp copy96

; Gravel colours (variant gravn) into MPAL 32-63
mgrav   ldx gravn
        lda rlo,x
        clc
        adc #<gravtab
        sta src
        lda rhi,x
        adc #>gravtab
        sta src+1
        lda #<[MPAL+SAND0*3]
        sta mp
        lda #>[MPAL+SAND0*3]
        sta mp+1
copy96  ldy #95
@       lda (src),y
        sta (mp),y
        dey
        bpl @-
        rts
cfgofs  dta 0, 18, 36, 54, 72
rlo     dta <0, <96, <192, <288
rhi     dta >0, >96, >192, >288

; New target light from lmode; bubbles take their new colour now
; Lighting setting changed (or at the start): Auto begins with day
lightset
        lda lmode
        cmp #3
        bne @+
        mva #0 aph
        jsr aphset
        jmp setlight
@       sta elv
        ; fall into setlight
setlight
        lda elv
        asl
        asl
        asl
        sec
        sbc elv                 ; elv * 7
        tax
        ldy #0
@       lda lights,x
        sta LTGT,y
        inx
        iny
        cpy #6
        bne @-
        lda lights,x
        sta PCOLR0
        sta PCOLR0+1
        sta PCOLR0+2
        sta PCOLR0+3
        rts

; Move each level one step towards its target; resweep if anything moved
fadestep
        ldx #5
        ldy #0
fs1     lda LCUR,x
        cmp LTGT,x
        beq fs3
        bcc fs2
        dec LCUR,x
        iny
        jmp fs3
fs2     inc LCUR,x
        iny
fs3     dex
        bpl fs1
        tya
        beq @+
        jmp startsweep
@       rts

startsweep
        mva #0 swi
        mva #1 swon
        rts

; Point pR..gB at the scale rows for the current levels
lightptrs
        ldx #0
        ldy #0
lp_1    lda LCUR,x
        and #1
        beq @+
        lda #$80
@       clc
        adc #<scale
        sta pR,y
        php
        lda LCUR,x
        lsr
        plp
        adc #>scale
        sta pR+1,y
        inx
        iny
        iny
        cpx #6
        bne lp_1
        rts

; Write the next 16 colours of the palette (glints are left to 'sparks')
sweep   jsr lightptrs
        ldy #PSEL
        lda #1
        sta (vbx),y
        lda swi                 ; mp = MPAL + swi*3
        sta m1
        lda #3
        sta m2
        jsr mul8
        lda prod
        clc
        adc #<MPAL
        sta mp
        lda prod+1
        adc #>MPAL
        sta mp+1
        mva #16 bcnt
sw1     lda swi
        cmp #SPARK0
        bcc sw2
        cmp #SPARK0+NSPARK
        bcc sw3
sw2     jsr putlit
sw3     lda mp
        clc
        adc #3
        sta mp
        bcc @+
        inc mp+1
@       inc swi
        beq sw_end
        dec bcnt
        bne sw1
        rts
sw_end  mva #0 swon
        rts

; Colour swi = MPAL entry at (mp), lit
putlit  ldy #CSEL
        lda swi
        sta (vbx),y
        lda swi
        cmp #GLOW0
        bcc pl_n
        cmp #GLOW1
        bcs pl_n
        ldy #0                  ; coral: glow levels
        lda (mp),y
        lsr
        tay
        lda (gR),y
        ldy #CR
        sta (vbx),y
        ldy #1
        lda (mp),y
        lsr
        tay
        lda (gG),y
        ldy #CG
        sta (vbx),y
        ldy #2
        lda (mp),y
        lsr
        tay
        lda (gB),y
        ldy #CB
        sta (vbx),y
        rts
pl_n    ldy #0
        lda (mp),y
        lsr
        tay
        lda (pR),y
        ldy #CR
        sta (vbx),y
        ldy #1
        lda (mp),y
        lsr
        tay
        lda (pG),y
        ldy #CG
        sta (vbx),y
        ldy #2
        lda (mp),y
        lsr
        tay
        lda (pB),y
        ldy #CB
        sta (vbx),y
        rts

; Surface glints: entry SPARK0+k shows glint colour (k + gph) & 7, lit
sparks  jsr lightptrs
        ldy #PSEL
        lda #1
        sta (vbx),y
        ldx #0
sk1     txa
        clc
        adc #SPARK0
        ldy #CSEL
        sta (vbx),y
        txa
        clc
        adc gph
        and #7
        sta tmp
        asl
        adc tmp
        sta tmp
        tay
        lda sparkc,y
        lsr
        tay
        lda (pR),y
        ldy #CR
        sta (vbx),y
        ldy tmp
        lda sparkc+1,y
        lsr
        tay
        lda (pG),y
        ldy #CG
        sta (vbx),y
        ldy tmp
        lda sparkc+2,y
        lsr
        tay
        lda (pB),y
        ldy #CB
        sta (vbx),y
        inx
        cpx #NSPARK
        bne sk1
        rts

; Everything done once per frame in vertical blank
vblwork inc fcnt
        lda rockreq             ; rock / gravel choice changed
        beq @+
        jsr mrock
        mva #0 rockreq
        jsr startsweep
@       lda gravreq
        beq @+
        jsr mgrav
        mva #0 gravreq
        jsr startsweep
@       jsr autolight
        lda fcnt                ; lighting fade: a step every 16 frames
        and #15
        bne @+
        jsr fadestep
@       lda swon
        beq @+
        jsr sweep
@       lda fcnt                ; glints move every 4 frames
        and #3
        bne @+
        inc gph
        jsr sparks
@       lda rph                 ; ripple moves on
        clc
        adc #1
        and #63
        sta rph
        jsr bubbles
        jmp sound


; ==================================================================
; FEEDING AND THE GLASS (milestone 5)
; ==================================================================
flk0    dta [FLKV+0]&$FF, [FLKV+FLKW*FLKH]&$FF, [FLKV+2*FLKW*FLKH]&$FF, [FLKV+3*FLKW*FLKH]&$FF
flk1    dta [[FLKV+0]>>8]&$FF, [[FLKV+FLKW*FLKH]>>8]&$FF, [[FLKV+2*FLKW*FLKH]>>8]&$FF, [[FLKV+3*FLKW*FLKH]>>8]&$FF
flk2    dta [FLKV+0]>>16, [FLKV+FLKW*FLKH]>>16, [FLKV+2*FLKW*FLKH]>>16, [FLKV+3*FLKW*FLKH]>>16

; A pinch of food: flakes land around one spot on the surface, and
; every fish gets hungry for one or two of them.
feed    jsr rnd                 ; where: x 72 .. 262
        and #127
        sta tpxl
        jsr rnd
        and #63
        clc
        adc tpxl
        adc #72
        sta tpxl
        lda #0
        adc #0
        sta tpxh
        mva #6 vtmp             ; six flakes
        ldx #0
fd1     lda vtmp
        beq fd2
        lda K_ACT,x
        bne fd2
        dec vtmp
        jsr rnd                 ; spread -64 .. +63 around the spot
        and #127
        sec
        sbc #64
        sta tmp
        lda #0
        bit tmp
        bpl @+
        lda #$FF
@       sta tmp2
        lda tpxl
        clc
        adc tmp
        sta K_XL,x
        lda tpxh
        adc tmp2
        sta K_XH,x
        lda K_XL,x              ; keep it inside the right edge
        cmp #<329
        lda K_XH,x
        sbc #>329
        bcc @+
        lda #<328
        sta K_XL,x
        lda #>328
        sta K_XH,x
@       lda #SURF+1
        sta K_Y,x
        lda #0
        sta K_YF,x
        jsr rnd
        and #127
        clc
        adc #8
        sta K_T,x               ; floats a moment first
        jsr rnd
        and #3
        sta K_VAR,x
        jsr rnd
        and #31
        clc
        adc #$38
        sta K_SP,x
        lda #$FF
        sta K_OWN,x
        lda #1
        sta K_ACT,x
fd2     inx
        cpx #NFLK
        bne fd1
        ldx #0                  ; appetites
@       jsr rnd
        and #1
        clc
        adc #1
        sta F_HUN,x
        inx
        cpx nf
        bne @-
        lda #10                 ; a soft plop, if sound is on
        sta blt
        lda #$38
        sta blf
        rts

; Flakes float, sink with a little drift, then lie on the gravel
flakes  lda #0
        sta nfl
        ldx #0
fl1     lda K_ACT,x
        bne @+
        jmp fl9
@       inc nfl
        cmp #1
        bne fl2
        dec K_T,x               ; floating
        jne fl9
        jsr rnd                 ; starts to sink: where it will come to rest
        and #7
        clc
        adc #206
        sta K_T,x
        lda #2
        sta K_ACT,x
        jne fl9
fl2     cmp #2
        bne fl3
        lda K_YF,x              ; sinking
        clc
        adc K_SP,x
        sta K_YF,x
        jcc fl9
        inc K_Y,x
        jsr rnd                 ; drift now and then
        and #3
        bne fl4
        jsr rnd
        and #1
        beq fl_l
        lda K_XL,x              ; right, up to x 328
        cmp #<328
        lda K_XH,x
        sbc #>328
        bcs fl4
        inc K_XL,x
        bne fl4
        inc K_XH,x
        bne fl4
fl_l    lda K_XH,x              ; left, down to x 4
        bne @+
        lda K_XL,x
        cmp #5
        bcc fl4
@       lda K_XL,x
        bne @+
        dec K_XH,x
@       dec K_XL,x
fl4     lda K_Y,x
        cmp K_T,x
        jcc fl9
        lda #3                  ; on the gravel: stays about 25 seconds
        sta K_ACT,x
        lda #160
        sta K_T,x
        jne fl9
fl3     lda fcnt
        and #7
        jne fl9
        dec K_T,x
        jne fl9
        lda #0                  ; gone
        sta K_ACT,x
fl9     inx
        cpx #NFLK
        beq @+
        jmp fl1
@       rts

; Fish fi (species spi) picks the flake nearest it across the tank,
; unless that flake has sunk well below where this species swims.
seekfood
        ldx fi
        ldy spi
        lda F_PXL,x             ; t0 = centre x
        clc
        adc sphw,y
        sta t0
        lda F_PXH,x
        adc #0
        sta t0+1
        jsr reach
        lda spymin,y            ; tmp = lowest centre y it will go for
        clc
        adc spyr,y
        adc rowtmp
        sta tmp
        lda #$FF
        sta u0                  ; best so far: none
        sta u0+1
        sta tmp2
        ldx #0
fk1     lda K_ACT,x
        beq fk9
        lda K_OWN,x             ; another fish is after it
        cmp #$FF
        bne fk9
        lda K_Y,x
        cmp tmp
        bcs fk9
        lda K_XL,x              ; |flake x - centre|
        sec
        sbc t0
        sta m1
        lda K_XH,x
        sbc t0+1
        bpl @+
        eor #$FF
        sta m2
        lda m1
        eor #$FF
        clc
        adc #1
        sta m1
        lda m2
        adc #0
        jmp fk2
@
fk2     sta m2
        lda m1
        cmp u0
        lda m2
        sbc u0+1
        bcs fk9
        mva m1 u0
        mva m2 u0+1
        stx tmp2
fk9     inx
        cpx #NFLK
        bne fk1
        ldx fi
        lda tmp2
        cmp #$FF
        beq fk_x
        sta F_FOOD,x
        tay
        txa
        sta K_OWN,y
        mva #ST_FEED F_ST,x
        ldy spi                 ; a bit quicker than usual
        lda spvh,y
        lsr
        sta tmp
        lda spvl,y
        ror
        clc
        adc spvl,y
        sta F_VML,x
        lda tmp
        adc spvh,y
        sta F_VMH,x
fk_x    rts

; Fish fi heads for its flake, mouth first, and eats it on arrival.
; Flakes above its band: wait underneath. Too far below: give up.
feedfish
        ldx fi
        ldy F_FOOD,x
        lda K_ACT,y
        bne @+
        jmp ff_no               ; someone else got it
@       sty gi
        ldy spi
        ; y: desired top = flake y + 1 - half height
        ldx gi
        lda K_Y,x
        clc
        adc #1
        sec
        sbc sphh,y
        bcs @+
        lda #0
@       sta t1                  ; desired top
        lda spymin,y            ; band (top of the fish)
        sec
        sbc sphh,y
        sta m1                  ; lowest top value
        clc
        adc spyr,y
        sta m2                  ; highest
        lda #0
        sta tmp2                ; 0 = reachable, 1 = above it (wait)
        jsr reach
        lda t1
        cmp m1
        bcs ff_lo
        lda m1                  ; above the band: in reach, or wait below it
        sec
        sbc t1
        cmp rowtmp
        bcc @+
        beq @+
        inc tmp2
        ldx fi                  ; waiting: each at its own depth
        txa
        and #3
        asl
        asl
        asl
        adc m1
        cmp m2                  ; (still inside its band)
        bcc ff_y
        lda m2
        jmp ff_y
@       lda m1
        jmp ff_y
ff_lo   cmp m2
        bcc ff_y
        beq ff_y
        sec                     ; below the band: how far?
        sbc m2
        cmp rowtmp
        bcc @+
        beq @+
        jmp ff_no
@       lda m2
ff_y    ldx fi
        sta F_TY,x
        ; x: mouth onto the flake
        ldx gi
        lda K_XL,x
        clc
        adc #1
        sta t0
        lda K_XH,x
        adc #0
        sta t0+1
        ldx fi
        lda spnf,y
        bne ff_mid              ; the crab eats with its middle
        lda F_PXL,x             ; centre x
        clc
        adc sphw,y
        sta u0
        lda F_PXH,x
        adc #0
        sta u0+1
        lda u0
        cmp t0
        lda u0+1
        sbc t0+1
        bcs ff_fl               ; fish is right of the flake
        lda spw,y               ; coming from the left: head at the right edge
        sec
        sbc #3
        jmp ff_sub
ff_fl   lda #3
        jmp ff_sub
ff_mid  lda sphw,y
ff_sub  sta tmp
        lda t0
        sec
        sbc tmp
        sta F_TXL,x
        lda t0+1
        sbc #0
        sta F_TXH,x
        bpl @+
        lda #0
        sta F_TXL,x
        sta F_TXH,x
@       lda spmxl,y             ; not past the right edge
        cmp F_TXL,x
        lda spmxh,y
        sbc F_TXH,x
        bcs @+
        lda spmxl,y
        sta F_TXL,x
        lda spmxh,y
        sta F_TXH,x
@       lda tmp2                ; still waiting for it to come down?
        bne ff_x
        lda F_PXL,x             ; close enough? |x| < 4, |y| < 4
        sec
        sbc F_TXL,x
        sta tmp
        lda F_PXH,x
        sbc F_TXH,x
        beq @+
        cmp #$FF
        bne ff_x
        lda tmp
        cmp #$FD
        bcc ff_x
        bcs ff_dy
@       lda tmp
        cmp #4
        bcs ff_x
ff_dy   lda F_PYL,x
        sec
        sbc F_TY,x
        clc
        adc #3
        cmp #7
        bcs ff_x
        ldy gi                  ; eaten
        lda #0
        sta K_ACT,y
        dec F_HUN,x
        mva #ST_HOVER F_ST,x
        jsr rnd
        and #15
        clc
        adc #10
        sta F_TIM,x
ff_x    rts
ff_no   ldx fi
        jsr release
        jmp choose_next
; Fish X lets go of its flake
release ldy F_FOOD,x
        lda #$FF
        sta K_OWN,y
        rts

; Hovering fish fi overlapping another fish in the open: move on
crowd   ldy spi
        lda F_PXL,x             ; t0 = centre x, t1 = centre y
        clc
        adc sphw,y
        sta t0
        lda F_PXH,x
        adc #0
        sta t0+1
        lda F_PYL,x
        clc
        adc sphh,y
        sta t1
        ldx #0
cr1     cpx fi
        beq cr9
        lda F_ST,x              ; (the school keeps its own formation)
        cmp #ST_FOLLOW
        beq cr9
        lda F_DEP,x
        bne cr9
        ldy F_SP,x
        lda F_PYL,x             ; |dy| < 10 ?
        clc
        adc sphh,y
        sec
        sbc t1
        bpl @+
        eor #$FF
        clc
        adc #1
@       cmp #10
        bcs cr9
        lda F_PXL,x             ; |dx| < 14 ?
        clc
        adc sphw,y
        sta m1
        lda F_PXH,x
        adc #0
        sta m2
        lda m1
        sec
        sbc t0
        tay
        lda m2
        sbc t0+1
        beq cr_p
        cmp #$FF
        bne cr9
        cpy #256-13
        bcc cr9
        bcs cr_y
cr_p    cpy #14
        bcs cr9
cr_y    ldx fi                  ; crowded
        jmp choose_next
cr9     inx
        cpx nf
        bne cr1
        ldx fi
        rts

; rowtmp = how far outside its band species spi can still reach food
reach   lda #3
        ldx spymin,y
        cpx #190
        bcc @+
        lda #14                 ; bottom dwellers pick at the gravel
@       sta rowtmp
        rts

; Knock on the glass: every fish that is out in the open darts away
; from the spot, then calms down.
tap     jsr rnd
        sta tpxl
        lda #0
        sta tpxh
        lda tpxl
        clc
        adc #40
        sta tpxl
        bcc @+
        inc tpxh
@       lda snd
        beq @+
        mva #12 tapt
@       ldx #0
tp1     stx fi
        lda F_SP,x
        sta spi
        lda F_ST,x
        cmp #ST_FOLLOW
        bne @+
        jmp tp9                 ; the school follows its leader
@       lda F_RTE,x
        cmp #$FF
        beq @+
        jmp tp9                 ; inside the ship: stays put
@       lda F_ST,x
        cmp #ST_FEED
        bne @+
        jsr release
@       ldy spi
        lda F_PXL,x             ; centre x
        clc
        adc sphw,y
        sta t0
        lda F_PXH,x
        adc #0
        sta t0+1
        lda t0                  ; left or right of the knock?
        cmp tpxl
        lda t0+1
        sbc tpxh
        bcc tp_l
        lda t0                  ; right: 100 px further right
        clc
        adc #100
        sta ccxl
        lda t0+1
        adc #0
        sta ccxh
        lda spxhr,y             ; limit: spxmin + 2 * half-range
        asl
        sta tmp
        lda #0
        rol
        sta tmp2
        lda tmp
        clc
        adc spxmin,y
        sta tmp
        bcc @+
        inc tmp2
@       lda tmp
        cmp ccxl
        lda tmp2
        sbc ccxh
        bcs tp_y
        mva tmp ccxl
        mva tmp2 ccxh
        jmp tp_y
tp_l    lda t0                  ; left: 100 px further left
        sec
        sbc #100
        sta ccxl
        lda t0+1
        sbc #0
        sta ccxh
        bmi tp_lm
        bne tp_y
        lda ccxl
        cmp spxmin,y
        bcs tp_y
tp_lm   lda spxmin,y
        sta ccxl
        lda #0
        sta ccxh
tp_y    jsr rnd                 ; y: up to 32 px up or down, in its band
        and #63
        sec
        sbc #32
        sta tmp
        ldy spi
        lda F_PYL,x
        clc
        adc sphh,y
        clc
        adc tmp
        cmp spymin,y
        bcs @+
        lda spymin,y
@       sta ccy
        lda spymin,y
        clc
        adc spyr,y
        cmp ccy
        bcs @+
        sta ccy
@       jsr set_target
        ldx fi
        ldy spi
        lda spvl,y              ; twice its usual top speed,
        asl
        sta F_VML,x
        lda spvh,y
        rol
        sta F_VMH,x
        lda spacc,y             ; three times the acceleration
        asl
        adc spacc,y
        sta F_ACC,x
        mva #ST_MOVE F_ST,x
tp9     ldx fi
        inx
        cpx nf
        beq @+
        jmp tp1
@       rts

; Auto lighting: day 6 min, dusk 1.5, night 4, dawn 1.5; food each morning
aphset  ldx aph
        lda alev,x
        sta elv
        lda atlo,x
        sta atl
        lda athi,x
        sta ath
        mva #0 adiv
        rts
alev    dta 0, 1, 2, 1
atlo    dta <360, <90, <240, <90
athi    dta >360, >90, >240, >90

autolight
        lda lmode
        cmp #3
        bne al_x
        inc adiv
        lda adiv
        cmp #50
        bcc al_x
        mva #0 adiv
        lda atl
        bne @+
        dec ath
@       dec atl
        lda atl
        ora ath
        bne al_x
        lda aph
        clc
        adc #1
        and #3
        sta aph
        jsr aphset
        jsr setlight
        lda aph
        bne al_x
        mva #1 feedreq          ; good morning: breakfast
al_x    rts

; ==================================================================
; SURFACE RIPPLE
; ==================================================================
; Rewrite the start addresses of the top SURF lines in buffer A's XDL:
; line i starts at buffer + i*336 + riptab[rph][i] (0..4 px)
ripple  sta tmp2
        lda #XDLV/4096
        jsr bank
        lda #0
        sta wp
        lda tmp2
        clc
        adc #>WIN
        sta wp+1
        lda rph                 ; rp = riptab + rph*16
        lsr
        lsr
        lsr
        lsr
        clc
        adc #>riptab
        sta rp+1
        lda rph
        asl
        asl
        asl
        asl
        clc
        adc #<riptab
        sta rp
        bcc @+
        inc rp+1
@
        ldx #0
        lda tmp2
        bne rpB
rpA     txa                     ; buffer A: base = i*336 (+ offset)
        tay
        lda (rp),y
        clc
        adc ripl,x
        ldy xdlofs,x
        sta (wp),y
        iny
        lda ripm,x
        adc #0
        sta (wp),y
        iny
        lda #0
        sta (wp),y
        inx
        cpx #SURF
        bne rpA
        beq rpX
rpB     txa                     ; buffer B: base = BUFB + i*336 (+ offset)
        tay
        lda (rp),y
        clc
        adc ripbl,x
        ldy xdlofs,x
        sta (wp),y
        iny
        lda ripbm,x
        adc #0
        sta (wp),y
        iny
        lda ripbh,x
        adc #0
        sta (wp),y
        inx
        cpx #SURF
        bne rpB
rpX     lda #LISTV/4096         ; frame lists back in the window
        jmp bank

; ==================================================================
; BUBBLES (players 0-3, in front of the overlay)
; ==================================================================
initpm  lda #0
        tay
@       sta PMMEM+$300,y
        sta PMMEM+$400,y
        sta PMMEM+$500,y
        sta PMMEM+$600,y
        sta PMMEM+$700,y
        iny
        bne @-
        ldx #NBUB-1
@       lda #0
        sta B_ACT,x
        lda #$FF
        sta B_ROW,x
        dex
        bpl @-
        mva #>PMMEM PMBASE
        lda #0
        sta SIZEP0
        sta SIZEP0+1
        sta SIZEP0+2
        sta SIZEP0+3
        mva #AIRCC-2 HPOSP0
        mva #AIRCC-3 HPOSP0+1
        mva #AIRCC-1 HPOSP0+2
        mva #AIRCC-2 HPOSP0+3
        mva #2 GRACTL           ; players on
        mva #1 GPRIOR
        mva #$38 SDMCTL         ; display list + players, single line, no playfield
        rts

bubbles dec bt                  ; time for a new bubble?
        bne bu_upd
        lda bub
        bne @+
        inc bt                  ; bubbles off: none start (the rest rise away)
        jmp bu_upd
@
        jsr rnd
        and #15
        clc
        adc #8
        sta bt
        ldx #0
@       lda B_ACT,x
        beq bu_new
        inx
        cpx #NBUB
        bne @-
        jmp bu_upd
bu_new  lda #1
        sta B_ACT,x
        lda #AIRY-4
        sta B_Y,x
        lda #0
        sta B_YF,x
        sta B_VH,x
        jsr rnd
        sta B_PH,x
        and #7                  ; mostly small, some medium, a few large
        cmp #5
        bcc bs0
        cmp #7
        bcc bs1
        lda #2
        bne bs2
bs1     lda #1
        bne bs2
bs0     lda #0
bs2     sta B_SZ,x
        tay
        lda bvel,y
        sta B_VL,x
        txa
        and #3
        sta B_PL,x
        lda B_SZ,x              ; a blip for the bigger ones
        beq bu_upd
        lda snd
        beq bu_upd
        mva #6 blt
        jsr rnd
        and #15
        clc
        adc #$20
        sta blf
bu_upd  ldx #0                  ; first clear what was drawn last frame
bq1     lda B_ROW,x
        cmp #$FF
        beq bq3
        jsr pmptr
        lda B_HT,x
        sta bhh
        ldy B_ROW,x
        lda #0
bq2     sta (pm),y
        iny
        dec bhh
        bne bq2
        lda #$FF
        sta B_ROW,x
bq3     inx
        cpx #NBUB
        bne bq1
        ldx #0                  ; then move and draw
bm1     lda B_ACT,x
        bne @+
        jmp bm9
@       inc B_VL,x              ; rising a little faster all the time
        bne @+
        inc B_VH,x
@       lda B_YF,x
        sec
        sbc B_VL,x
        sta B_YF,x
        lda B_Y,x
        sbc B_VH,x
        sta B_Y,x
        bcc bm_pop
        cmp #SURF/2             ; reached the surface
        bcc bm_pop
        inc B_PH,x              ; wobble: shift inside the byte
        lda B_PH,x
        lsr
        lsr
        and #31
        tay
        lda bwob,y
        ldy B_SZ,x
        cmp bmaxs,y
        bcc @+
        lda bmaxs,y
@       sta bsh
        jsr pmptr
        ldy B_SZ,x
        lda bhgt,y
        sta bhh
        sta B_HT,x
        tya                     ; row index = (size*5 + shift) * 8
        asl
        asl
        adc B_SZ,x
        adc bsh
        asl
        asl
        asl
        sta tmp
        lda B_Y,x
        clc
        adc #PMOFS
        sta B_ROW,x
        sta tmp2                ; player memory row
bw1     ldy tmp
        lda bshift,y
        ldy tmp2
        ora (pm),y
        sta (pm),y
        inc tmp
        inc tmp2
        dec bhh
        bne bw1
        jmp bm9
bm_pop  lda #0
        sta B_ACT,x
bm9     inx
        cpx #NBUB
        beq @+
        jmp bm1
@       rts

pmptr   lda B_PL,x
        clc
        adc #>[PMMEM+$400]
        sta pm+1
        lda #0
        sta pm
        rts

bvel    dta 141, 160, 176       ; starting speeds (8.8): small, medium, large

; ==================================================================
; SOUND (POKEY)
; ==================================================================
sound   lda snd
        beq sd_x
        lda tapt                ; knock on the glass: low thud, dying away
        beq @+
        lda tapt
        asl
        adc #$70
        sta AUDF4
        lda tapt
        ora #$A0
        sta AUDC4
        dec tapt
        jmp sd_b
@       sta AUDC4
sd_b
        lda blt                 ; bubble blip: rising pitch, fading out
        beq sd_nb
        mva blf AUDF2
        lda blt
        ora #$A0
        sta AUDC2
        lda blf
        sec
        sbc #3
        sta blf
        dec blt
        rts
sd_nb   mva #0 AUDC2
sd_x    rts

sndoff  lda #0
        sta AUDC1
        sta AUDC2
        sta AUDC3
        sta AUDC3+2
        sta AUDCTL
        sta blt
        mva #3 SKCTL
        rts

; ==================================================================
; SETTINGS
; ==================================================================
; SET holds every setting (the config file is SET with a header).
getset  lda SET
        sta cent
        lda SET+1
        sta side
        lda SET+2
        sta rockn
        lda SET+3
        sta gravn
        lda SET+4
        sta lmode
        lda SET+5
        sta bub
        lda SET+6
        sta snd
        rts

; Setting Y has just changed: make it take effect
applyset
        mva #1 changed
        lda SVST                ; settings differ from the file again
        beq @+
        mva #0 SVST
        lda menu
        beq @+
        tya
        pha
        mva #NROWS-1 rowtmp
        jsr drawrow2
        pla
        tay
@
        jsr getset
        cpy #2
        bcs as2
        jsr setcfg              ; centrepiece or its side
        lda menu
        beq as_x
        jmp menurefresh
as2     bne as3
        mva #1 rockreq
        rts
as3     cpy #3
        bne as4
        mva #1 gravreq
        rts
as4     cpy #4
        bne as5
        jmp lightset
as5     cpy #6
        bne as6
        lda snd
        bne as_x
        jmp sndoff
as6     cpy #7
        bcc as_x                ; bubbles: getset did it
        mva #1 dirty            ; fish: new roster when the page closes
as_x    rts

; A = number of individual fish (not counting the school)
indiv   lda #0
        clc
        adc SET+7
        adc SET+8
        adc SET+9
        adc SET+10
        adc SET+11
        adc SET+12
        rts

; ==================================================================
; MANAGEMENT PAGE
; ==================================================================
selectkey
        lda CONSOL
        and #2
        bne sel_up              ; not pressed
        lda selp
        bne sel_x               ; still held from before
        mva #1 selp
        lda menu
        bne sel_cl
        jmp menuopen
sel_cl  jmp menuclose
sel_up  mva #0 selp
sel_x   rts

menuopen
        mva #1 menu
        mva #0 SVST             ; save row: "Fire to save"
        mva #0 dirty
        jsr bwait
; Both buffers: the paused tank, then the whole panel over it
menurefresh
        lda buf
        pha
        lda #0
        sta buf
        jsr mr1
        lda #1
        sta buf
        jsr mr1
        pla
        sta buf
        rts
mr1     jsr build
        jsr startlist
        jsr bwait
        jmp panelfull

menuclose
        mva #0 menu
        lda dirty               ; different fish: start a new roster
        beq @+
        jsr buildroster
        jsr initfish
@       mva #1 rebuilt          ; next pass draws the tank afresh
        rts

menuinput
        lda CH                  ; arrow keys (with or without CONTROL)
        cmp #$FF
        beq mi_st
        ldx #$FF
        stx CH
        and #$3F
        cmp #KEY_UP
        bne @+
        jmp m_up
@       cmp #KEY_DN
        bne @+
        jmp m_dn
@       cmp #KEY_LT
        bne @+
        jmp m_lt
@       cmp #KEY_RT
        bne @+
        jmp m_rt
@       cmp #KEY_RET
        bne @+
        jmp m_rt
@       cmp #KEY_ESC
        bne mi_st
        jmp menuclose
mi_st   lda STICK0              ; joystick, with auto-repeat
        and #15
        cmp #15
        bne mi_s1
        sta stkl
        jmp mi_fire
mi_s1   cmp stkl
        beq mi_hold
        sta stkl
        mva #18 stkt
        jmp mi_act
mi_hold dec stkt
        bne mi_fire
        mva #5 stkt
mi_act  lda stkl
        cmp #14
        bne @+
        jmp m_up
@       cmp #13
        bne @+
        jmp m_dn
@       cmp #11
        bne @+
        jmp m_lt
@       cmp #7
        bne mi_fire
        jmp m_rt
mi_fire lda STRIG0              ; fire: step the value
        bne mi_fu
        lda firep
        bne mi_x
        mva #1 firep
        jmp m_rt
mi_fu   mva #0 firep
mi_x    rts

m_up    lda msel
        sta rowtmp
        dec msel
        bpl m_mv
        mva #NROWS-1 msel
        jmp m_mv
m_dn    lda msel
        sta rowtmp
        inc msel
        lda msel
        cmp #NROWS
        bcc m_mv
        mva #0 msel
m_mv    jsr drawrow2            ; old row back to normal
        lda msel
        sta rowtmp
        jmp drawrow2            ; new row highlighted

m_rt    mva #1 vtmp
        jmp m_chg
m_lt    mva #$FF vtmp
m_chg   ldx msel
        ldy rowset,x
        lda rowkind,x
        beq m_cyc
        cmp #2
        bne m_cnt
        jsr savecfg             ; the save row: write the file now
        lda msel
        sta rowtmp
        jmp drawrow2
m_cyc
        lda SET,y               ; a choice: step round
        clc
        adc vtmp
        bmi m_low
        cmp rownv,x
        bcc m_set
        lda #0
        beq m_set
m_low   lda rownv,x
        sec
        sbc #1
        jmp m_set
m_cnt   jsr indiv               ; a fish count: keep 3..7 individuals
        sta tmp2
        lda vtmp
        bmi m_cdec
        lda tmp2
        cmp #MAXIND
        bcs m_no
        lda SET,y
        clc
        adc #1
        cmp rownv,x
        bcs m_no
        bcc m_set
m_cdec  lda tmp2
        cmp #MININD+1
        bcc m_no
        lda SET,y
        beq m_no
        sec
        sbc #1
m_set   sta SET,y
        jsr applyset
        lda msel
        sta rowtmp
        jmp drawrow2
m_no    rts

; Redraw row 'rowtmp' in both buffers
drawrow2
        lda buf
        pha
        lda #0
        sta buf
        jsr pstart
        jsr prow
        jsr pflush
        lda #1
        sta buf
        jsr pstart
        jsr prow
        jsr pflush
        pla
        sta buf
        rts

; The whole panel into buffer 'buf'
panelfull
        jsr pstart
        mwa #PX0 mtx            ; border
        mva #PY0 mty
        mva #<PW ew
        mva #PH eh
        mva #UI_BORDER exor
        jsr pfill
        mwa #PX0+2 mtx          ; inside
        mva #PY0+2 mty
        mva #<[PW-4] ew
        mva #PH-4 eh
        mva #UI_FILL exor
        jsr pfill
        mwa #PX0+6 mtx          ; line under the title
        mva #SPLITY mty
        mva #<[PW-12] ew
        mva #1 eh
        mva #UI_BORDER exor
        jsr pfill
        mva #0 hilite
        mwa #TITLEX mtx
        mva #TITLEY mty
        mwa #s_title sptr
        jsr ptext
        mwa #FOOTX mtx
        mva #FOOTY mty
        mwa #s_foot sptr
        jsr ptext
        mva #0 rowtmp
@       jsr prow
        inc rowtmp
        lda rowtmp
        cmp #NROWS
        bne @-
        jmp pflush

; One row: clear it, then marker, label and value
prow    ldx rowtmp
        lda rowy,x
        sta mty
        mwa #PX0+3 mtx
        mva #<[PW-6] ew
        mva #ROWH eh
        mva #UI_FILL exor
        jsr pfill
        lda #0
        ldx rowtmp
        cpx msel
        bne @+
        lda #1
@       sta hilite
        lda hilite
        beq pr1
        mwa #MARKX mtx
        mwa #s_mark sptr
        jsr ptext
pr1     ldx rowtmp
        mwa #LABX mtx
        lda labl,x
        sta sptr
        lda labh,x
        sta sptr+1
        jsr ptext
        ldx rowtmp
        ldy rowset,x
        txa                     ; value string: row*4 + setting
        asl
        asl
        clc
        adc SET,y
        tax
        mwa #VALX mtx
        lda vall,x
        sta sptr
        lda valh,x
        sta sptr+1
        jmp ptext

; Solid rectangle: mtx, mty, ew (0 = 256), eh, colour in exor
pfill   lda #0
        sta eand
        sta emode
        sta s0
        sta s1
        sta s2
        sta ssy
        lda #1
        sta ssx
        jsr pdest
        jmp pemit

; Text at mtx, mty from sptr (0-terminated); hilite = highlight colours
ptext   ldy #0
        lda (sptr),y
        bne @+
        rts
@       sec
        sbc #32
        tax
        lda glo,x
        sta s0
        lda gmid,x
        sta s1
        lda ghi,x
        sta s2
        lda gwid,x
        sta ssy
        sta ew
        sta gi
        lda #1
        sta ssx
        sta emode
        lda #GH
        sta eh
        lda #$FF
        sta eand
        lda #0
        sta exor
        lda hilite              ; highlighted glyphs: their own copy
        beq @+
        lda s0
        clc
        adc #<HOFS
        sta s0
        lda s1
        adc #>HOFS
        sta s1
        lda s2
        adc #^HOFS
        sta s2
@       jsr pdest
        jsr pemit
        lda mtx
        clc
        adc gi
        sta mtx
        bcc @+
        inc mtx+1
@       inc sptr
        bne ptext
        inc sptr+1
        jmp ptext

; d0-d2 = buffer + mty*336 + mtx
pdest   ldy mty
        lda ylo,y
        clc
        adc mtx
        sta d0
        lda ymid,y
        adc mtx+1
        sta d1
        lda yhi,y
        adc #0
        sta d2
        jmp addbuf

; Panel blits go to their own list (LISTV + $800), run in batches
pstart  mva #0 bp
        mva #>[WIN+$800] bp+1
        mwa bp last
        mva #0 nb
        rts
pemit   jsr emit
        lda nb
        cmp #90
        bcc @+
        jsr pflush
        jmp pstart
@       rts
pflush  lda nb
        beq @+
        ldy #20                 ; end the chain
        lda (last),y
        and #7
        sta (last),y
        lda #PANELL
        jmp blitgo
@       rts

bank    ora #$80
        sta curbk
        ldy #MBANK
        sta (vbx),y
        rts

; CIO with the MEMAC window closed: SpartaDOS X (and other DOSes with
; banked buffers) use extended RAM at $4000, which the window would hide.
cioq    ldy #MBANK
        lda #0
        sta (vbx),y
        jsr CIOV
        php
        tya
        pha
        ldy #MBANK
        lda curbk
        sta (vbx),y
        pla
        tay
        plp
        rts

detect  mva #$40 vbx
        mva #$D6 vbx+1
        ldy #0
        lda (vbx),y
        cmp #$10
        beq d_ok
        mva #$D7 vbx+1
        lda (vbx),y
        cmp #$10
        beq d_ok
        sec
        rts
d_ok    clc
        rts

; --- loader helpers (run as INIT while the file loads) -------------
initv   jsr detect
        bcs @+
        mva #1 vbxok
        ldy #MCTL
        lda #$48                ; window at $4000, 4K, CPU access on
        sta (vbx),y
@       rts

; Each 4K of VRAM arrives at $8000; copy it in through the window,
; then close the window again before DOS loads the next segment.
cpbk    lda vbxok
        beq cp_x
        lda nextbank
        jsr bank
        ldx #0
        ldy #16
cp1     lda $8000,x
cp2     sta $4000,x
        inx
        bne cp1
        inc cp1+2
        inc cp2+2
        dey
        bne cp1
        mva #$80 cp1+2
        mva #$40 cp2+2
        ldy #MBANK
        lda #0
        sta (vbx),y
        sta curbk
cp_x    rts
curbk   dta 0

; Unpack one 4K chunk (lz.py format) from $8000 straight into VBXE
; memory through the window, then close the window.
;   0nnnnnnn          n+1 literal bytes follow
;   1nnnnnnn lo hi    copy n+3 bytes from lo/hi bytes back
zsrc    = $A5               ; next packed byte
zdst    = $A7               ; output page (low byte stays 0; Y = offset)
zt      = $A9               ; read pointer, minus Y
zy      = $AB
zn      = $AC
dpk     lda vbxok
        bne @+
        rts
@       lda nextbank
        jsr bank
        lda #0
        sta zsrc
        sta zdst
        lda #$80
        sta zsrc+1
        lda #$40
        sta zdst+1
        ldy #0
dp_top  lda zdst+1              ; 4K out: done
        cmp #$50
        beq dp_end
        sty zy
        ldy #0
        lda (zsrc),y            ; token
        inc zsrc
        bne @+
        inc zsrc+1
@       tax
        bmi dp_cp
        inx                     ; literals: read them where they are
        stx zn
        lda zsrc
        sec
        sbc zy
        sta zt
        lda zsrc+1
        sbc #0
        sta zt+1
        lda zsrc
        clc
        adc zn
        sta zsrc
        bcc dp_run
        inc zsrc+1
        bcs dp_run
dp_cp   and #$7F                ; copy: read from 'distance' back
        clc
        adc #3
        tax
        lda #0
        sec
        sbc (zsrc),y
        sta zt
        iny
        lda zdst+1
        sbc (zsrc),y
        sta zt+1
        lda zsrc
        clc
        adc #2
        sta zsrc
        bcc dp_run
        inc zsrc+1
dp_run  ldy zy
dr1     lda (zt),y
        sta (zdst),y
        iny
        bne @+
        inc zt+1
        inc zdst+1
@       dex
        bne dr1
        jmp dp_top
dp_end  ldy #MBANK
        lda #0
        sta (vbx),y
        sta curbk
        rts

vbxok   dta 0
nextbank dta 0
clrch   dta $7D
nfmsg   dta c'VBXE FX core not found.',$9B

        .if *>WIN
        .error 'code overlaps the MEMAC window at $4000'
        .endif

        ini initv

; --- tables (generated) -------------------------------------------
        org $5000
        icl 'tables4.inc'

; ==================================================================
; CONFIG FILE (D:FISHTANK.CFG): 'F','T',1, then the settings
; ==================================================================
cfgname dta c'D:FISHTANK.CFG',$9B

loadcfg jsr cio_close
        ldx #$10
        lda #3                  ; open for reading
        sta ICCOM,x
        lda #<cfgname
        sta ICBAL,x
        lda #>cfgname
        sta ICBAH,x
        lda #4
        sta ICAX1,x
        lda #0
        sta ICAX2,x
        jsr cioq
        bmi lc_cl
        ldx #$10
        lda #7                  ; get bytes
        sta ICCOM,x
        lda #<CFGBUF
        sta ICBAL,x
        lda #>CFGBUF
        sta ICBAH,x
        lda #3+NSET
        sta ICBLL,x
        lda #0
        sta ICBLH,x
        jsr cioq
        bmi lc_cl
        lda CFGBUF              ; ours, and every value in range?
        cmp #'F'
        bne lc_cl
        lda CFGBUF+1
        cmp #'T'
        bne lc_cl
        lda CFGBUF+2
        cmp #1
        bne lc_cl
        ldx #NSET-1
@       lda CFGBUF+3,x
        cmp setnv,x
        bcs lc_cl
        dex
        bpl @-
        lda #0
        clc
        adc CFGBUF+3+7
        adc CFGBUF+3+8
        adc CFGBUF+3+9
        adc CFGBUF+3+10
        adc CFGBUF+3+11
        adc CFGBUF+3+12
        cmp #MININD
        bcc lc_cl
        cmp #MAXIND+1
        bcs lc_cl
        ldx #NSET-1
@       lda CFGBUF+3,x
        sta SET,x
        dex
        bpl @-
lc_cl   jmp cio_close

savecfg mva #'F' CFGBUF
        mva #'T' CFGBUF+1
        mva #1 CFGBUF+2
        ldx #NSET-1
@       lda SET,x
        sta CFGBUF+3,x
        dex
        bpl @-
        jsr cio_close
        ldx #$10
        lda #3                  ; open for writing
        sta ICCOM,x
        lda #<cfgname
        sta ICBAL,x
        lda #>cfgname
        sta ICBAH,x
        lda #8
        sta ICAX1,x
        lda #0
        sta ICAX2,x
        jsr cioq
        bmi sv_er
        ldx #$10
        lda #11                 ; put bytes
        sta ICCOM,x
        lda #<CFGBUF
        sta ICBAL,x
        lda #>CFGBUF
        sta ICBAH,x
        lda #3+NSET
        sta ICBLL,x
        lda #0
        sta ICBLH,x
        jsr cioq
        bmi sv_er
        jsr cio_close           ; (DOS writes the sector on close)
        bmi sv_er2
        mva #1 SVST
        rts
sv_er   jsr cio_close
sv_er2  mva #2 SVST
        rts

cio_close
        ldx #$10
        lda #12
        sta ICCOM,x
        jmp cioq

        .if *>F_SP
        .error 'tables overlap the fish arrays'
        .endif
        .if [MPAL+768]>$7600
        .error 'master palette overlaps the light levels'
        .endif
        .if [LISTV/65536]<>[BUILDV/65536]
        .error 'frame lists and scene builders must share a 64K bank'
        .endif

; --- VRAM contents, 4K at a time through the window ----------------
        icl 'vramload4.inc'

        run start
