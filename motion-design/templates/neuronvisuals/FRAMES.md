# FRAMES — REPS (LIFTER vs WAITER)

viewport: 1080x1920 · duration: 12.0s · beat: 1.0s
meaning_color: #E83A30 · thesis: none
layout: floor_y=1440, figure_H=518 (0.27H hero), text band 290-750
  (labels ~325, ticker 420-750), figure zone 380-1500 (heads ≥380),
  top 0-290 always empty, bottom y>1610 always empty

Concept: two figures, one metronome. LIFTER does a squat-press rep every
1.0s while a REPS odometer counts; WAITER idles dimmer and accumulates
excuses ("LATER." / "TOMORROW." / "MONDAY.") while being defeated in
stages (head drops → shoulders round → spine folds). Dip; payoff tableau
(press + plate tower vs folded waiter); twist "SHOW UP."; waiter walks
off blurred; closer. Camera is STATIC per shot -- the dip + re-staged
scene B is the cut (LOOKS-STUDY.md: cuts, never zooms).

Text/figure separation (enforced by the zone system, not hoped for):
labels at y=325, ticker unit 470 / digits 484-522, excuses 577-741 --
all inside 290-750. Hero heads at ~953: 300px+ below the lowest text
(the study's typical gap; min 90px).

## FRAME f1 @ t=0.5s — "hook: press apex, waiter mid-excuse"
camera: {x: 0, y: 0, scale: 1} static · scene: A · beat: 1
- id: lblL      | type: label   | text: "LIFTER" | x: 270 center | y: 325 baseline | fs: 26 | ls: 6
                | serves: names the bright side of the contrast
                | why: pinned label in the caption band (~325, no caption in this reel); left split center
- id: lblR      | type: label   | text: "WAITER" | x: 810 center | y: 325 baseline | fs: 26 | ls: 6
                | serves: names the dim side
                | why: mirrors lblL; the pair IS the versus-card
- id: div       | type: divider | x: 540 | y0: 760 | y1: 1500 | 2px #2E2E2E
                | serves: the split -- two lives, one screen
                | why: starts BELOW the text band (760 > 750) -- it divides the stage, never the HUD
- id: floor     | type: set     | bokeh dust texture, y 1440-1700
                | serves: fullness layer 1 -- never flat black
                | why: seeded bokeh dots; the tonal bands + floor line live in _stage_bg
- id: reps      | type: ticker  | unit: REPS | value: 0 | x: 270 | y: 470 (unit baseline; digits 484-522)
                | serves: the quantification engine -- every rep is counted
                | why: inside the 420-750 ticker band, under LIFTER's label; number (fs 30) bigger than unit (fs 18)
- id: lf        | type: figure  | feet: (270, 1440) | H: 518 (0.27H hero) | pose: PRESS (apex freeze) | dim: false
                | serves: mid-rep -- the hook is motion, not a title card
                | why: press frozen at apex (action poses freeze ≥0.3s); bright hero with presence -- TALKER3's 0.14H figures were half the real scale
- id: wt        | type: figure  | feet: (810, 1440) | H: 518 | pose: stand | dim: true
                | serves: the losing side, dim from frame 1 (casting decision)
                | why: dim = ~60% brightness, no glow; bright/dim carries identity so no labels are needed mid-video
- id: dust      | type: fx      | 30 seeded dust motes, 100-980 x 800-1400
                | serves: fullness layer 5 -- atmosphere, never a flat void
                | why: slow linear drifts, deterministic seed; fades out at the scene cut

## FRAME f2 @ t=1.0s — "rep 1: REPS -> 1"  [accent]
windup: SQUAT @0.6 power2.in -- the dip before the drive
camera: same: f1 · scene: A · beat: 2
- id: reps      | value: 1 (odometer roll)
- id: lf        | pose: PRESS (apex frozen 0.7s before the next dip)
- id: lblL, lblR, div, floor, wt, dust | same: f1

## FRAME f3 @ t=2.0s — "rep 2, first excuse lands"  [accent]
windup: SQUAT @1.6 power2.in
camera: same: f1 · scene: A · beat: 3
- id: reps      | value: 2
- id: lf        | pose: PRESS
- id: th0       | type: thought | text: "LATER." | bubble 576-796 x, 577-741 y | fs: 19
                | serves: the waiter's counter-argument -- words instead of reps
                | why: dark cloud bubble in the top band (zone-checked: clear of both figure zones); newest brightest
- id: lblL, lblR, div, floor, wt, dust | same: f1

## FRAME f4 @ t=3.0s — "rep 3, the waiter's head drops"  [accent]
windup: SQUAT @2.6 power2.in
camera: same: f1 · scene: A · beat: 4
- id: reps      | value: 3
- id: lf        | pose: PRESS
- id: wt        | defeat stage 1/3: head_drop (head 42deg, chin to chest) @2.5, 0.5s power2.inOut, folds inward (direction=-1)
                | serves: the body keeps the waiter's score -- excuses weigh
                | why: defeat is a SEQUENCE (head first), not a diagonal slide; joint-articulated, absolute targets
- id: th1       | type: thought | text: "TOMORROW." | opacity: 1.0 (th0 dims to 0.9)
                | serves: excuse 2 -- the list grows, the brightness grades
                | why: newest brightest; older lines dim 10%/line (measured)
- id: lblL, lblR, div, floor, reps(label), th0, dust | same: f3

## FRAME f5 @ t=4.0s — "rep 4"  [accent]
windup: SQUAT @3.6 power2.in
camera: same: f1 · scene: A · beat: 5
- id: reps      | value: 4
- id: lf        | pose: PRESS
- id: lblL, lblR, div, floor, wt, th0, th1, dust | same: f4

## FRAME f6 @ t=5.0s — "rep 5, excuses complete, shoulders round"  [accent]
windup: SQUAT @4.6 power2.in
camera: same: f1 · scene: A · beat: 6
- id: reps      | value: 5
- id: lf        | pose: PRESS (holds -- the count is done; the tableau is the proof)
- id: wt        | defeat stage 2/3: shoulder_fall (head 55, arms droop, spine 12deg) @4.5, 0.55s
                | serves: second stage of the defeat -- the shoulders round under the words
                | why: staged 2s after head_drop; the spine fold lands in scene B
- id: th2       | type: thought | text: "MONDAY." | opacity: 1.0 (th0: 0.8, th1: 0.9)
- id: lblL, lblR, div, floor, dust | same: f1

## FRAME f7 @ t=5.9s — "dip begins"  [hold]
camera: same: f1 · scene: A -> dip 0.2s down
- all          | same: f6 (the dip covers the scene; UI persists)

## FRAME f8 @ t=6.5s — "payoff tableau revealed"  [CUT, not a zoom]
camera: {x: 0, y: 0, scale: 1} static · scene: B · beat: 7
- id: lblL      | same: f1 (UI persists through the dip -- rank 5)
- id: lblR      | same: f1
- id: reps      | value: 5 (UI persists; the count rests -- the tower is the proof)
- id: th0, th1, th2 | same: f6 (the excuses linger into the payoff)
- id: floor     | bokeh, seed 11 (fresh texture for the fresh staging)
- id: lf2       | type: figure  | feet: (400, 1440) | H: 540 | pose: PRESS | dim: false
                | serves: the payoff -- the reps became a body that presses
                | why: hero scale; the press pose holds the barbell overhead
- id: barbell   | type: prop    | translate(400 845): bar 300px, red plates at ±140
                | serves: the work made visible -- loaded bar overhead
                | why: meaning-red plates = the ONE accent; fades in under the dip (appears with the cut, not mid-shot)
- id: tower     | type: prop    | x: 250 (plates span 190-310), 10 plates, y 1120-1440; top plate red
                | serves: the accumulated reps as architecture, on the lifter's side
                | why: clear of the waiter's inward fold (folded head stays right of ~440) and left of the divider (540);
                the waiter's side has no tower (negation); the red crown stages the accent
- id: wt2       | type: figure  | feet: (810, 1440) | H: 518 | pose: stand (defeat incoming) | dim: true
                | serves: the cost -- about to fold where the excuses left him
                | why: dimmer than ever against lf2's glow; defeat completes staged below
- id: dust      | 30 motes, t0=6.15

## FRAME f9 @ t=7.0s — "the spine folds"
camera: same: f8 · scene: B · beat: 8
- id: wt2       | defeat stage 3/3: knee_bend (head 65, spine folds 42deg, knees give) @7.3 -- in progress
                | serves: the verdict ON the body -- folded spine + head down = defeated (LOOKS-STUDY.md)
                | why: folds INWARD (-x): the verified read (outward tips the head past the right frame edge); the tower stands fully on the lifter's side (x=250), so the inward fold never touches the red top plate -- the accent stays clean
- all else     | same: f8

## FRAME f10 @ t=8.5s — "twist: SHOW UP."
camera: same: f8 · scene: B · beat: 9
- id: twist     | type: caption | text: "SHOW UP." | x: 540 center | y: 560 baseline | fs: 28 | ls: 4
                | serves: the thesis the action proved -- no caption was needed until now
                | why: top band (below the ticker, above the figures); renders ABOVE the tickers (rank-1 gag, exempt from zones); existing text does not move
- id: wt2       | defeat complete -- folded outward, head down (the 8.8s frame)
- all else     | same: f9

## FRAME f11 @ t=10.0s — "waiter leaves"  [accent]
windup: 0.2s anticipation dip on wt2 (defeat holds -- he shuffles off bent)
camera: same: f8 · scene: B · beat: 10
- id: wt2       | feet: (810, 1436) (4px dip before the walk -- M3)
                | serves: the exit begins -- even leaving takes the effort he skipped
                | why: 12f anticipation before the 30f accelerating walk-off; he never straightens (the joke)
- all else     | same: f10

## FRAME f12 @ t=10.5s — "walk-off, blurred"
camera: same: f8 · scene: B
- id: wt2       | feet: ~(935, 1440) (mid walk-off, accelerating)
- id: smear     | type: fx | ghosts: 3 | peak: 0.25 | behind wt2
                | serves: the seek-safe motion blur -- speed made visible
                | why: <use> ghosts at -0.25/-0.5/-0.75 of the walk vector; 15-25% opacity
- all else     | same: f10

## FRAME f13 @ t=11.5s — "closer: the proving image"
camera: same: f8 · scene: B · beat: 12
- id: lf2, barbell, tower, twist | same: f10 (the tableau holds)
- id: wt2       | feet: ~(1060, 1440) (off right, nearly gone)
- id: lblL, lblR, reps, th0, th1, th2, floor, dust | same: f10
- closer fades 11.5-12.0 (0.5s, power1.in) -- no hold: the tableau completed at 10.7
