#!/usr/bin/env python3
"""Build full 94s Excalidraw-style video from beats_xc.py + doodles.py."""
import json
from beats_xc import BEATS_XC
from doodles import DOODLES_JS

PROJ = "/home/hatch/workspace/motion-reels/excalidraw-full"
DUR = 94.2

beats_json = json.dumps(BEATS_XC)

LIB_JS = r"""
var INK="#1E1E1E", RED="#E5484D";
function mk(t,c,p){var d=document.createElement(t||"div");if(c)d.className=c;if(p)p.appendChild(d);return d;}
function svgEl(n,attrs,parent){var e=document.createElementNS("http://www.w3.org/2000/svg",n);for(var k in attrs)e.setAttribute(k,attrs[k]);if(parent)parent.appendChild(e);return e;}
function mkSvg(w,h,parent,style){var s=document.createElementNS("http://www.w3.org/2000/svg","svg");s.setAttribute("width",w);s.setAttribute("height",h);s.setAttribute("class","doodle");if(style)s.setAttribute("style",style);if(parent)parent.appendChild(s);return s;}
function dots(D){var d=mk("div","",D);d.style.cssText="position:absolute;inset:-40px;background-image:radial-gradient(circle,rgba(30,30,30,0.10) 2px,transparent 2.4px);background-size:48px 48px;";return d;}
function drawOn(path,t,dur){tl.fromTo(path,{strokeDasharray:100,strokeDashoffset:100},{strokeDashoffset:0,duration:dur||0.6,ease:"power1.inOut"},t);}
function writeWord(sel,t,jit){tl.fromTo(sel,{autoAlpha:0,x:-24,rotation:jit||0},{autoAlpha:1,x:0,duration:0.26,ease:"power2.out"},t);
  tl.fromTo(sel,{clipPath:"inset(0 100% 0 0)"},{clipPath:"inset(0 0% 0 0)",duration:0.28,ease:"power1.out"},t);}
function beat(n){var D=mk("div","beat",stage);D.id="b"+n;dots(D);return D;}
function show(D,cut,end){tl.set(D,{display:"block"},cut);tl.set(D,{display:"none"},end);
  var v=mk("div","vig",D);}
function shake(t){tl.to("#stage",{x:-14,duration:0.05},t).to("#stage",{x:10,duration:0.05},t+0.05).to("#stage",{x:0,duration:0.06},t+0.1);}
function stampHero(D,b){
  var h=b.hero; if(!h) return;
  var el=mk("div","hw",D); el.textContent=h[0];
  el.setAttribute("data-layout-allow-overlap","true");
  var col=b.hero_color==="red"?RED:INK;
  el.style.cssText+="position:absolute;top:"+(b.htop||760)+"px;left:0;width:1080px;text-align:center;font-size:"+h[2]+"px;font-weight:700;color:"+col+";";
  tl.fromTo(el,{scale:2.0,autoAlpha:0,rotation:-5},{scale:1,autoAlpha:1,rotation:-2,duration:0.45,ease:"back.out(1.6)"},h[1]);
  (b.hfx||[]).forEach(function(f){
    if(f==="shake")shake(h[1]);
    if(f==="circle")roughCircle(D,tl,h[1]+0.24,90,700,900,340,"red",12,0.5);
    if(f==="x"){var s=mkSvg("900","340",D,"left:90px;top:700px;filter:url(#roughen);");
      var x1=svgEl("path",{d:"M300,90 L620,260",pathLength:100,"class":"draw red","stroke-width":10},s);
      var x2=svgEl("path",{d:"M620,90 L300,260",pathLength:100,"class":"draw red","stroke-width":10},s);
      drawOn(x1,h[1]+0.55,0.25);drawOn(x2,h[1]+0.68,0.25);}
    if(f==="scribble")scribbleOut(D,tl,h[1]+0.5,90,730,14);
  });
}
function writeWords(D,words,top,size,bold,hl){
  if(!words||!words.length)return;
  var box=mk("div","",D);
  box.setAttribute("data-layout-allow-overlap","true");
  box.style.cssText="position:absolute;top:"+top+"px;left:0;width:1080px;text-align:center;padding:0 70px;";
  words.forEach(function(w,i){
    var s=mk("span","hw",box); s.textContent=w[0]; s.style.opacity=0;
    var col=(hl&&hl[w[0]]==="red")?RED:INK;
    s.style.cssText+="font-size:"+size+"px;font-weight:"+(bold?700:600)+";margin:0 9px;color:"+col+";";
    writeWord(s,w[1],(i%2?1.8:-1.8));
  });
}
function renderBeat(b){
  var D=beat(b.n); show(D,b.cut,b.end);
  writeWords(D,b.words,b.wtop,b.wsize,b.wbold,b.hl);
  if(b.words2)writeWords(D,b.words2,b.w2top,b.w2size,false,null);
  if(b.doodle){
    var d=b.doodle;
    var dy=(b.hero?460:d[3]);
    var S=mkSvg("700","700",D,"left:"+d[2]+"px;top:"+dy+"px;filter:url(#roughen);");
    var fn=DOODLE_FN[d[0]];
    if(fn)fn(S,tl,d[1],d[4]);
    if(b.hero&&!b.htop)b.htop=1180;
  }
  stampHero(D,b);
}
"""

HTML = """<!doctype html>
<html lang="en" data-resolution="portrait">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<script src="assets/vendor/gsap.min.js"></script>
<style>
@font-face{font-family:"Caveat";src:url("assets/fonts/Caveat.ttf") format("truetype");font-display:block;}
*{margin:0;padding:0;box-sizing:border-box;}
html,body{width:1080px;height:1920px;overflow:hidden;background:#F5F1E8;}
#stage{position:relative;width:1080px;height:1920px;overflow:hidden;background:#F5F1E8;}
.beat{position:absolute;inset:0;width:1080px;height:1920px;display:none;}
.hw{font-family:"Caveat",cursive;color:#1E1E1E;}
.doodle{position:absolute;overflow:visible;}
.doodle path,.doodle circle,.doodle ellipse,.doodle rect,.doodle line{fill:none;stroke:#1E1E1E;stroke-linecap:round;stroke-linejoin:round;}
.doodle .red{stroke:#E5484D;}
.draw{stroke-dasharray:100;stroke-dashoffset:100;}
.vig{position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse at center,rgba(0,0,0,0) 60%,rgba(60,40,20,0.12) 100%);}
</style>
</head>
<body>
<div id="stage" data-composition-id="main" data-start="0" data-duration="94.2" data-width="1080" data-height="1920">
<svg width="20" height="20" style="position:absolute" aria-hidden="true"><defs>
<filter id="roughen" x="-20%" y="-20%" width="140%" height="140%">
<feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="3" seed="7" result="n"/>
<feDisplacementMap in="SourceGraphic" in2="n" scale="5"/>
</filter>
</defs></svg>
</div>
<script>
(function(){
window.__timelines=window.__timelines||{};
var tl=gsap.timeline({paused:true});
var stage=document.getElementById("stage");
var BEATS=__BEATS__;
__LIB__
__DOODLES__
BEATS.forEach(renderBeat);
tl.set({},{duration:0.01},94.2);
window.__timelines["main"]=tl;tl.seek(0);
})();
</script>
</body>
</html>
"""

def main():
    out = HTML.replace("__BEATS__", beats_json).replace("__LIB__", LIB_JS).replace("__DOODLES__", DOODLES_JS)
    open(f"{PROJ}/index.html", "w").write(out)
    print(f"wrote index.html ({len(out)//1024}KB, {len(BEATS_XC)} beats)")

if __name__ == "__main__":
    main()
