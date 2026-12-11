# GSAP RECIPES — copy-paste motion patterns
*Derived from the 60-reel design bank. All assume GSAP 3 + a `tl` timeline. Durations in seconds. Avoid `clip-path` on text (Chrome variable-font glyph bug: "d" renders as "a") — use `clearProps:"clipPath"` if you must wipe.*

## 1. Motion-blur fly-in (reel 01)
```js
tl.fromTo(el, {x:-420, opacity:0, filter:"blur(12px)"},
  {x:0, opacity:1, filter:"blur(0px)", duration:0.38, ease:"power2.out"}, t);
```

## 2. Slam + overshoot (reels 05/52)
```js
tl.fromTo(el, {scale:3.2, opacity:0}, {scale:1, opacity:1, duration:0.25, ease:"power4.in"}, t);
tl.to(el, {scale:1.09, duration:0.09}, t+0.25);
tl.to(el, {scale:1, duration:0.22, ease:"power2.out"}, t+0.34);
// + screen shake:
tl.to("#stage",{x:-12,duration:0.05},t+0.25).to("#stage",{x:9,duration:0.05},t+0.30).to("#stage",{x:0,duration:0.07},t+0.35);
```

## 3. Char-stagger cascade (reels 31/56)
```js
// split text into per-char spans first
tl.fromTo(chars, {y:(i)=> (i%2? -26: 26), rotation:(i)=> (i%2? 7:-7), opacity:0, scale:0.6},
  {y:0, rotation:0, opacity:1, scale:1, duration:0.6, ease:"elastic.out(1,0.45)", stagger:0.045}, t);
```

## 4. Typewriter + caret (reels 05/38)
```js
// chars hidden; caret = blinking block span
tl.to(chars, {opacity:1, duration:0.02, stagger:0.055}, t);
tl.to(caret, {opacity:0, duration:0.4, repeat:5, yoyo:true, ease:"none"}, t);
```

## 5. Echo-trail entrance (reel 05)
```js
for(let k=3;k>=1;k--){
  let ghost = el.cloneNode(); ghost.style.opacity = 0.28/k;
  tl.fromTo(ghost, {x:-90*k, opacity:0}, {x:-28*k, opacity:0.28/k, duration:0.3, ease:"power2.out"}, t);
  tl.to(ghost, {opacity:0, duration:0.2}, t+0.35);
}
tl.fromTo(el, {x:-90, opacity:0}, {x:0, opacity:1, duration:0.3, ease:"power2.out"}, t);
```

## 6. Karaoke word activation (reels 29/35/58/59) — THE caption pattern
```js
words.forEach((w,i)=>{
  tl.to(w, {color:"#FFFFFF", opacity:1, duration:0.08}, w.t);           // spoken word lights up
  if(i>0) tl.to(words[i-1], {color:"#8A8A96", duration:0.12}, w.t);      // previous dims
});
// base style: color:#4A4A55 (dim), key terms get class .key{color:#2FB9E8}
```

## 7. Selection-box snap (reels 45/50)
```js
// absolutely-positioned div.box with 2px blue border + 4 handle dots
words.forEach((w)=>{
  tl.to(".selbox", {x:w.x, y:w.y, width:w.w, height:w.h, duration:0.16, ease:"power3.out"}, w.t);
});
```

## 8. Lime progress underline (reel 17)
```js
// .bar = rounded div, height 14px, background #B6F09C, scaleX:0, origin left
tl.fromTo(".bar", {scaleX:0}, {scaleX:1, duration:0.5, ease:"power2.inOut"}, t);
```

## 9. Highlighter draw (reels 27/46)
```js
// SVG rect/path with pathLength=100, dasharray 100, dashoffset 100
tl.to(path, {strokeDashoffset:0, duration:0.4, ease:"power2.out"}, t);
// escalate: full rounded-rect highlight behind the closer line
```

## 10. Two-tone punchline stack (reels 52/56/57)
```js
tl.fromTo(".setup", {y:40, opacity:0}, {y:0, opacity:1, duration:0.35, ease:"power3.out"}, t);
tl.fromTo(".punch", {scale:2.4, opacity:0}, {scale:1, opacity:1, duration:0.3, ease:"back.out(1.8)"}, t+0.22);
// .setup: white ALL-CAPS 64px; .punch: accent gradient 120px below it
```

## 11. Inverted final-word punch (reel 14)
```js
tl.fromTo(word, {backgroundColor:"#FFFFFF", color:"#000000", scale:0.8},
  {scale:1.05, duration:0.18, ease:"power3.out"}, t);
// + invert a duplicate of the bg footage layer behind it for 0.4s
```

## 12. Tumble-then-snap (reel 19)
```js
tl.fromTo(items, {x:()=>gsap.utils.random(-500,500), y:()=>gsap.utils.random(-800,200),
    rotation:()=>gsap.utils.random(-180,180), opacity:0},
  {x:(i)=>gridX(i), y:(i)=>gridY(i), rotation:0, opacity:1,
   duration:0.9, ease:"elastic.out(1,0.5)", stagger:0.05}, t);
```

## 13. Glow-trail draw-on (reel 02)
```js
// path with pathLength=100 dasharray/offset; .pen = glow dot div
tl.to(path, {strokeDashoffset:0, duration:2.2, ease:"none"}, t);
tl.to(".pen", {motionPath:{path:path, align:path}, duration:2.2, ease:"none"}, t);
// pen: 14px radial-gradient dot, mix-blend-mode:screen
```

## 14. Mirror floor (reel 47)
```js
// duplicate the group: clone.style.transform="scaleY(-1)"; opacity .25; filter blur(6px);
// mask with linear-gradient fade via -webkit-mask-image
clone.style.webkitMaskImage = "linear-gradient(to top, black 30%, transparent 90%)";
```

## 15. Flame-on-text (reel 57)
```js
// text with orange gradient; emitter div positioned along text top edge
setInterval(()=>{ spawn ember span at random x along top, animate y:-=120, opacity→0, 0.9s }, 90);
// ember: 6px radial-gradient(#FFD23F, #FF5A1F 60%, transparent), blur 1px
// intensity: scale spawn rate with narrative heat 0.3x–2x
```

## 16. Countdown HUD (reel 43)
```js
// fixed corner: <div class="hud">TOPICS 03 · <span id="clock">54.1</span>s</div>, monospace
tl.to(counterObj, {v:0, duration:sceneLen, ease:"none",
  onUpdate:()=> clock.textContent = counterObj.v.toFixed(1)}, t);
// let it go negative at climax for drama
```

## 17. Focus-scroll list (reel 11)
```js
items.forEach((it,i)=>{
  tl.to(it, {color:"#FFFFFF", duration:0.3}, t+i*1.4);
  tl.to(it.querySelector(".dot"), {backgroundColor:"#FFFFFF", scale:1.4, duration:0.3}, t+i*1.4);
  if(i>0) tl.to(items[i-1], {color:"#5A5A6E", duration:0.3}, t+i*1.4);
});
tl.to("#list", {y:"-=120", duration:6, ease:"none"}, t); // slow drift
```

## 18. Seismic word — ORIGINAL (bank invention #1)
```js
tl.fromTo(el, {scale:2.6, opacity:0}, {scale:1, opacity:1, duration:0.22, ease:"power4.in"}, t);
// earthquake: whole stage rattles while dust fires from baseline
tl.to("#stage", {x:3, y:-2, duration:0.045, repeat:5, yoyo:true}, t+0.22);
for(let k=0;k<8;k++){
  let p = dustParticle();
  tl.fromTo(p, {x:el.cx+(k-4)*22, y:el.bottom, opacity:1, scale:1},
    {x:el.cx+(k-4)*46, y:el.bottom-60-Math.random()*40, opacity:0, scale:0.3,
     duration:0.55, ease:"power2.out"}, t+0.22);
}
```

*Notes: keep entrances 0.18–0.35s for punch (bank reels cluster here); stagger 0.04–0.09s; always `transformOrigin:"center"` on scale pops; prefer `power4.in` for slams, `back.out(1.5–2.2)` for pops, `elastic.out(1,0.4)` for playful.*

---

## MEGA-STUDY RECIPES (2026-10-31, 263 reels / 14 categories)
*Numbered 19+. All assume GSAP 3 + `tl` timeline. Durations in seconds.*

## 19. Variable-font morph (kinetic)
```js
// variable font loaded with wght + wdth axes; font-variation-settings via CSS var
tl.to(el, {"--vf-wght":900, "--vf-wdth":125, duration:0.28, ease:"power2.out"}, w.t);
// shake: drive wght at 8Hz from audio envelope (precomputed array amp[])
amp.forEach((a,i)=> tl.to(el, {"--vf-wght": 400+a*500, duration:0.06, ease:"none"}, t0+i*0.125));
// CSS: .vf{font-variation-settings:"wght" var(--vf-wght,400),"wdth" var(--vf-wdth,100);}
```

## 20. Outline-fill duel (kinetic)
```js
// words alternate .hollow (stroke-only) / .solid classes
words.forEach((w,i)=>{
  if(w.classList.contains("hollow"))
    tl.fromTo(w,{scale:0,opacity:0},{scale:1,opacity:1,duration:0.28,ease:"back.out(2)"},w.t);
  else
    tl.fromTo(w,{y:44,opacity:0},{y:0,opacity:1,duration:0.32,ease:"power3.out"},w.t);
});
// CSS: .hollow{color:transparent;-webkit-text-stroke:2px #F5F1E6;}
```

## 21. Screen-portal wipe (travel)
```js
// portal = the device screen/map element; rect = its bounding box
tl.to(portal, {scale:28, transformOrigin:`${rect.cx}px ${rect.cy}px`,
  duration:1.1, ease:"power3.inOut"}, t);
tl.to(bezel, {opacity:0, duration:0.3}, t+0.66);           // bezel fades at 60%
tl.set(nextScene, {display:"block"}, t+0.7);
```

## 22. Push-wipe (travel)
```js
// wipe direction = travel direction; seam moves gradually so cut detectors miss it
tl.set(next, {x:1080, display:"block"});
tl.to(next, {x:0, duration:0.5, ease:"power2.inOut"}, t);
tl.to(current, {x:-1080, duration:0.5, ease:"power2.inOut"}, t);
```

## 23. Flash-frame cut (travel)
```js
// hide a hard cut inside 2-3 overexposed frames tinted to outgoing hue
tl.set(flash, {backgroundColor: outgoingHue});
tl.fromTo(flash, {opacity:0},{opacity:1, duration:0.06, ease:"none"}, t);
tl.set(current,{display:"none"}); tl.set(next,{display:"block"}, null, t+0.06);
tl.to(flash, {opacity:0, duration:0.06, ease:"none"}, t+0.06);
```

## 24. White-flash-black-cut (anime)
```js
tl.set(white,{display:"block"}); tl.set(white,{display:"none"},"+=0.033");
tl.set(black,{display:"block"}); tl.set(black,{display:"none"},"+=0.033");
tl.set(current,{display:"none"}); tl.set(next,{display:"block"});
// 1 white frame + 1 black frame at 30fps = 16ms each; comic page-turn grammar
```

## 25. Collapse-to-point (anime)
```js
tl.set(stage,{backgroundColor:"#000"});
tl.fromTo(dot,{scale:0},{scale:1,duration:0.033},t);            // 1 frame: tiny accent dot
tl.set(dot,{display:"none"});
tl.fromTo(ring,{scale:0,opacity:1},{scale:8,opacity:0,duration:0.8,ease:"power2.out"},t+0.033);
```

## 26. RGB-band tear (horror)
```js
// bands = N vertical slice divs (background-position offset per slice)
bands.forEach((b,i)=>{
  tl.to(b,{x:gsap.utils.random(-40,40), duration:0.05}, t);
  tl.to(b,{filter:`hue-rotate(${gsap.utils.random(-40,40)}deg)`, duration:0.05}, t);
});
tl.to(bands,{x:0, filter:"hue-rotate(0deg)", duration:0.08}, t+0.1);  // snap back
```

## 27. CRT-decay stack (horror)
```css
/* scanlines + chromatic clones + animated noise — zero assets */
.crt::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(0deg, rgba(0,0,0,.28) 0 2px, transparent 2px 4px);}
.aberr{position:absolute;inset:0;mix-blend-mode:screen;opacity:.6;}
.aberr.r{text-shadow:-4px 0 0 #f00;} .aberr.b{text-shadow:4px 0 0 #0ff;}
/* drift: */ tl.to(".aberr",{x:"+=3",duration:2.4,yoyo:true,repeat:-1,ease:"sine.inOut"});
/* noise: SVG feTurbulence rect, animate baseFrequency 0.9→0.4 via <animate> */
```

## 28. Silence-as-weapon (horror)
```js
// audio: duck bed to -inf; visual: hold a static frame 3-4s, then the hit
tl.to(bed,{volume:0, duration:1.2, ease:"power2.in"}, t-4);
tl.to(hitFlash,{opacity:1,duration:0.05},t); tl.to(hitFlash,{opacity:0,duration:0.4},t+0.05);
```

## 29. Flash-born logo (logo stings)
```js
tl.fromTo(flash,{scale:0,opacity:0},{scale:3,opacity:1,duration:0.25,ease:"power2.in"},t);
tl.to(flash,{opacity:0,duration:0.15},t+0.25);
tl.fromTo(logo,{scale:1.15,opacity:0},{scale:1,opacity:1,duration:0.3,ease:"power2.out"},t+0.1); // at flash peak
```

## 30. Phase-invert ident (logo stings)
```js
// build flat black-on-white; the flip IS the hit
tl.to(stage,{filter:"invert(1)", duration:0.08, ease:"none"}, t);
tl.fromTo(mark,{filter:"drop-shadow(0 0 24px #0ff)"},{filter:"drop-shadow(0 0 6px #0ff)",duration:0.6},t);
// fire zap SFX exactly on the swap at t
```

## 31. Particle-convergence whoosh (logo stings)
```js
for(let k=0;k<40;k++){
  let p=mkParticle();
  tl.fromTo(p,{x:Math.cos(a)*200, y:Math.sin(a)*200, opacity:0},
    {x:0, y:0, opacity:1, duration:1.1, ease:"power2.in"}, t);  // tighten with swell
}
tl.add(()=>fireHit(), t+1.1);   // hit exactly at convergence
```

## 32. Radial-bloom + pop-SFX (tech-ui)
```js
icons.forEach((ic,i)=>{
  const ang=(i/icons.length)*Math.PI*2, R=220;
  tl.fromTo(ic,{x:0,y:0,scale:0},{x:Math.cos(ang)*R, y:Math.sin(ang)*R, scale:1,
    duration:0.35, ease:"back.out(1.8)"}, t+i*0.1);
  tl.add(()=>playPop(), t+i*0.1);   // one pop per bloom, mapped
});
```

## 33. Hue-follow (tech-ui)
```js
tl.to(bg,{backgroundColor:productHue, duration:0.6, ease:"power2.inOut"}, t);
tl.fromTo(pricePill,{scale:0,rotation:-6},{scale:1,rotation:-3,duration:0.4,ease:"back.out(1.6)"},t+0.15);
```

## 34. Neon-frame-draw (tech-ui)
```js
// dual-stroke: crisp core + blurred copy (STYLE_BRIEF DUAL-STROKE-NEON as framing device)
tl.fromTo(frame,{strokeDasharray:L,strokeDashoffset:L},{strokeDashoffset:0,duration:1.2,ease:"power2.inOut"},t);
tl.fromTo(frameGlow,{strokeDasharray:L,strokeDashoffset:L},{strokeDashoffset:0,duration:1.2,ease:"power2.inOut"},t);
// frameGlow: same path, stroke #00FF66, stroke-width 14, filter blur(8px), opacity .7
```

## 35. Drop-flip (sports)
```js
tl.to(voTrack,{volume:0,duration:0.2},t-0.2);            // 0.2s silence
// bass hit at t:
tl.set(criticPanels,{display:"none"}); tl.set(training,{display:"block"});
tl.fromTo(training,{scale:1.15,filter:"saturate(1.6)"},{scale:1,filter:"saturate(1)",duration:0.8,ease:"power2.out"},t);
```

## 36. Ramp-to-beat + impact-flash (sports)
```js
tl.to(clip,{timeScale:1.0,duration:0.15,ease:"none"},beatT);   // from 0.4 → 1.0 on downbeat
tl.fromTo(flash,{opacity:1},{opacity:0,duration:0.07,ease:"none"},beatT); // 2-frame flash
```

## 37. VO-word chapter cards (sports)
```js
// nouns[] = whisper-timestamped key nouns
nouns.forEach(n=>{
  tl.fromTo(card(n.text),{scale:1.6,opacity:0},{scale:1,opacity:1,duration:0.2,ease:"power4.in"},n.t);
  tl.to(card(n.text),{opacity:0,duration:0.3},n.e+0.4);
});
```

## 38. Roast-cut (comedy)
```js
tl.to(setup,{opacity:1,duration:2.2},t);            // hold 2.5-3x too long
// 0.35s dead air — nothing moves, bed ducks
tl.to(bed,{volume:0.15,duration:0.1},t+2.2);
tl.fromTo(punch,{scale:1.4,opacity:0},{scale:1,opacity:1,duration:0.22,ease:"power4.in"},t+2.55);
tl.add(()=>playScratch(), t+2.55);
```

## 39. Beat-drop-hold (comedy)
```js
tl.to(everything,{scale:1.02,duration:0.6,ease:"sine.inOut"},predrop); // 2% breathe, frozen pose
tl.fromTo(gag,{scale:0,rotation:-8},{scale:1,rotation:0,duration:0.4,ease:"back.out(2.5)"},dropT);
```

## 40. Draw-ahead stagger (whiteboard)
```js
tl.fromTo(icon,{strokeDasharray:L,strokeDashoffset:L},{strokeDashoffset:0,duration:2.0,ease:"power1.inOut"},wordT-3); // draws 2-4s early
tl.fromTo(fill,{opacity:0},{opacity:1,duration:0.3},wordT);
tl.fromTo(label,{scale:0},{scale:1,duration:0.3,ease:"back.out(1.6)"},wordT);
```

## 41. Erase-as-transition (whiteboard)
```js
// eraser div wipes a white mask over old scene; hand starts next draw onComplete
tl.fromTo(eraserMask,{scaleX:0,transformOrigin:"left"},{scaleX:1,duration:1.6,ease:"power1.in"},t);
tl.add(()=>startNextDraw(), t+1.6);
```

## 42. Emotional grade-code (cinematic sad)
```js
// two grade states as full-frame filter divs; shift ON the turn beat
tl.to(gradeWarm,{opacity:0,duration:0.6,ease:"power1.inOut"},turnT);
tl.to(gradeCold,{opacity:1,duration:0.6,ease:"power1.inOut"},turnT);
// warm: sepia(.5) saturate(1.2) hue-rotate(-15deg); cold: hue-rotate(180deg) saturate(.7) brightness(.85)
```

## 43. Double-exposure memory (cinematic sad)
```js
tl.fromTo(memory,{opacity:0},{opacity:0.45,duration:1.6,ease:"power1.inOut"},swellT);
tl.to(memory,{opacity:0,duration:1.8,ease:"power1.inOut"},swellT+1.6);
// memory: mix-blend-mode:screen, radial-gradient mask feather
```

## 44. Streak-as-camera (luxury)
```js
tl.fromTo(streak,{x:"-10%"},{x:"110%",duration:9,ease:"sine.inOut"},t);
// sine.inOut = physical dolly (expensive). NEVER power3.out here.
```

## 45. Serif-wide-hold (luxury)
```js
tl.fromTo(line,{opacity:0},{opacity:1,duration:1.4,ease:"power2.inOut"},t);
tl.to({},{duration:7});   // the 6-8s hold IS the technique; subject in lower third
```

## 46. Light-tunnel-reflect (cgi-3d cheap fake)
```js
for(let k=0;k<5;k++){
  let s=streakDiv(); s.style.background="linear-gradient(115deg,transparent,rgba(255,255,255,.85),transparent)";
  s.style.mixBlendMode="screen"; maskTo(productSilhouette);
  tl.fromTo(s,{x:-40},{x:40,duration:6,ease:"sine.inOut",yoyo:true,repeat:-1},t+k*0.4);
}
```

## 47. Ingredient-tornado (cgi-3d cheap fake)
```js
bits.forEach((b,i)=>{
  tl.to(b,{motionPath:{path:ellipsePath,align:ellipsePath,alignOrigin:[.5,.5]},
    duration:2.4+i*0.05, repeat:-1, ease:"none"},t);
});
tl.fromTo(liquid,{strokeDasharray:L,strokeDashoffset:L},{strokeDashoffset:0,duration:1.6,ease:"power1.inOut"},t);
```

## 48. Semantic-type-morph (lyric → VO)
```js
// styleMap: keyword → CSS (authored from meaning)
const styleMap={"proud":{color:"#D8A94E"},"power":{scaleX:-1},"broken":{opacity:.4,filter:"blur(2px)"}};
tl.add(()=>Object.assign(word.style, styleMap[key]||{}), word.t);
```

## 49. Two-stage-glow-up (lyric → sad VO)
```js
tl.fromTo(word,{opacity:.35,filter:"blur(6px)"},{opacity:.35,filter:"blur(6px)",duration:0.5},word.t);
tl.to(word,{opacity:1,filter:"blur(0px)",textShadow:"0 0 18px rgba(216,169,78,.8)",duration:0.6,ease:"power2.out"},word.t+0.5);
```

## 50. Message-thread timeline (user-drop: UI-native stories)
```js
// bubbles: each message = a beat; typing dots = anticipation
tl.fromTo(bub,{scale:0,transformOrigin:"bottom left"},{scale:1,duration:0.25,ease:"back.out(2.5)"},t);
dots.forEach((d,k)=>tl.to(d,{y:-6,duration:0.2,yoyo:true,repeat:3},t+k*0.13)); // 0.8s typing
```

## 51. Typewriter-prompt (user-drop: AI-tool promos)
```js
// chars type at 40ms, then output blooms from the last word
tl.to(proxy,{chars:full.length,duration:full.length*0.04,ease:"none",
  onUpdate(){el.textContent=full.slice(0,Math.round(proxy.chars));}},t);
tl.fromTo(out,{opacity:0,filter:"blur(12px)",scale:.9},{opacity:1,filter:"blur(0px)",scale:1,duration:0.8,ease:"power2.out"},t+full.length*0.04);
```

## 52. Versus-card (user-drop: comparisons)
```js
tl.fromTo([panelA,panelB],{x:(i)=>i? "50%":"-50%"},{x:"0%",duration:0.6,ease:"power3.out"},t);
// corner labels persist (MONO-PILL); the viewer judges
```

## 53. Host-character anchor (user-drop: explainers)
```js
tl.to(host,{x:sceneX,duration:1.2,ease:"power2.inOut"},t);          // walks between scenes
tl.to(host,{y:"+=6",duration:0.6,yoyo:true,repeat:-1,ease:"sine.inOut"},t); // idle bob, no cuts needed
```

## 54. Conveyor staging (user-drop: explainers)
```js
// world slides on a tick-marked belt; host stays fixed
tl.to(belt,{x:"-=sceneW",duration:1.0,ease:"power2.inOut"},t);
```

## 55. Semantic dual-code (user-drop: VO captions)
```js
// data-k="noun|verb" → fixed accent per meaning (orange=nouns, blue=verbs)
const code={noun:"#FF7A1A",verb:"#2D9CDB"};
word.querySelectorAll("[data-k]").forEach(k=>k.style.color=code[k.dataset.k]);
```

## 56. Particle-morph dataviz (user-drop: data stories)
```js
// dots tween from scatter to precomputed chart coordinates
tl.to(dots,{x:(i)=>tx[i],y:(i)=>ty[i],duration:1.4,
  stagger:{each:0.002,from:"random"},ease:"power3.inOut"},t);
```

## 57. Lyric-dataviz (user-drop batch #2: word-authored charts)
```js
// on vocal-line onset: card fades in, chart strokes draw during the hold
tl.to(card,{opacity:1,duration:0.3},t);
tl.fromTo(chartStrokes,{strokeDashoffset:100},{strokeDashoffset:0,duration:1.2,ease:"power2.out"},t+0.2);
tl.to(numeral,{innerText:val,duration:0.8,snap:{innerText:1}},t+0.2); // count-up
```

## 58. Semantic-word-paint (user-drop batch #2: meaning colors)
```js
// each word span carries data-color; fired on whisper timestamps ±200ms
const paint={ai:"#DFFF00",tech:"#2D9CDB",doom:"#FF2020"};
gsap.to(span,{color:paint[span.dataset.k],duration:0.15});
```

## 59. Diorama-dataviz (user-drop batch #2: miniature scenes)
```js
tl.to(cam,{x:sx,y:sy,z:sz,duration:3,ease:"sine.inOut"},t);          // one visit per scene
tl.fromTo(numeral,{scale:0.8},{scale:1,duration:0.5,ease:"back.out(1.6)"},t+0.4);
```

## 60. Void-stage UI (user-drop batch #2: smallness as style)
```js
tl.fromTo(el,{scale:0},{scale:1,duration:0.3,ease:"back.out(1.8)"},onsetT); // quantized to librosa onsets
tl.to(cursor,{motionPath:{path:route},duration:0.4,ease:"power2.inOut"},t); // sole actor
tl.fromTo(ripple,{scale:0,opacity:1},{scale:3,opacity:0,duration:0.6},clickT); // click ripple
```

## 61. Behavior-contrast duet (user-drop batch #2: no-narration stories)
```js
gsap.to(actorA,{y:"+=8",duration:1,yoyo:true,repeat:-1,ease:"sine.inOut"}); // fidget loop
gsap.to(actorB,{y:"+=2",duration:3,yoyo:true,repeat:-1,ease:"sine.inOut"}); // near-frozen
// payoff beat: reveal contrast label pinned top
```

## 62. Waterline cross-section (user-drop batch #2: X-ray reveal)
```js
tl.to(camera,{y:"-=crossDist",duration:1.5,ease:"sine.inOut"},t);     // one move across the line
tl.to(scene,{filter:"hue-rotate(40deg) saturate(1.4)",duration:1.2},t+1.2); // grade flip on arrival
```

## 63. Prop-accumulation gag (user-drop batch #2: zero-cut comedy)
```js
setInterval(()=>{stack.append(sheet()); stack.style.transform=`translateY(-${n*sheetH}px)`;},1000);
tl.to(stack,{rotation:90,y:"+=200",duration:0.8,ease:"power2.in"},payoffT); // topple
tl.to(freeze,{opacity:1,duration:0.05},payoffT+0.8);                        // 0.3s freeze frame
```

## 64. Compound-vis (user-drop batch #2: physicalized math)
```js
setInterval(()=>{day++; mult*=1.01; dayEl.textContent="DAY "+day; multEl.textContent="×"+mult.toFixed(2);
  stair.append(step());},tick);
tl.to(cam,{scale:camS,y:camY,duration:2,ease:"sine.inOut"},fitT);     // pull back to keep framed
tl.to(summitGlow,{opacity:1,duration:1},endT);                        // summit glow + typewriter moral
```

## 65. VO-enacted UI (user-drop batch #2: UI as actor)
```js
tl.to(cursor,{x:bx,y:by,duration:0.4,ease:"power2.inOut"},t)
  .to(cursor,{scale:0.9,duration:0.08,yoyo:true,repeat:1},t+0.4);      // click
tl.to(proxy,{chars:n,duration:n*0.04,ease:"none",
  onUpdate(){bar.textContent=q.slice(0,Math.round(proxy.chars));}},t+0.45); // types with the VO word ±100ms
```

## 66. Lifeline-thread (user-drop batch #2: bond as light)
```js
tl.fromTo(thread,{strokeDashoffset:100},{strokeDashoffset:0,duration:2,ease:"power1.inOut"},t);
tl.to(thread,{opacity:0.25,duration:2},t2);                           // bond weakens
tl.to(family,{filter:"grayscale(1)",duration:2},t2);                  // scene dies with it
```

## 67. Negation-flip (user-drop batch #2: contradiction payoff)
```js
tl.to(line1,{y:-20,opacity:0,duration:0.5,ease:"power2.in"},t+2);
tl.fromTo(line2,{opacity:0,filter:"blur(8px)"},{opacity:1,filter:"blur(0px)",duration:0.8,ease:"power2.out"},t+2.5);
```

## 68. Metaphor-chart fusion (user-drop batch #2: diegetic dataviz)
```js
tl.to(candles,{scaleY:(i)=>v[i],transformOrigin:"bottom",stagger:0.08,ease:"power2.out"},t);
tl.to(winBar,{scaleY:1,duration:0.8,ease:"power3.out"},t+k);           // fires on the VO payoff word
```

## 69. Lens-inspected datum (user-drop batch #2: scale visualization)
```js
tl.to(lens,{x:tx,y:ty,duration:1.2,ease:"sine.inOut"},t);
tl.fromTo(datum,{scale:0.2},{scale:1,duration:0.6,ease:"back.out(2)"},t+1.2); // inside the lens
```

## 70. Dual-mind split (user-drop batch #2: contrast as insight)
```js
tl.fromTo([bubA,bubB],{scale:0},{scale:1,duration:0.4,ease:"back.out(1.8)",stagger:0.3},t);
tl.to(glyphs,{strokeDashoffset:0,stagger:0.1,duration:0.5},t+0.4);
tl.to(bubB,{opacity:0.3,duration:0.5},t+2.9);                         // wrong model dims on reveal word
```

## 71. Persistent-chapter-track (user-drop batch #2: explainer orientation)
```js
pills.forEach((p,i)=>tl.to(p,{opacity:1,duration:0.2},chapStart[i]));
tl.fromTo(fills[i],{scaleX:0},{scaleX:1,duration:chapDur,ease:"none",transformOrigin:"left"},chapStart[i]);
```

## 72. Portal-band (user-drop batch #2: hue-carrying wipe)
```js
tl.to(band,{y:"-120%",duration:0.9,ease:"power3.inOut"},t);
tl.to(outScene,{y:"-15%",duration:0.9,ease:"power3.inOut"},t);        // parallax beneath
```

## 73. Commentator-line (user-drop batch #3: fixed editorial caption)
```js
gsap.set(".commentator", {position:"fixed", top:"4vh", left:"5vw",
  fontSize:"15px", opacity:0.6, fontWeight:300});                  // no entrance, no exit
// it simply exists all runtime; change text at most once, hard-cut, no transition
```

## 74. Cutless-plane dolly (user-drop batch #3: zero-cut lateral move)
```js
gsap.to(".world", {x: () => -(document.querySelector(".world").scrollWidth - innerWidth),
  duration: 30, ease: "none"});                                   // ~600vw board, constant speed
// bg color-fields tile the board as zones; objects fire local timelines on zone entry
```

## 75. Keyword-metaphor bloom (user-drop batch #3: object-level visual pun)
```js
gsap.timeline()
  .to(".metaphor", {scale:0, transformOrigin:"50% 50%"})
  .to(".metaphor", {scale:1, duration:0.5, ease:"back.out(1.6)"}, "wordOnset")
  .to(".metaphor .bloom", {scale:1.15, duration:2.5, ease:"sine.inOut", yoyo:true, repeat:-1});
```

## 76. Light-blade reveal (user-drop batch #3: slit transition)
```js
gsap.timeline()
  .fromTo(".blade", {scaleX:0}, {scaleX:160, duration:0.6, ease:"power3.in"})
  .fromTo(".scene", {clipPath:"inset(0 50% 0 50%)"},
    {clipPath:"inset(0 0% 0 0%)", duration:0.6, ease:"power3.in"}, 0)
  .to(".blade", {opacity:0, duration:0.2}, 0.55);
// .blade: 3px white gradient bar, mix-blend screen + blurred duplicate
```

## 77. Held-card staging (user-drop batch #3: phantom hands)
```js
gsap.to(".card", {rotationX:3, rotationY:-3, duration:4,
  ease:"sine.inOut", yoyo:true, repeat:-1, transformPerspective:800});
gsap.to(".hand", {x:"+=6", y:"+=4", duration:5, ease:"sine.inOut", yoyo:true, repeat:-1});
```

## 78. Render-gag recursion (user-drop batch #3: in-world meta joke)
```js
gsap.to(".tl-bar", {scaleX:1, duration:1.4, ease:"power2.inOut", stagger:0.25,
  transformOrigin:"0 50%"});
gsap.to(".render-shimmer", {x:"100%", duration:1, repeat:-1, ease:"none"});
// gag rule: screen content MUST equal the next scene, revealed <=2s later
```

## 79. Tool-UI as set dressing (user-drop batch #3: selection marquees)
```js
gsap.set(".marquee", {border:"1px dashed rgba(255,255,255,0.4)"});
// 4 corner handles 8x8 white absolute; parent .marquee to the floating object
```

## 80. Glow-blob metamorphosis (user-drop batch #3: morphing diagram states)
```js
function toState(i, atTime){
  gsap.to(".geo-state", {opacity:0, scale:0.92, duration:0.8, ease:"sine.inOut"}, atTime);
  gsap.to(`.geo-state[data-i="${i}"]`, {opacity:1, scale:1, duration:0.8, ease:"sine.inOut"}, atTime);
}
// constant outer glow: blurred duplicate, mix-blend screen, every state
```

## 81. Timing-dot visualizer (user-drop batch #3: visual metronome)
```js
gsap.to(".tdot", {opacity:1, scale:1.35, duration:0.28, ease:"power2.out",
  stagger:{each:0.28, repeat:-1}});
// base: opacity 0.25, scale 1; dot color = piece's single accent
```

## 82. Focal-band grade (user-drop batch #3: persistent tilt-shift)
```js
gsap.set(".scene-blur", {filter:"blur(14px)",
  maskImage:"linear-gradient(transparent, black 35%, black 65%, transparent)",
  WebkitMaskImage:"linear-gradient(transparent, black 35%, black 65%, transparent)"});
gsap.to(".scene-blur", {y:40, duration:8, ease:"sine.inOut", yoyo:true, repeat:-1});
```

## 83. Loader-as-logo (user-drop batch #3: spinner as ident)
```js
gsap.to(".loader", {rotation:360, duration:1.2, ease:"none", repeat:-1});
document.querySelectorAll(".loader .dot").forEach((d,i) =>
  gsap.set(d, {opacity: 1 - i*0.13}));                            // trailing opacity by index
```

## 84. Micro-resolve (user-drop batch #3: anti-logo-sting closer)
```js
gsap.to(".final-word", {scale:0.35, opacity:0, duration:2, ease:"power1.in"});
gsap.to(".vignette", {opacity:1, scale:1.1, duration:2, ease:"sine.in"});
```

## 85. Serif-italic punch (user-drop batch #3: quiet emphasis)
```js
gsap.fromTo(".punch em", {opacity:0, y:8}, {opacity:1, y:0, duration:0.6,
  ease:"power2.out", delay:0.3});                                 // 0.3s after sans line lands
```

## 86. Tray-emergence list (user-drop batch #3: product dispenses chapters)
```js
tl.to('.card-1', {y:'-140%', duration:.7, ease:'elastic.out(1,0.55)', delay:VO_RULE_1})
  .to('.card-2', {y:'-140%', duration:.7, ease:'elastic.out(1,0.55)', delay:VO_RULE_2});
// card fires ON rule-word onset ±100ms; shrinks to corner as chapter badge
```

## 87. VO-icon substitution (user-drop batch #3: icon replaces the word)
```js
gsap.fromTo('.icon', {scale:0, rotate:-12}, {scale:1, rotate:0, duration:.3,
  ease:'back.out(2.2)'});                                         // on word onset ±100ms
// hold while sentence runs (~2s), then y:-20 fade for the next icon
```

## 88. Strike-shrink (user-drop batch #3: dataviz compression)
```js
tl.to('.old-value', {opacity:0, scale:.9, duration:.15})
  .fromTo('.strike', {scaleX:0}, {scaleX:1, duration:.22, ease:'power4.in', rotate:-12}, '<')
  .fromTo('.new-value', {scale:.6, opacity:0}, {scale:1, opacity:1, duration:.4,
    ease:'back.out(1.5)'}, '-=0.05');                            // soft hit at strike impact
```

## 89. Claim-pill stack (user-drop batch #3: accumulating argument ladder)
```js
claims.forEach((c,i)=>tl.fromTo(c,{y:24,opacity:0},{y:0,opacity:1,duration:.35,
  ease:'power3.out'},wordOnset[i]));                             // no exits; stack holds
```

## 90. Stage-polarity news grammar (user-drop batch #3: per-sentence palette flip)
```js
gsap.to('.stage', {backgroundColor: isShock ? '#1A230E' : '#E2E2E2',
  duration:.25, ease:'power2.inOut'});
gsap.fromTo('.card', {y:40, opacity:0}, {y:0, opacity:1, duration:.45, ease:'power3.out'});
// strict alternation: setup/shock/setup/shock; 2 colors, fixed meanings
```
---

## 91. SplitType line-mask reveal (the SplitText-classic we don't have)
SplitType gives us real **line** splits with `overflow:hidden` line masks — chars rising out of their own baseline per line, staggered by line index. None of our char-stagger recipes (#3) use line units or masks, so no duplication.
Library: `split-type` (npm; free MIT-compatible). CDN: `<script src="https://unpkg.com/split-type"></script>` or `https://cdn.jsdelivr.net/npm/[email protected]/umd/index.min.js`. API: `new SplitType(el, {types:'lines,words,chars'})` → `instance.lines / .words / .chars`, `instance.revert()` (re-split on resize).
```js
const split = new SplitType(".hero", {types:"lines"});
split.lines.forEach(l => l.style.overflow = "hidden"); // mask each line
tl.fromTo(split.lines, {yPercent:110}, {yPercent:0, duration:0.7,
  ease:"power4.out", stagger:0.09}, t);                  // lines roll up on their baseline
// per-line inner word stagger for luxe variant:
tl.fromTo(split.words, {yPercent:120, rotate:6}, {yPercent:0, rotate:0,
  duration:0.6, ease:"expo.out", stagger:{each:0.03, from:"start"}}, t);
```

## 92. splitting.js CSS-variable zero-JS stagger
splitting.js doesn't animate — it stamps `--char-index` / `--char-total` on each char span, so ONE CSS rule staggers any number of characters with `calc()`. Nothing in the bank uses index-variable math; it kills per-char JS loops for loops/waves.
Library: `splitting` (npm; splitting.js.org). Usage: `<h1 data-splitting>BREATHE</h1>` + `Splitting()`.
```css
/* stagger any keyframes with one rule: */
.split .char{animation: rise .6s cubic-bezier(.2,.7,.2,1) both;
  animation-delay: calc(var(--char-index) * 55ms);}
@keyframes rise{from{transform:translateY(60px);opacity:0;}to{transform:none;opacity:1;}}
/* CONTINUOUS WAVE with zero JS — negative delay turns the stagger into a phase: */
.split .char{animation: wave 1.6s ease-in-out infinite;
  animation-delay: calc(var(--char-index) * -90ms);}
@keyframes wave{0%,100%{transform:translateY(0)}50%{transform:translateY(-0.35em)}}
```

## 93. Terminal-decode scramble (per-char state machine)
Each letter independently cycles random glyphs, then locks left→right — the "hacker decrypt" reveal. Bank has typewriter (#4) but no scramble. Two options: GSAP's `ScrambleTextPlugin` (now bundled free with GSAP post-Webflow acquisition) or ~20 lines vanilla for headless renders where the plugin isn't loaded.
CDN: `https://cdn.jsdelivr.net/npm/gsap@3/dist/ScrambleTextPlugin.min.js`.
```js
// GSAP version:
gsap.registerPlugin(ScrambleTextPlugin);
tl.to(el, {scrambleText:{text:"DECODED", chars:"XO!#<>/|*", revealDelay:0.4,
  speed:0.6}, duration:1.4, ease:"none"}, t);
// vanilla version (no plugin, works anywhere):
function scramble(el, final, chars="!<>-_\\/[]{}—=+*^?#"){
  const fr=[...final]; let it=0;
  const iv=setInterval(()=>{ it+=1/3;
    el.textContent=fr.map((c,i)=> i<it?c : chars[Math.random()*chars.length|0]).join("");
    if(it>=fr.length) clearInterval(iv); }, 30); }
```

## 94. Neon-sign flicker (one bad tube)
Stacked `text-shadow` glows on dark bg, with ONE letter running an irregular on/off flicker keyframe (dropouts at 20%, 24%, 55% only) so the sign feels like it's dying. Bank has neon framing (#34) but no flicker behavior.
```css
.neon{color:#fff; text-shadow:0 0 6px #fff,0 0 12px #fff,0 0 24px #0fa,0 0 60px #0fa;}
.neon .bad{animation:flick 3s infinite;}          /* wrap one letter in .bad */
@keyframes flick{
  0%,18%,22%,25%,53%,57%,100%{opacity:1;}
  20%,24%,55%{opacity:.35; text-shadow:none;}     /* the dropout points */
}
```
```js
// GSAP version — randomize which letter is "bad" each loop:
tl.call(()=>{ const c=gsap.utils.random(chars); tl.fromTo(c,{opacity:1},
  {opacity:0.3, duration:0.05, repeat:7, yoyo:true, ease:"steps(1)"}, t); });
```

## 95. Glitch-slice text (clip-path + channel split)
Two `data-text` pseudo-copies (cyan / magenta) clipped to thin horizontal slices that jump with `steps(1)` timing while the real word stays still. Bank's #26 tears video bands; this is typographic glitch grammar.
```css
.glitch{position:relative;}
.glitch::before,.glitch::after{content:attr(data-text);position:absolute;inset:0;}
.glitch::before{color:#0ff; clip-path:inset(0 0 55% 0); animation:gl-a 2.6s steps(1) infinite;}
.glitch::after{color:#f0f; clip-path:inset(45% 0 0 0);  animation:gl-b 2.6s steps(1) infinite;}
@keyframes gl-a{0%,12%,20%,55%,100%{transform:translate(0);opacity:0;}
  13%{transform:translate(-5px,-2px);opacity:.9;} 16%{transform:translate(4px,1px);opacity:.9;}}
@keyframes gl-b{0%,15%,21%,60%,100%{transform:translate(0);opacity:0;}
  18%{transform:translate(5px,2px);opacity:.9;} 52%{transform:translate(-4px,-1px);opacity:.9;}}
```
*Recipe: keep fault windows <60ms and offset the two layers' fault times — separation reads as signal failure, overlap reads as shake.*

## 96. Kinetic marquee (seamless dual-copy band)
Infinite text band: duplicate content 2x, translateX -50%, loop forever with `linear`. Two variants from the harvest: opposite-direction tag pills and scroll-velocity-reactive speed. Bank has no marquee at all.
```js
// HTML: .marquee > .track > two identical <span class="seg"> copies
// GSAP version (easy speed control for audio-reactive):
const track=el.querySelector(".track");
const loop=gsap.to(track,{xPercent:-50, duration:12, ease:"none", repeat:-1});
// react to beat energy: loop.timeScale(1 + energy*2);
tl.set(track,{xPercent:0},t);
// pure-CSS variant: .track{animation:mq 14s linear infinite;}
// @keyframes mq{to{transform:translateX(-50%)}}
// EDGE FADE so the seam never shows:
// .marquee{mask-image:linear-gradient(90deg,transparent,#000 8%,#000 92%,transparent);}
```

## 97. Odometer rolling digits (stat reveals)
Each digit is a masked window over a vertical `9,0,1,2,…,9,0` track; roll with translateY (or real CSS-3D ten-sided prisms via `tactile-odometer`). Bank's count-up (#57) snaps numerals; this rolls like hardware.
Library: `tactile-odometer` (npm, MIT; `npx shadcn add @tactile/odometer`; source github.com/cipriantitire/tactile-ui-free) — true carry behavior (1,099→1,100 pulls tens/hundreds only at rollover).
```js
// hand-rolled GSAP version (each digit):
const inner = digit.querySelector(".track");       // track textContent = "901234567890"
inner.textContent = "90123456789" + targetDigit;    // "+1" offset handles wrap
tl.to(inner, {y:-(targetDigit+1)*lineH, duration:1.2, ease:"power3.out",
  stagger:{each:0.06, from:"end"}}, t);             // units roll first, like hardware
```

## 98. 3D char flip / split-flap (no WebGL)
Per-char `rotateX` flips on `perspective` containers — letters tumble in over their top edge, or airport-board split-flap plates with a two-stage bounce. Bank has no 3D-on-text recipes.
```js
// tumbling entrance (stagger = wave through the word):
tl.fromTo(chars, {rotationX:-90, opacity:0, transformPerspective:600,
    transformOrigin:"50% 100%"},
  {rotationX:0, opacity:1, duration:0.5, ease:"back.out(1.4)", stagger:0.05}, t);
// split-flap plate (airport board): flip plate then settle with overshoot
tl.fromTo(plate, {rotationX:0}, {rotationX:-88, duration:0.18, ease:"power2.in"}, t);
tl.to(plate, {rotationX:0, duration:0.22, ease:"power2.out"}, t+0.18);
tl.to(plate, {rotationX:-25, duration:0.1, yoyo:true, repeat:1}, t+0.4); // flap bounce
```

## 99. Self-drawing outline text (stroke → fill)
Text converted to SVG glyph paths (Figma/Illustrator "create outlines" or text-to-svg.com), `fill:transparent`, stroke draws via dashoffset, then fill fades in — the "pen writes, then ink fills" reveal. Bank has dash draws on rects/paths (#9,#34,#40) but never on glyph outlines.
```js
// paths = glyph outline paths; set dash to path length at build time
tl.fromTo(paths, {strokeDashoffset:(i,el)=>el.getTotalLength(), fillOpacity:0,
    stroke:"#fff", strokeWidth:2, fill:"#fff"},
  {strokeDashoffset:0, duration:1.4, ease:"power1.inOut", stagger:0.12}, t);
// ink fill lands after the trace:
tl.to(paths, {fillOpacity:1, duration:0.5, ease:"power2.in",
  stagger:0.12}, t+1.2);
// CSS: path{stroke-dasharray:var(--L); stroke-dashoffset:var(--L); fill-opacity:0;}
```

## 100. Gradient-stroke sweep on outline text
Outline (hollow) text with a moving gradient painted along its stroke — `background-clip:text` with an animated `background-position`, or animated `gradientTransform` on an SVG stroke. Bank's #20 has static hollow words; the moving gradient is new.
```css
.grad-stroke{color:transparent; -webkit-text-stroke:2px transparent;
  background:linear-gradient(100deg,#f0f,#0ff,#ff0,#f0f); background-size:300% 100%;
  -webkit-background-clip:text; background-clip:text;
  animation:sweep 4s linear infinite;}
@keyframes sweep{to{background-position:300% 0;}}
/* the "shine wipe" variant for lyric keywords: one pass on word onset:
   tl.fromTo(word,{backgroundPosition:"200% 0"},{backgroundPosition:"-100% 0",duration:1.1,ease:"power2.inOut"},w.t); */
```

## 101. Text-on-path kinetic reveal (animated startOffset)
SVG `<textPath>` with GSAP driving `startOffset`: words ride along a curve, spiral, or circle — arrive from -100%, settle at anchor, or loop forever. The GSAP forums' recommended answer to "SplitText on a motion path" is exactly this.
```js
<svg><path id="curve" d="M-100,400 Q540,100 1180,400" fill="none"/>
<text><textPath id="tp" href="#curve" startOffset="-100%">THE LINE ARRIVES</textPath></text></svg>
tl.to("#tp", {attr:{startOffset:"18%"}, duration:1.6, ease:"power3.out"}, t); // rides in
// infinite circular ticker: duplicate text 3x inside textPath on a <circle> path,
// gsap.to(tp,{attr:{startOffset:"100%"},duration:20,repeat:-1,ease:"none"});
```
*Caveat (verified WebKit bug 197147, since resolved): keep startOffset within -100%..200% on older Safari.*

## 102. Variable-font per-character weight wave
#19 drives `wght` on the whole element; this drives it PER CHARACTER with a traveling sine — the headline "breathes" letter by letter. Use SplitType chars (or splitting.js + CSS) and animate `font-variation-settings` per char. Needs a variable font with wght axis.
```js
const s = new SplitType(".breath", {types:"chars"});
s.chars.forEach((c,i)=>{ c.style.fontVariationSettings = `"wght" 400`;
  tl.to(c, {fontVariationSettings:`"wght" 900`, duration:0.35, ease:"sine.inOut",
    yoyo:true, repeat:-1, delay:i*0.08}, t); });   // traveling weight pulse
// CSS-only variant (splitting.js):
// .breath .char{animation:vf 1.8s ease-in-out infinite; animation-delay:calc(var(--char-index)*-120ms);}
// @keyframes vf{0%,100%{font-variation-settings:"wght" 300}50%{font-variation-settings:"wght" 800}}
```

## 103. Rotating-word cycler (kinetic headline swap)
Stack N words in the same slot; on each beat the current word rolls/flips out and the next rolls in (rotateX carousel or y-slide with mask). The whitneydoesai design-skill list and tricklekit both flag this as core kinetic-type grammar; bank has none.
```js
// .slot{overflow:hidden} > .word-stack > .word (absolutely stacked)
function cycle(i){ const next=(i+1)%words.length;
  tl.to(words[i], {yPercent:-110, duration:0.4, ease:"power3.in"}, t);
  tl.fromTo(words[next], {yPercent:110}, {yPercent:0, duration:0.5,
    ease:"back.out(1.5)"}, t+0.15);
  tl.add(()=>cycle(next), t+2.2); }                       // re-arm; drive t from beat grid
```

## 104. Liquid-displacement text (feTurbulence shimmer)
One hidden SVG filter (`feTurbulence` + `feDisplacementMap`) referenced as `filter:url(#liquid)` makes the whole headline ripple like water; animate `baseFrequency` with a sine for living motion. Text stays real/selectable text.
```html
<svg width="0" height="0"><filter id="liquid">
<feTurbulence id="turb" type="fractalNoise" baseFrequency="0.02" numOctaves="2" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="18"/></filter></svg>
<h1 style="filter:url(#liquid)">FLUID</h1>
```
```js
// animate: gsap.ticker or rAF sine on baseFrequency
gsap.ticker.add(()=>{ ph+=0.03;
  turb.setAttribute("baseFrequency", 0.015 + Math.sin(ph)*0.008); });
// ⚠ HYPERFRAMES WARNING: live SVG filters ~3x render cost (bank lesson, AGENTS.md).
// Prefer: render the shimmer once at 6fps into a displacement sprite, or pre-render
// a 2s loop and reuse. Keep scale ≤20.
```

## 105. Data-corruption burst (scramble → glitch → resolve)
Compound reveal: word enters scrambled (#93), then a 200ms glitch-slice burst (#95) tears it at the settle point, then it resolves clean. Tricklekit's `DecryptScramble` and wpdean's glitch generator both treat these as separate components; chaining them is the recipe.
```js
tl.to(el, {scrambleText:{text:final, chars:"!<>-_\\/[]{}=+*^?#", revealDelay:0.3},
  duration:1.2, ease:"none"}, t);
tl.add(()=>el.classList.add("glitch-burst"), t+1.2);       // 200ms of #95 slices
tl.add(()=>el.classList.remove("glitch-burst"), t+1.4);    // resolves clean
// .glitch-burst = #95 keyframes with animation-iteration-count:1, duration .2s
```

## 106. baffle.js obfuscation reveal
Baffle.js (npm `baffle`, camwiegert/baffle, MIT) is a dedicated text-obfuscation library: it cycles each char through a custom character set and resolves with per-char `speed`, revealing left-to-right or randomly — a lighter-weight, dependency-free alternative to ScrambleTextPlugin for the decode aesthetic.
```js
import baffle from "baffle";
const b = baffle(".secret", {characters:"█▓▒░<>/\\|", speed:60});
b.start();
tl.call(()=>b.reveal(1200), null, t);   // reveal over 1.2s; call .reveal() on the beat
```

---

## Sources consulted
- SplitType: npm `split-type` / unpkg / jsdelivr (`[email protected]/umd/index.min.js`); API via skypack/socket.dev README mirrors; learnwithhasan.com split-type guide
- splitting.js: splitting.js.org/guide.html; DeepWiki shshaw/Splitting CSS integration + CSS variables reference
- Scramble: GSAP ScrambleTextPlugin CDN (cdn.jsdelivr.net/npm/gsap@3/dist/ScrambleTextPlugin.min.js); CodePen SplitText+Scramble examples; forevercomponents.com kinetic-type/scramble-decode component
- Neon flicker: texteffects.dev flickering-text, yeswebdesigns.com neon tutorial, markodenic.com neon snippet, tricklekit.dev NeonFlicker
- Glitch slices: alvarotrigo.com CSS glitch tutorial, text-effects.colorion.co glitch + split-flap effects, wpdean.com glitch generator
- textPath: GSAP forums (animating textPath startOffset loops; SplitText-on-MotionPath thread recommending native textPath), MDN textPath
- Odometer: dev.to cipriantitire tactile-odometer (npm `tactile-odometer`, github cipriantitire/tactile-ui-free), ghostsandbox.dev odometer snippet
- Liquid filter: amitmerchant.com water-ripple SVG filter (baseFrequency `<animate>`), mitkov-systems.de liquid-glass tutorial, railsdesigner.com feDisplacementMap guide
- Marquee: nexgenlabs uitools kinetic-marquee (scroll-velocity reactive), freefrontend/codepen seamless-loop patterns
- Outlines/gradient stroke: svgator.com SVG text animation guide, flyriver.com text-stroke engineering, css-tricks.com handwriting-mask trick
- Variable fonts: css-irl.info variable-font-animation-with-splitting-js
- Rotating words / component kits: tricklekit.dev (47 React text components: CharStagger, DecryptScramble, NeonFlicker), whitneydoesai.com design-skill kinetic-type list
- motion/framer-motion: `motion` npm (formerly framer-motion) container/child `staggerChildren` variants; magicui TextAnimate (`by: text|word|character|line`, 10 built-in variants)

## Honest caveats
- Could not verify inside headless Chromium on this box: Safari-only textPath startOffset edge cases (rely on the WebKit bug record); `tactile-odometer` not npm-installed here — API taken from the author's dev.to article, not from running it.
- GSAP "100% free incl. premium plugins" claim comes from 2026-era articles (cssauthor.com, CodePen comments) — plausible post-Webflow, but verify the license before commercial distribution claims.
- splitting.js is in maintenance mode; split-type is the actively maintained successor (TypeScript, ~5x npm downloads per learnwithhasan.com).
- #104's HyperFrames perf warning is real and measured in our own AGENTS.md notes; treat as a conditional recipe.

## 107. white-breath beat
Fade-through-white ~0.7s → HOLD pure/tinted white 1.0–2.0s nearly still (caption continues over it) → fade out ~0.7s. Placed on sentence/CTA turns. Tint is semantic: pure `#FDFFFC`, golden-white, warm-white=sunlight, blue-white. Can carry a line icon blooming with it. Proven 5/9 top @innertune.affirmations reels. NOT a flash-cut (#23/#24 — those hide cuts, no hold, no caption).

## 108. center-italic word-swap captions
Heavy oblique grotesque (ExtraBold-Italic class), white + soft dark drop shadow, centered y≈50%. Only the current 1–2 spoken words on screen; chunk FULLY REPLACED per word boundary from whisper timings (per-boundary `tl.set()` textContent swaps; optional 0.12s y-pop), ≤3 words visible. Proven 5/9 top batch. NOT karaoke (no persistent sentence) — the anti-karaoke: presence without accumulation.

## 109. chapter-numeral veil
Giant numerals opening each list item: 0.6s fade/scale-in on the item's first word, hold through the item. 4 variants: translucent white serif 35% frame height; opaque gold 25%; offset-duet double outline (white+gold); blur-enter resolving on landing. Proven 4/9 top batch.

## 110. numeral-hero burst
One giant glowing numeral (~45% frame height, cyan + glow) over a radial warp-streak burst (~60 pink/magenta streaks); EXIT blooms into a white lens-flare orb that carries into the next vignette. `scale:0.6→1, 0.5s back.out(1.4)`; exit white radial `scale:0→3`, 1.0s. Single-instance ("90 days") — thin but precise; needs a second proving reel.

## 111. emphasis-bloom
Soft radial white lens-flare (screen blend, ~25% frame) swelling 0.5s exactly on a spoken emphasis word, decaying 0.8s, placed off-center. Radial-gradient div `scale:0.3→1, opacity:0→0.9→0`, 1.3s total. Proven twice.

## 112. prayer-scroll
60s = ONE text column scrolling up at constant LINEAR 32.5px/s (≈1.16 lines/s reading pace), thin white grotesque on textured near-black. Zero cuts, zero VO, zero per-line entrances; music-only (~104 BPM). Column `y:0→-(contentH-viewportH)`, `ease:"none"`. Proven 60.3s, 20K likes.

## 113. desire-hologram
The wished future rendered as hologram over the photo: golden candlestick arrow over a money scene; blue wireframe house blueprint over a villa. Additive thin SVG lines + glow, slow breathe (`opacity 0→0.85` 0.8s + `y:±8` sine loop).

## 114. prop-anchor
A photographic prop (evil-eye bead string) fixed on the frame edge persisting across ALL scenes, composited into each photo; the closer = macro push INTO the prop (single bead + bokeh, `scale:1→2.2`, 1.2s). Brand chrome + continuity without cuts.

## 115. whip-blur wipe
Full-frame DIRECTIONAL motion-blur smear (horizontal, 0.3–0.4s) as the scene transition; caption smears with the frame. `filter:blur(14px) + x:±60`, 0.35s `power2.inOut`, scenes crossfading underneath.

## 116. caps-over-light stack
Two-tier caption: bold white ALL-CAPS keyword line on TOP + light regular lowercase continuation BELOW, centered y≈30%, appearing SIMULTANEOUSLY (one entrance, 0.3s). Proven: "MONEY / is coming" beats + CTAs.

## 117. technical-plate chrome
Thin 1–2px line-art figures on black + technical-drawing furniture: measurement callouts ("PLATE 2 • 44.2 MM"), timeline rulers, registration marks, 5-dot list-progress rail. Semantic: white outline=self, gold halftone=guide. Figures near-static; callouts fade on VO mention. True karaoke captions. Proven 67.6s + seamless loop. (→ excalidraw-studio)

## 118. static card — photo + keyword (zero-motion format)
One still photo + static text for the WHOLE reel (16.2s), zero motion (frame-diff ≈ compression noise), music-only, loops trivially by construction. Type: inline light/bold keyword ("One in a million", 12K likes).

## 119. serif-gold CTA lockup
Closer card treatments, all HARD ends: (a) title-case gold serif display (4 lines) over glowing prop; (b) logo-burst (large glowing heart-infinity logo over nebula/code-rain); (c) product shot (hand + smartphone, glowing logo on screen). Proven 5/9 top batch.

## 120. quoted-keyword comment ender
Final 3–5s: the comment keyword in QUOTATION MARKS as the video's largest type (serif caps, glowing: `"HEAL"`, `"MIND"`, `"VIBE"`) + small benefit line; VO: "comment, [word], and we'll [benefit]." The quotes quote the exact comment text. End card, keyword 180–220px serif caps + glow, benefit 28–36px below, 0.5s entrance, ≥2.5s hold, no SFX. Proven 6/9 mid batch; top-4 mid-batch ALL use it — the growth mechanic.

## 121. caption-carry flash cut
Caption layer INDEPENDENT of scene layer: captions bridge white-flash cuts (0.2s ramp → 2-frame white hold → 0.07s fade), shifting white→gray for legibility. Captions live in a separate absolutely-positioned div above the scene stack; never parent captions to scenes. Proven 3 reels.

## 122. color-breath interlude
Sustained 2–3s FLAT teal→dark gradient card mid-video with only a tiny centered caption — a chapter rest, not a transition. Full-frame gradient div, 2–3s hold, 0.5s fades, at act breaks. Breath-beat family with #107 (#107=white/transitional; #122=colored/full card).

## 123. hero-word display beat
Two-tier type rhythm: full beats where ONE VO keyword/pun is blown up to ~30% frame height as display type (3 font treatments proven: glowing white serif-italic, bold white sans caps, gold serif roman — the device is font-agnostic), alternating with small-caption beats. Hold 2.5–4.5s, hard cut in/out, never combined with small captions.

## 124. word-illustrated montage
EVERY spoken word gets a bespoke full-bleed AI illustration, hard-cut at whisper word boundaries (~2.6–3 cuts/s for 85s+), word overlaid center in transitional serif (~48px, color adapted to image). ~200+ illustrations, semantically mapped. The cut rate IS the effect. Per word `tl.set()` image+text swaps (seek-safe); content words literal, function words abstract. Proven 90s, 238 words.

## 125. turn-card pivot
Mid-video the illustration layer drops out and a giant serif-caps statement card carries the narrative turn ("BUT HERE'S / THE POWERFUL / TRUTH:", gold, 64–80px, ~3s hold), then illustrations resume. The turn = visual→typographic flip. Single-instance (29s).

## 126. ornate engraved frame
Vintage framing device: hero visual inside a decorative engraved gold border (filigree corners, thin double rules `#C9A24A` 1–2px) on dark; static or 6s drift. Single-instance.

## 127. portal-window stage
Fixed 3-zone layout: persistent top series-header, centered rounded-rect portal window (~70% width, barrel-distort vignette) with visuals cross-cutting per ~5s beat, glowing badge bottom-center. Spoken words (1–3) overlay the portal with adaptive color. Proven 62.8s.

## 128. handwritten-voice caption essay
Music-only narrative carried entirely by full-sentence handwriting captions (Caveat-class script, white + soft glow, 40–48px, ≤3 lines, centered ~60%), one per ~6.4s scene, ellipsis flow across beats, over a 136 BPM pulsing bed. The font IS the voice. Proven 58s, 6.4K likes.

## 129. giant list-numeral scene
The numeral IS the scene: giant glowing gold serif numeral (~40% height) as a full 3–4s beat marking list position, no supporting illustration. Single-instance.

## 130. phrase-card caption ladder
2–4-word bold white sans cards, 2px dark stroke, centered ~55% height (mid-frame), swapped per VO phrase (~1.2–1.8s) via `tl.set()` on whisper phrase starts — on a layer INDEPENDENT of scenes (see #121). Proven 5/9 mid batch.

## 133. card-stage float
Layout formula: full 9:16 black void; artwork in a centered rounded-rect card (~y20–75%, radius ~48px); persistent circular brand watermark at card bottom (~y63%, ~90px); captions over card center; letterbox zones carry hook/CTA chrome. `#stage{background:#000}` + `.card{inset:20% 0 25% 0; border-radius:48px; overflow:hidden}`. Proven 4/9 low batch.

## 134. blur-swipe word swap
Signature caption EXIT: outgoing 1–3 word chunk smears horizontally (`x:-160, blur(14px), opacity:0, 0.22s power3.in`) while the next pops in from the right (`x:160→0, blur→0, 0.25s power3.out`, +0.05s).

## 135. sideways canvas
Author 1920×1080 landscape, rotate the whole stage −90° for 9:16 delivery (exact 16:9→9:16, zero crop); text rotates with it (vertical reading). The rotation IS the hook (pattern interrupt). Single-instance, 5-scene music-only reel.

## 136. full-runtime hook+CTA letterbox
The card-stage letterbox zones carry a PERSISTENT top hook + bottom CTA 100% of runtime, no entrances. Engagement chrome, not end-frame discipline. Proven 3/9 low batch.

## 137. stack-and-swipe line engine
Words stack vertically in a centered ladder: each spoken word blur-pops in below the previous, earlier words dim to 0.35 but persist; at line end the whole stack exits via #134 swipe. Proven: "I am" mantra reel (ladder deepens 1→4 in outro).

## 138. mantra-acceleration ramp
Final third runs word density 3–4× faster (130→200+ WPM), caption stack deepens with density, climax on fastest chant, then 1–2s caption-less music tail. Grid the VO, multiply onset density in the final act. (→ studio-audio)

## 139. rotating-persona VO
One continuous narration; the speaker's face hard-cuts to a DIFFERENT AI person per VO sentence — the identity swap IS the scene transition (inverse of host-character anchor). Keep framing/lighting/caption position constant; only the face changes. (→ ai-presenter)

## 140. serif-echo thesis
One-beat emphasis: the thesis line renders as large italic serif stacked directly above its small bold-sans word-track twin; serif exits after ~1.2s. `fromTo(serif,{opacity:0,y:14}→{1,0},0.5s power2.out)` at the thesis beat. Single-instance.

## 141. ghost-double word
Active caption word carries ONE enlarged dim duplicate locked behind it (scale 1.6×, opacity 0.25, blur 8px, same center) — the word reads as radiating. Single-word captions only. Proven: "BREATHING", "ABUNDANCE".

## 142. caption hue-follow
Whole-caption recolor per SCENE cut from a fixed scene→accent map (red condensed on fire scene, white on cosmic, white italic serif on instruction). `tl.to(caption,{color:accent,0.25s})` at each cut.

## 143. captions-decoupled-from-VO
Caption track as an INDEPENDENT affirmation layer: 10 words of VO (2.5–13.6s) but affirmation captions continue to 20s+ on their own rhythm. A VO-ignoring caption layer — new vs every bank tying captions to VO ±200ms. (→ studio-audio)

## 144. static card — script + serif (zero-motion format)
One still photo + static text for the whole reel (10s), zero motion, music-only. Type: script headline + serif-italic quote (1.1K likes). Companion to #118 (different type treatment, same format).

## 145. found-footage affirmation
Anti-format: candid phone footage (handheld, natural light, no AI/card/chrome) + sparse meme-outline word captions, hard cut to black CTA end card. Inverts every house parameter — and underperforms (250 likes). Banked as a negative result: the audience is trained on the card-stage/illustration grammar.

---
*Recipes 107–145 harvested 2026-10-31 from @innertune.affirmations (27 reels, like-ranked; true view ranking needs live-browser enumeration — see `../innertune-harvest/ENUMERATION_SPEC.md`). Full params: `../innertune-harvest/HARVEST.md`. R131–R132 unassigned (kept unique across harvest workers).*

---

## Template re-homing index

Per the studio's templates-by-template rule, techniques that belong to a
template's grammar are OWNED by that template (implemented in its
`motifs.py`/engine, documented in its README). The bank stays an index —
one-line pointers below, no second implementations.
Full map: `REHOMING.md`.

- **she.explained** (`../templates/she-explained/`): #55, #58, #64, #87, #119, + shared #68, #75, #97
- **neuronvisuals** (`../templates/neuronvisuals/`): R61, R52, R84, + shared #68, #75, #97
- **mindsetvibrations** (`../templates/mindsetvibrations/`): R23, R123, R124, R143 (direct); R129, R108, R118/R144, R136 (related/partial). Divergences: NOT R6, NOT R120.
- **Shared** (bank keeps the general device; each template owns its adaptation): #68 → she.explained + neuronvisuals; #75 → she.explained + neuronvisuals; #97 → she.explained + neuronvisuals.
