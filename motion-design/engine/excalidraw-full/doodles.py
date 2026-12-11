# Doodle library: JS functions. Each doodle(S, tl, t0) draws into SVG S.
# S is positioned by the caller. All paths use class "draw" for draw-on animation.
DOODLES_JS = r"""
function P(d,cls,t0,dur,sw){return {d:d,cls:cls||"",t0:t0||0,dur:dur||0.5,sw:sw||7};}
function drawDoodle(S,tl,t0,parts){
  parts.forEach(function(p,i){
    var e=svgEl("path",{d:p.d,pathLength:100,"class":"draw "+p.cls,"stroke-width":p.sw},S);
    drawOn(e,t0+p.t0,p.dur);
  });
}
function drawCircle(S,tl,t0,cx,cy,r,cls,sw,dur){
  var e=svgEl("circle",{cx:cx,cy:cy,r:r,pathLength:100,"class":"draw "+(cls||""),"stroke-width":sw||7},S);
  drawOn(e,t0,dur||0.5);
}
function drawRect(S,tl,t0,x,y,w,h,cls,sw,dur,rx){
  var e=svgEl("rect",{x:x,y:y,width:w,height:h,rx:rx||10,pathLength:100,"class":"draw "+(cls||""),"stroke-width":sw||7},S);
  drawOn(e,t0,dur||0.5);
}
function drawText(S,tl,t0,x,y,str,size,fill,tanchor){
  var e=svgEl("text",{x:x,y:y,"text-anchor":tanchor||"middle","font-size":size,"font-family":"Caveat","font-weight":700,fill:fill||"#1E1E1E",stroke:"none"},S);
  e.textContent=str; tl.fromTo(e,{autoAlpha:0},{autoAlpha:1,duration:0.25},t0);
}
/* --- the doodles --- */
function doodle_mirror(S,tl,t0){
  drawRect(S,tl,t0,60,20,300,380,"",8,0.7,40);
  drawDoodle(S,tl,t0+0.4,[P("M210,400 L210,540 M140,600 L280,600 M210,540 L140,600 M210,540 L280,600","",0,0.5,7)]);
  drawDoodle(S,tl,t0+0.7,[P("M120,90 L170,140 M140,70 L180,110","",0,0.3,5)]);
}
function doodle_eye(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M40,150 Q280,40 520,150 Q280,260 40,150","",0,0.5,9)]);
  drawCircle(S,tl,t0+0.25,280,150,52,"",8,0.35);
  var g=svgEl("circle",{cx:262,cy:132,r:12,fill:"#1E1E1E",stroke:"none"},S);
  tl.fromTo(g,{autoAlpha:0},{autoAlpha:1,duration:0.15},t0+0.55);
  tl.to(g,{x:-36,duration:0.25,ease:"power2.inOut"},t0+0.7);
  tl.to(g,{x:36,duration:0.3,ease:"power2.inOut"},t0+0.97);
}
function doodle_barchart(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M60,480 L640,480 M60,480 L60,80","",0,0.4,8)]);
  [[150,380],[300,280],[450,120]].forEach(function(br,i){
    var r=svgEl("rect",{x:br[0],y:br[1],width:110,height:480-br[1],pathLength:100,"class":"draw","stroke-width":7},S);
    tl.fromTo(r,{scaleY:0,transformOrigin:"50% 100%"},{scaleY:1,duration:0.4,ease:"back.out(1.5)"},t0+0.3+i*0.18);
  });
  drawDoodle(S,tl,t0+0.9,[P("M120,420 C260,340 380,220 520,110 M480,110 L522,108 L508,150","red",0,0.45,9)]);
}
function doodle_globe(S,tl,t0){
  drawCircle(S,tl,t0,200,200,150,"",8,0.6);
  var e=svgEl("ellipse",{cx:200,cy:200,rx:70,ry:150,pathLength:100,"class":"draw","stroke-width":5},S);drawOn(e,t0+0.3,0.4);
  drawDoodle(S,tl,t0+0.5,[P("M55,200 L345,200 M80,130 L320,130 M80,270 L320,270","",0,0.4,5)]);
}
function doodle_calendar(S,tl,t0,label){
  drawRect(S,tl,t0,60,40,400,440,"",8,0.6,18);
  drawDoodle(S,tl,t0+0.3,[P("M160,40 L160,10 M360,40 L360,10 M60,140 L460,140","",0,0.35,6)]);
  for(var r=0;r<2;r++)for(var q=0;q<3;q++){
    (function(r,q){var c=svgEl("rect",{x:80+q*128,y:170+r*140,width:112,height:120,rx:8,pathLength:100,"class":"draw","stroke-width":4,opacity:0.7},S);
    drawOn(c,t0+0.5+(r*3+q)*0.08,0.25);})(r,q);
  }
  if(label){drawText(S,tl,t0+0.9,144,262,label,44,"#1E1E1E");
    var rc=svgEl("ellipse",{cx:144,cy:225,rx:82,ry:74,pathLength:100,"class":"draw red","stroke-width":8},S);
    drawOn(rc,t0+1.0,0.4);}
}
function doodle_star(S,tl,t0,label){
  drawDoodle(S,tl,t0,[P("M280,60 L330,200 L480,200 L360,290 L410,430 L280,340 L150,430 L200,290 L80,200 L230,200 Z","",0,0.7,9)]);
  if(label)drawText(S,tl,t0+0.6,280,295,label,64,"#E5484D");
  drawDoodle(S,tl,t0+0.8,[P("M280,10 L280,34 M90,90 L108,108 M470,90 L452,108 M60,280 L84,280 M500,280 L476,280","",0,0.3,6)]);
}
function doodle_phone(S,tl,t0){
  drawRect(S,tl,t0,80,30,200,400,"",9,0.6,30);
  drawDoodle(S,tl,t0+0.4,[P("M110,120 L250,120 M110,170 L250,170 M110,220 L200,220","",0,0.35,5)]);
  drawCircle(S,tl,t0+0.6,180,380,16,"",6,0.2);
  drawDoodle(S,tl,t0+0.7,[P("M40,200 q-30,-40 0,-80 q30,-40 0,-80 M320,200 q30,-40 0,-80 q-30,-40 0,-80","",0,0.4,6)]);
}
function doodle_crowd(S,tl,t0){
  [120,280,440].forEach(function(x,i){
    drawCircle(S,tl,t0+i*0.15,x,120,44,"",7,0.3);
    drawDoodle(S,tl,t0+0.1+i*0.15,[P("M"+(x-60)+",240 Q"+x+",180 "+(x+60)+",240","",0,0.3,7)]);
  });
  drawDoodle(S,tl,t0+0.6,[P("M80,320 L520,320 M500,300 L522,320 L500,340","",0,0.3,6)]);
}
function doodle_race(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M60,200 C200,180 300,220 420,200 M380,180 L422,200 L380,220","",0,0.5,8)]);
  drawDoodle(S,tl,t0+0.3,[P("M60,320 C220,300 340,340 480,300 M440,280 L482,300 L440,320","red",0,0.5,8)]);
  drawText(S,tl,t0+0.7,540,240,"you",40,"#E5484D");
}
function doodle_checklist(S,tl,t0){
  [0,1,2].forEach(function(i){
    var y=80+i*110;
    drawRect(S,tl,t0+i*0.2,60,y,70,70,"",7,0.3,10);
    drawDoodle(S,tl,t0+0.15+i*0.2,[P("M75,"+(y+35)+" L95,"+(y+55)+" L120,"+(y+20),"",0,0.25,7)]);
    drawDoodle(S,tl,t0+0.2+i*0.2,[P("M160,"+(y+45)+" L420,"+(y+45),"",0,0.3,6)]);
  });
}
function doodle_bolt(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M300,40 L180,320 L280,320 L220,560 L420,260 L310,260 L380,40 Z","",0,0.6,9)]);
}
function doodle_speech(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M80,80 L480,80 L480,300 L220,300 L160,380 L180,300 L80,300 Z","",0,0.6,8)]);
  drawDoodle(S,tl,t0+0.4,[P("M130,160 L430,160 M130,220 L350,220","",0,0.35,6)]);
}
function doodle_flatline(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M60,200 L480,200","",0,0.5,8)]);
  drawDoodle(S,tl,t0+0.4,[P("M440,160 L520,240 M520,160 L440,240","red",0,0.3,10)]);
}
function doodle_car(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M80,280 L110,200 L200,180 L340,180 L420,240 L480,260 L480,320 L80,320 Z","",0,0.6,8)]);
  drawCircle(S,tl,t0+0.4,170,340,36,"",7,0.3);drawCircle(S,tl,t0+0.5,390,340,36,"",7,0.3);
  drawDoodle(S,tl,t0+0.6,[P("M40,220 L10,220 M40,280 L0,280 M40,340 L10,340","",0,0.3,6)]);
}
function doodle_stopsign(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M180,60 L360,60 L460,160 L460,340 L360,440 L180,440 L80,340 L80,160 Z","",0,0.6,9)]);
  drawText(S,tl,t0+0.5,270,300,"P",120,"#E5484D");
}
function doodle_battery(S,tl,t0,level){
  drawRect(S,tl,t0,100,140,280,160,"",9,0.5,20);
  drawDoodle(S,tl,t0+0.3,[P("M380,190 L410,190 L410,250 L380,250","",0,0.2,8)]);
  var lv=level==null?0.7:level;
  var fill=svgEl("rect",{x:120,y:160,width:240*lv,height:120,fill:"#E5484D",stroke:"none",rx:10},S);
  tl.fromTo(fill,{scaleX:0,transformOrigin:"0% 50%"},{scaleX:1,duration:0.5,ease:"power2.out"},t0+0.5);
}
function doodle_fade(S,tl,t0){
  [[60,0.9],[60,0.6],[60,0.35],[60,0.15]].forEach(function(r,i){
    var p=svgEl("path",{d:"M60,"+(120+i*70)+" L"+(60+r[0]*5)+","+(120+i*70),pathLength:100,"class":"draw","stroke-width":8,opacity:r[1]},S);
    drawOn(p,t0+i*0.15,0.35);
  });
}
function doodle_trophy(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M190,80 L350,80 L330,280 L210,280 Z","",0,0.5,9)]);
  drawDoodle(S,tl,t0+0.3,[P("M190,120 C120,120 120,220 200,230 M350,120 C420,120 420,220 340,230","",0,0.4,7)]);
  drawDoodle(S,tl,t0+0.5,[P("M270,280 L270,360 M200,400 L340,400 M230,360 L310,360","",0,0.4,7)]);
  drawDoodle(S,tl,t0+0.8,[P("M270,140 L270,220","red",0,0.25,8)]);
}
function doodle_gears(S,tl,t0){
  drawCircle(S,tl,t0,200,200,90,"",8,0.5);
  drawCircle(S,tl,t0+0.2,200,200,30,"",7,0.3);
  drawCircle(S,tl,t0+0.4,380,280,60,"",8,0.4);
  drawCircle(S,tl,t0+0.55,380,280,18,"",6,0.25);
  for(var i=0;i<8;i++){var a=i/8*Math.PI*2;
    drawDoodle(S,tl,t0+0.3,[P("M"+(200+Math.cos(a)*90)+","+(200+Math.sin(a)*90)+" L"+(200+Math.cos(a)*115)+","+(200+Math.sin(a)*115),"",0,0.15,7)]);}
}
function doodle_moods(S,tl,t0){
  drawCircle(S,tl,t0+0.1,150,180,70,"",7,0.4);
  drawDoodle(S,tl,t0+0.3,[P("M110,200 Q150,240 190,200","",0,0.25,6)]);
  drawCircle(S,tl,t0+0.4,400,180,70,"",7,0.4);
  drawDoodle(S,tl,t0+0.6,[P("M360,220 Q400,180 440,220","",0,0.25,6)]);
  drawDoodle(S,tl,t0+0.7,[P("M250,180 L300,180 M300,160 L322,180 L300,200","red",0,0.3,7)]);
}
function doodle_rocket(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M270,60 C340,140 360,260 330,380 L210,380 C180,260 200,140 270,60","",0,0.6,9)]);
  drawCircle(S,tl,t0+0.4,270,180,36,"",7,0.3);
  drawDoodle(S,tl,t0+0.55,[P("M210,380 L170,460 M330,380 L370,460 M270,380 L270,470","red",0,0.35,8)]);
  drawDoodle(S,tl,t0+0.7,[P("M180,300 L120,320 M360,300 L420,320","",0,0.25,6)]);
}
function doodle_target(S,tl,t0){
  drawCircle(S,tl,t0,270,220,130,"",8,0.5);
  drawCircle(S,tl,t0+0.2,270,220,85,"",7,0.4);
  drawCircle(S,tl,t0+0.35,270,220,40,"red",8,0.3);
  drawDoodle(S,tl,t0+0.6,[P("M470,60 L300,190 M320,170 L298,192 L330,196","red",0,0.35,8)]);
}
function doodle_wrenchx(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M150,420 L330,240 M300,180 L360,120 M330,240 L390,300","",0,0.5,9)]);
  drawDoodle(S,tl,t0+0.4,[P("M340,100 C380,80 420,100 420,140 M360,120 L420,140","",0,0.3,8)]);
  drawDoodle(S,tl,t0+0.6,[P("M180,120 L360,300 M360,120 L180,300","red",0,0.35,10)]);
}
function doodle_fork(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M270,420 L270,240 M270,240 L120,100 M270,240 L420,100","",0,0.6,9)]);
  drawDoodle(S,tl,t0+0.5,[P("M100,80 L122,102 L96,116 M400,80 L422,102 L396,116","red",0,0.3,7)]);
  drawText(S,tl,t0+0.7,270,480,"ONE",56,"#E5484D");
}
function doodle_cloudx(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M120,300 C100,220 160,170 220,190 C240,130 330,120 370,180 C430,170 470,230 440,290 C420,330 150,340 120,300","",0,0.6,8)]);
  drawDoodle(S,tl,t0+0.5,[P("M200,200 L360,320 M360,200 L200,320","red",0,0.35,10)]);
}
function doodle_up(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M270,420 L270,120 M190,200 L270,118 L350,200","",0,0.6,10)]);
  drawDoodle(S,tl,t0+0.5,[P("M150,420 L390,420","",0,0.25,7)]);
}
function doodle_bookmark(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M190,60 L350,60 L350,420 L270,340 L190,420 Z","",0,0.6,9)]);
  drawDoodle(S,tl,t0+0.5,[P("M230,150 L310,150 M230,200 L310,200","",0,0.3,6)]);
}
function doodle_comment(S,tl,t0){
  drawDoodle(S,tl,t0,[P("M100,80 L460,80 L460,300 L240,300 L180,380 L200,300 L100,300 Z","",0,0.6,8)]);
  drawText(S,tl,t0+0.5,280,210,"unstuck",64,"#E5484D");
}
function doodle_boxes(S,tl,t0){
  drawRect(S,tl,t0,60,150,140,140,"",7,0.35,12);
  drawRect(S,tl,t0+0.2,230,150,140,140,"",7,0.35,12);
  drawRect(S,tl,t0+0.4,400,150,140,140,"",7,0.35,12);
  drawDoodle(S,tl,t0+0.6,[P("M200,220 L230,220 M370,220 L400,220","",0,0.25,6)]);
}
function doodle_envelope(S,tl,t0){
  drawRect(S,tl,t0,90,150,360,240,"",9,0.5,14);
  drawDoodle(S,tl,t0+0.4,[P("M90,160 L270,300 L450,160","",0,0.4,7)]);
}
function doodle_burst(S,tl,t0){
  for(var i=0;i<12;i++){var a=i/12*Math.PI*2;
    drawDoodle(S,tl,t0,[P("M270,220 L"+(270+Math.cos(a)*150)+","+(220+Math.sin(a)*150),"",0,0.3,8)]);}
  drawCircle(S,tl,t0+0.2,270,220,60,"red",9,0.35);
}
function scribbleOut(D,tl,t0,x,y,sw){
  var s=mkSvg("900","220",D,"left:"+x+"px;top:"+y+"px;filter:url(#roughen);");
  var z=svgEl("path",{d:"M40,110 L160,40 L280,170 L400,50 L520,160 L640,45 L760,165 L860,60",pathLength:100,"class":"draw red","stroke-width":sw||14},s);
  drawOn(z,t0,0.45);
}
function roughCircle(D,tl,t0,x,y,w,h,color,sw,dur){
  var s=mkSvg(w,h,D,"left:"+x+"px;top:"+y+"px;filter:url(#roughen);");
  var c=svgEl("path",{d:"M"+(w*0.13)+","+(h*0.5)+" C"+(w*0.13)+","+(h*0.24)+" "+(w*0.31)+","+(h*0.12)+" "+(w*0.5)+","+(h*0.13)+" C"+(w*0.69)+","+(h*0.14)+" "+(w*0.87)+","+(h*0.24)+" "+(w*0.87)+","+(h*0.5)+" C"+(w*0.87)+","+(h*0.76)+" "+(w*0.69)+","+(h*0.87)+" "+(w*0.5)+","+(h*0.86)+" C"+(w*0.31)+","+(h*0.85)+" "+(w*0.13)+","+(h*0.76)+" "+(w*0.13)+","+(h*0.5),pathLength:100,"class":"draw "+(color==="red"?"red":""),"stroke-width":sw||12},s);
  drawOn(c,t0,dur||0.5);
}
var DOODLE_FN={mirror:doodle_mirror,eye:doodle_eye,barchart:doodle_barchart,globe:doodle_globe,calendar:doodle_calendar,star:doodle_star,phone:doodle_phone,crowd:doodle_crowd,race:doodle_race,checklist:doodle_checklist,bolt:doodle_bolt,speech:doodle_speech,flatline:doodle_flatline,car:doodle_car,stopsign:doodle_stopsign,battery:doodle_battery,fade:doodle_fade,trophy:doodle_trophy,gears:doodle_gears,moods:doodle_moods,rocket:doodle_rocket,target:doodle_target,wrenchx:doodle_wrenchx,fork:doodle_fork,cloudx:doodle_cloudx,up:doodle_up,bookmark:doodle_bookmark,comment:doodle_comment,boxes:doodle_boxes,envelope:doodle_envelope,burst:doodle_burst};
"""
