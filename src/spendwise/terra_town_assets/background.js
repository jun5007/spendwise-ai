// Original 480 × 160 environment layer. All artwork uses integer pixel primitives.
function drawNeighborhood(ctx, scene = {}) {
  const place = scene.place || "market";
  const light = scene.light || "day";
  const rain = scene.weather === "rain";
  const variant = Math.abs(Math.trunc(Number(scene.variant) || 0)) % 65521;
  const indoors = ["home", "cafe", "diner", "workshop"].includes(place);
  const ink = "#364a4b", deep = "#475353", teal = "#50766f", mint = "#97b7a2";
  const paper = "#f2e4ba", flour = "#ffefc6", sand = "#d6c398", brass = "#daab68";
  const oak = "#a77750", wood = "#795e4c", bark = "#68574b";
  const rust = "#af6654", rose = "#d88d70", tile = "#71958b", fern = "#62856a";
  const leaf = "#88a576", lime = "#b5bf83", shadow = "#56685e";
  const tints = Object.create(null);
  const mix = (a, b, f) => Math.round(a * (1 - f) + b * f);
  function toned(c, glow) {
    if (light === "day" && (!rain || indoors)) return c;
    const key = c + (glow ? "*" : "");
    if (tints[key]) return tints[key];
    const n = parseInt(c.slice(1), 16);
    let red = n >> 16, green = (n >> 8) & 255, blue = n & 255;
    if (light === "night") {
      if (glow) {
        red = mix(red, 250, 0.23); green = mix(green, 189, 0.16); blue = mix(blue, 111, 0.18);
      } else if (indoors) {
        red = mix(red, 91, .22); green = mix(green, 67, .29); blue = mix(blue, 81, .24);
      } else {
        red = mix(red, 34, .71); green = mix(green, 49, .67); blue = mix(blue, 75, .58);
      }
    } else if (light === "dusk") {
      red = mix(red, 227, .17); green = mix(green, 152, .14); blue = mix(blue, 138, .19);
    }
    if (rain && !indoors && !glow) {
      red = mix(red, 116, .18); green = mix(green, 141, .17); blue = mix(blue, 153, .24);
    }
    tints[key] = "rgb(" + red + "," + green + "," + blue + ")";
    return tints[key];
  }
  let lastColor = "";
  function r(x,y,w,h,c,glow=false) {
    if (w <= 0 || h <= 0) return;
    const fill = toned(c,glow);
    if (fill !== lastColor) { ctx.fillStyle=fill; lastColor=fill; }
    ctx.fillRect(Math.floor(x), Math.floor(y), Math.ceil(w), Math.ceil(h));
  }
  function line(x,y,endX,endY,c,thick=1,glow=false) {
    x=Math.round(x); y=Math.round(y); endX=Math.round(endX); endY=Math.round(endY);
    const dx=Math.abs(endX-x), dy=-Math.abs(endY-y);
    const sx=x<endX?1:-1, sy=y<endY?1:-1;
    let e=dx+dy;
    for (;;) {
      r(x,y,thick,thick,c,glow);
      if (x===endX && y===endY) return;
      const e2=2*e;
      if(e2>=dy){e+=dy;x+=sx;}
      if(e2<=dx){e+=dx;y+=sy;}
    }
  }
  function poly(points,c,glow=false) {
    const ys = points.map(p => p[1]);
    for (let y=Math.floor(Math.min(...ys)); y<Math.max(...ys); y++) {
      const cuts=[];
      for(let i=0,j=points.length-1;i<points.length;j=i++) {
        const a=points[j], b=points[i];
        if ((a[1]>y+.5)!==(b[1]>y+.5)) cuts.push(a[0]+(y+.5-a[1])*(b[0]-a[0])/(b[1]-a[1]));
      }
      cuts.sort((a,b)=>a-b);
      for(let i=0;i+1<cuts.length;i+=2) {
        const x=Math.ceil(cuts[i]-.5), right=Math.ceil(cuts[i+1]-.5);
        r(x,y,right-x,1,c,glow);
      }
    }
  }
  function oval(x,y,w,h,c,glow=false) {
    const rx=w/2, ry=h/2;
    for(let row=0;row<h;row++) {
      const edge=Math.sqrt(Math.max(0,1-((row+.5-ry)/ry)**2))*rx;
      const left=Math.round(rx-edge);
      r(x+left,y+row,Math.max(1,w-left*2),1,c,glow);
    }
  }
  function n(x,y,k=0) {
    let m=(Math.imul(x|0,73856093) ^ Math.imul(y|0,19349663) ^ Math.imul(k+variant,83492791))>>>0;
    m=Math.imul(m ^ (m>>>16),0x45d9f3b)>>>0;
    return (m^(m>>>16))>>>0;
  }
  const letters={
    A:"252755",B:"656656",C:"344443",D:"655556",E:"744647",F:"744644",G:"344553",H:"555755",I:"722227",J:"111153",K:"556655",L:"444447",M:"577555",N:"577755",O:"255552",P:"655644",Q:"255573",R:"655655",S:"344216",T:"722222",U:"555557",V:"555522",W:"555775",X:"552255",Y:"555222",Z:"711247",
    "0":"255552","1":"262227","2":"651247","3":"611216","4":"555711","5":"744616","6":"344652","7":"711222","8":"252552","9":"255311","-":"000700",".":"000002","/":"011244"
  };
  function label(x,y,str,c,scale=1,glow=false) {
    for(const ch of str) {
      const rows=letters[ch];
      if(rows) for(let j=0;j<rows.length;j++) for(let i=0;i<3;i++) {
        if(Number(rows[j]) & (4>>i)) r(x+i*scale,y+j*scale,scale,scale,c,glow);
      }
      x+=4*scale;
    }
  }
  function sign(x,y,w,h,word,base,writing,scale=1) {
    r(x+2,y+2,w,h,deep); r(x,y,w,h,base);
    r(x+1,y+1,w-2,1,brass); r(x+1,y+h-2,w-2,1,brass);
    r(x+1,y+2,1,h-4,brass); r(x+w-2,y+2,1,h-4,brass);
    label(x+Math.floor((w-(4*word.length-1)*scale)/2), y+Math.floor((h-6*scale)/2),word,writing,scale,light==="night");
  }
  function cloud(x,y,s=1) {
    r(x,y+4*s,34*s,3*s,"#e7ede0"); r(x+3*s,y+2*s,22*s,3*s,"#f8f0da");
    r(x+9*s,y,10*s,4*s,"#f8f0da"); r(x+21*s,y+3*s,10*s,2*s,"#f8f0da");
  }
  function trunkTree(x,foot,size=1,autumn=false) {
    const b=autumn?"#9b785b":"#5e8069", m=autumn?"#c19364":"#83a27a", h=autumn?"#d9ad72":"#aebc84";
    const u=(v)=>Math.round(v*size);
    const rect=(a,d,w,h,c)=>r(x+u(a),foot+u(d),u(w),u(h),c);
    const blob=(a,d,w,h,c)=>oval(x+u(a),foot+u(d),u(w),u(h),c);
    rect(-2,-29,5,29,bark); rect(0,-18,2,17,oak);
    line(x,foot-u(12),x-u(9),foot-u(23),bark,Math.max(1,u(2)));
    line(x+u(1),foot-u(17),x+u(10),foot-u(28),bark,Math.max(1,u(2)));
    blob(-20,-40,29,24,b); blob(-9,-47,26,29,b); blob(3,-35,22,18,b);
    blob(-19,-40,25,20,m); blob(-9,-47,26,23,m); blob(5,-35,18,13,m);
    blob(-14,-41,15,7,h); blob(-5,-47,14,7,h); blob(10,-34,10,5,h);
    for(const [a,d,f] of [[-15,-32,0],[-9,-28,0],[1,-33,1],[8,-41,0],[13,-30,1],[0,-23,0],[-4,-40,1]]) {
      rect(a,d,4,1,f?h:b); rect(a+2,d-1,3,1,f?h:b);
    }
    rect(-5,-1,11,1,bark);
  }
  function pot(x,y,s=1,flower=false) {
    const rect=(a,b,w,h,c)=>r(x+a*s,y+b*s,w*s,h*s,c);
    rect(-4,-7,8,7,rust); rect(-5,-8,10,2,brass); rect(-3,-5,2,4,rose); rect(1,-5,2,5,oak);
    rect(-1,-18,1,10,fern); rect(1,-14,1,6,fern);
    for(const [a,b,d] of [[-5,-16,0],[0,-20,0],[1,-15,1],[-4,-12,1],[1,-19,1]]) {
      rect(a,b,4,2,d?fern:leaf); rect(a+1,b-1,3,1,d?leaf:lime);
    }
    if(flower){rect(-5,-17,3,2,rose);rect(0,-21,3,3,brass);rect(4,-17,3,2,rose);}
  }
  function crate(x,y,w,h) {
    r(x,y,w,h,bark); r(x+1,y+1,w-2,h-2,oak);
    for(let k=2;k<h-1;k+=4) {
      r(x+1,y+k,w-2,1,"#ca9b69"); r(x+2,y+k+2,w-4,1,wood);
    }
    r(x+1,y,2,h,brass);r(x+w-3,y,2,h,oak);
    r(x+2,y+1,1,1,bark);r(x+w-2,y+h-2,1,1,bark);
  }
  function books(x,base,w,k=0) {
    const cs=[tile,rose,oak,lime,sand,rust,mint];
    for(let i=0;i<w-3;) {
      const id=n(i,base,k), bw=2+(id%4), bh=5+((id>>>5)%7);
      if(i+bw>w) break;
      r(x+i,base-bh,bw,bh,cs[(id>>>8)%cs.length]);
      r(x+i,base-bh+2,bw,1,brass); r(x+i,base-2,bw,1,deep);
      i+=bw+1;
    }
  }
  function cup(x,y,c=flour) {
    r(x,y,5,5,c);r(x+1,y+5,3,1,c);r(x+5,y+1,2,3,c);r(x+5,y+2,1,1,wood);
    r(x+1,y,3,1,bark);r(x+1,y+4,2,1,sand);
  }
  function bottle(x,y,c=tile) {
    r(x+1,y-9,2,3,deep);r(x,y-6,5,6,c);r(x+1,y-4,3,2,paper);r(x,y-1,5,1,deep);
  }
  function tiles(x,y,w,h,bg,grout,tw=11,th=7) {
    r(x,y,w,h,bg);
    for(let i=0;i<h;i+=th) {
      r(x,y+i,w,1,grout);
      for(let j=(i/th%2)?tw>>1:0;j<w;j+=tw) r(x+j,y+i,1,Math.min(th,h-i),grout);
    }
  }
  function glass(x,y,w,h,frame=oak,outdoor=true) {
    r(x,y,w,h,deep); r(x+1,y+1,w-2,h-2,frame);
    const gx=x+3,gy=y+3,gw=w-6,gh=h-6;
    const gcol = outdoor ? (light==="night"?"#e4b67e":"#82a7a3") : (light==="night"?"#69798b":"#aac7ba");
    r(gx,gy,gw,gh,gcol,outdoor && light==="night");
    const refl= outdoor && light==="night"?"#efd19a":light==="night"?"#8693a0":"#c6dbca";
    r(gx+1,gy+1,gw-2,1,refl,outdoor && light==="night");
    for (let row=2;row<gh-2;row++) {
      const xx=Math.min(gw-2,Math.floor((gh-row)*.7));
      if(xx>=1&&xx<gw-2) r(gx+xx,gy+row,2,1,refl,outdoor && light==="night");
      if(xx+6<gw-1) r(gx+xx+5,gy+row,1,1,refl,outdoor && light==="night");
    }
    if(w>=27) {r(x+(w>>1)-1,y+2,2,h-4,frame); r(x+(w>>1),y+2,1,h-4,deep);}
    if(h>=24) r(x+2,y+Math.round(h*.42),w-4,2,frame);
    r(x-1,y+h-1,w+2,2,deep);r(x-2,y+h,w+4,1,sand);
  }
  function nightSky() {
    // Sky silhouettes retain their own values when seen from within a room.
    const sky = light==="night"?["#28384e","#354a61","#526675"]:light==="dusk"?["#e5aa8d","#efd1a3","#eadbb5"]:rain?["#a3b6b3","#b4c5bc","#c9d2c0"]:["#a7c9c5","#bcd6c9","#d8e3ca"];
    r(0,0,480,160,sky[0]);r(0,26,480,36,sky[1]);r(0,62,480,42,sky[2]);
    if(light==="night") {
      for(let i=0;i<38;i++) {let x=n(i,2)%480,y=n(i,7)%60; r(x,y,1,1,flour,true);}
      oval(361,8,14,14,"#f4db9f",true);oval(358,6,13,13,sky[0]);
    } else if(!rain) {
      oval(382,8,17,17,"#f4d597",true);r(385,10,6,1,"#ffe8ad",true);
      for(const [x,y,s] of [[-8,20,1],[65,9,1],[130,35,1],[276,14,1],[418,29,1]]) cloud(x+(variant%7),y,s);
    } else {
      for (const [x,y,w] of [[0,9,56],[57,21,39],[117,4,67],[279,16,59],[392,6,63]]) {
        r(x,y+4,w,2,"#c4cfc3");r(x+8,y+2,w-21,4,"#cbd4c7");r(x+19,y,w-34,4,"#cbd4c7");
      }
    }
  }
  function skyline() {
    nightSky();
    for(let layer=0;layer<2;layer++) {
      const col=layer?"#9db5aa":"#b3c9b8", rim=layer?"#a9c1b0":"#c1d2bd";
      let x=-11;
      for(let i=0;x<480;i++) {
        const t=n(i,3,layer), w=19+(t%24), h=13+((t>>>5)%23), y=(layer?92:76)-h;
        r(x,y,w,h,col); r(x+1,y-1,w-2,2,rim);
        if(t%3===0){r(x+5,y-4,8,4,col); r(x+8,y-6,1,3,rim);}
        for(let j=5;j<w-3;j+=7) for(let v=5;v<h-3;v+=8) if(n(j,v,i)%4) r(x+j,y+v,3,4,rim);
        x+=w+2;
      }
    }
    r(0,91,480,19,"#9db79c");r(0,99,480,10,leaf);
    for(let x=-3;x<480;x+=12) {r(x,99-n(x,1)%3,8,3,leaf);r(x+7,101,4,1,lime);}
  }
  function road() {
    r(0,113,480,5,"#9f9b80");r(0,118,480,32,"#d4c5a0");r(0,118,480,2,"#e6d7af");
    r(0,124,480,1,"#c7b894");r(0,137,480,1,"#c4b393");
    for(let row=0;row<3;row++) {
      const y=[120,125,138][row], h=[4,12,11][row];
      for(let x=(row%2?8:-21);x<480;x+=49) {
        line(x,y,x-3,y+h-1,"#c5b594");r(x+1,y,8,1,"#e4d3aa");
      }
    }
    r(0,150,480,8,"#b8ad91");r(0,150,480,2,"#ebd9ab");
    for(let x=7;x<480;x+=32) {r(x,151,1,5,"#9b967e");r(x+1,152,1,3,"#deccaa");}
    r(0,157,480,3,"#838d85");
    for(let i=0;i<37;i++) { const x=n(i,12)%478, y=121+n(i,14)%28; r(x,y,2,1,"#c9b995"); }
    if(rain) for(const [x,y,w] of [[13,129,31],[85,144,43],[178,130,17],[333,141,35],[420,133,28]]) {
      r(x,y,w,2,"#abb7ac");r(x+5,y-1,w-13,1,"#bdc9bc");r(x+3,y,w>>1,1,"#d4d9c8");
    }
    r(434,151,19,4,deep);
    for(let x=436;x<453;x+=3) r(x,152,1,2,"#b2aa8c");
  }
  function fence(x,y,w) {
    r(x,y+5,w,2,"#a89977");r(x,y+11,w,2,"#ae9d79");
    for(let i=x+2;i<x+w-1;i+=7) {r(i,y+2,3,14,"#c5b48c");r(i+1,y+1,1,2,paper);}
  }
  function bench(x,y,w=35) {
    r(x+3,y-9,2,10,deep); r(x+w-6,y-9,2,10,deep);
    r(x,y-12,w,3,oak);r(x+1,y-12,w-2,1,brass);
    r(x,y-8,w,2,oak);r(x-1,y-4,w+2,3,wood);r(x,y-4,w,1,brass);
    r(x+3,y-1,3,5,deep);r(x+w-6,y-1,3,5,deep);
  }
  function lamp(x,y) {
    r(x-2,y-38,3,38,deep);r(x-4,y-2,7,2,deep); r(x-1,y-35,1,31,tile);
    r(x-5,y-46,9,2,deep);r(x-4,y-44,7,7,bark);
    r(x-3,y-44,5,6,"#f5d693",true);r(x-1,y-44,1,6,brass);
    r(x-4,y-38,7,2,deep);r(x-3,y-48,5,2,deep);r(x-1,y-49,1,2,deep);
  }
  function bicycle(x,y) {
    for(const dx of [0,15]) {
      oval(x+dx,y-7,10,10,deep);oval(x+dx+1,y-6,8,8,"#c3be9e");
      r(x+dx+4,y-3,2,2,wood);
    }
    line(x+5,y-2,x+9,y-9,rust);line(x+5,y-2,x+13,y-2,rust);
    line(x+9,y-9,x+13,y-2,rust);line(x+13,y-2,x+18,y-10,rust);
    line(x+9,y-9,x+18,y-10,rust);line(x+20,y-2,x+17,y-13,deep);
    r(x+15,y-14,5,2,deep);r(x+6,y-11,6,2,bark);
  }
  function shrub(x,y,w) {
    oval(x,y-5,w,7,fern);
    for(let i=1;i<w-3;i+=7) {
      const t=n(i,x); oval(x+i,y-8-(t%3),8,7,leaf);r(x+i+1,y-7-(t%3),3,1,lime);
    }
  }
  function sidewalkBoard(x,base,word) {
    r(x+3,base-19,14,16,wood);r(x+4,base-18,11,14,teal);
    r(x+2,base-2,2,3,bark);r(x+14,base-16,2,18,bark);
    r(x+3,base-20,14,2,brass);r(x+3,base-5,11,1,brass);
    if(word) label(x+5,base-16,word,paper);
    r(x+6,base-8,6,1,mint);r(x+7,base-7,3,1,mint);
  }
  function awning(x,y,w,drop,base,stripe) {
    r(x,y+1,w,drop+3,deep);
    for(let i=0;i<w;i+=8) {
      const c=(i/8)%2?stripe:base, seg=Math.min(8,w-i);
      r(x+i,y,seg,drop,c);r(x+i+1,y+drop,Math.max(1,seg-2),2,c);
      r(x+i+1,y+2,1,Math.max(1,drop-4),(i/8)%2?sand:mint);
    }
    r(x-1,y-1,w+2,2,bark);r(x+1,y,w-2,1,paper);
  }
  function smallHouse(x,y,w,h,c,roof) {
    r(x,y,w,h,c);r(x+w-6,y,6,h,"#b8ac91");r(x-2,y-4,w+4,5,roof);r(x-1,y-4,w+2,1,sand);
    r(x+6,y-10,7,7,roof);r(x+5,y-10,9,2,wood);
    for(let q=6;q<w-9;q+=18) {
      r(x+q,y+8,10,13,"#829d92");r(x+q,y+8,10,2,paper);
      r(x+q+4,y+10,1,11,sand);r(x+q,y+15,10,1,sand);
      r(x+q-1,y+21,12,2,sand);
    }
  }
  function streetSide() {
    smallHouse(-13,70,53,45,"#cfbea0","#a28b77");
    smallHouse(49,78,52,38,"#d7c5a5","#96a69a");
    smallHouse(388,66,48,49,"#cbb79b","#9b8276");
    smallHouse(444,74,44,41,"#c0c0a1","#8b9d91");
    fence(41,99,61); fence(379,99,63);
    trunkTree(24,116,.95); trunkTree(452,115,1.08);
    shrub(48,114,38); shrub(385,115,27);
  }
  function canopyRoof(x,y,w,c,shade) {
    poly([[x,y+10],[x+8,y],[x+w-8,y],[x+w,y+10],[x+w,y+14],[x,y+14]],shade);
    poly([[x+1,y+9],[x+9,y+1],[x+w-9,y+1],[x+w-1,y+9]],c);
    for(let i=11;i<w-6;i+=7) {line(x+i,y+2,x+i-3,y+9,shade);r(x+i-1,y+3,3,1,brass);}
    r(x-2,y+10,w+4,3,shade);r(x-2,y+10,w+4,1,c);r(x,y+13,w,2,deep);
  }
  function produce(x,y,w,kind) {
    const colors=[[rust,"#e89a75"],[fern,lime],["#c99653","#ead28a"],["#8b7780","#b49597"]];
    const [dark,hi]=colors[kind%colors.length];
    crate(x,y,w,9);
    for(let i=2;i<w-3;i+=5) {
      const top=y-2-(n(x+i,y)%3);
      r(x+i,top,4,4,dark);r(x+i+1,top-1,2,2,hi);r(x+i+2,top-2,1,1,fern);
    }
    r(x+2,y+3,w-4,1,brass);
  }
  function market() {
    streetSide();
    r(122,40,232,77,"#cebf98");r(128,61,220,53,"#80927d");
    canopyRoof(118,28,240,"#91a581",teal);
    for(let j=0;j<3;j++) {
      const x=128+j*70;
      r(x,70,67,40,bark);r(x+2,72,63,36,deep);
      for(let k=0;k<3;k++) {
        const sx=x+6+k*18;
        for(let v=0;v<3;v++) bottle(sx+v*4,85, [fern,oak,mint][(k+v)%3]);
        r(sx-2,85,18,2,oak);r(sx-2,87,18,1,bark);
      }
    }
    r(122,48,232,14,"#ded4ad");
    sign(182,41,111,19,"MARKET",teal,flour,2);
    for(const sx of [142,322]) {
      r(sx-2,50,10,2,fern);r(sx+1,45,2,10,fern);
      poly([[sx-5,45],[sx,46],[sx+2,50],[sx-2,49]],leaf);
      poly([[sx+2,48],[sx+5,44],[sx+9,44],[sx+6,48]],leaf);
    }
    awning(115,62,246,10,fern,paper);
    for(const x of [122,196,274,350]) {r(x,74,3,40,wood);r(x,74,1,38,brass);}
    r(122,110,232,7,wood);r(119,115,238,2,sand);
    for(const [x,kind] of [[131,1],[151,0],[171,2],[200,2],[220,3],[244,1],[266,0],[286,2]]) produce(x,100,19,kind);
    for(const x of [132,153,176,201,223,246,269,292]) crate(x,108,20,6);
    r(243,95,56,3,paper);r(245,101,53,2,wood);
    r(306,96,29,15,oak);r(304,94,34,3,paper);
    r(311,89,16,5,deep);r(313,82,10,8,tile);r(315,83,6,4,"#c7d6b0");
    r(307,99,3,11,brass);r(329,99,2,11,bark);
    for(const x of [155,208,283]) {r(x,92,1,6,wood);r(x-3,90,7,4,flour);r(x-1,91,3,1,rust);}
    pot(112,117,1,true);sidewalkBoard(358,117,"M");crate(72,108,17,10);
    produce(73,105,15,1);bench(41,111,24);bicycle(402,113);
    for(const [x,y,c] of [[106,70,rust],[367,66,brass]]) {
      r(x,y,2,43,wood);r(x+1,y,12,2,bark);poly([[x+2,y+2],[x+13,y+2],[x+13,y+12],[x+9,y+10],[x+2,y+13]],c);
    }
  }
  function shop() {
    streetSide();
    // A stationery cooperative with a recessed central door and two display bays.
    r(113,32,249,85,"#e5c9a0");tiles(114,33,247,26,"#d6a080","#cc947a",14,6);
    r(108,28,259,5,deep);r(110,24,255,5,teal);r(108,23,259,2,mint);
    for(let i=118;i<357;i+=11){r(i,29,4,3,sand);}
    r(106,53,263,6,teal);r(106,53,263,2,mint);
    r(116,59,242,54,"#d5bd92");
    for(const [x,w] of [[122,69],[195,38],[277,75]]) {
      glass(x,65,w,33,teal);
      r(x,92,w,7,wood);r(x+2,92,w-4,1,paper);
      books(x+3,92,w-8,x);
      r(x+1,98,w-2,14,teal);r(x+4,101,w-8,9,"#709287");r(x+5,102,w-10,1,mint);
      r(x+5,109,w-10,1,deep);
    }
    r(238,61,34,53,deep);r(241,64,28,49,oak);glass(243,65,24,31,teal);
    r(244,99,22,10,brass);r(247,101,16,6,oak);r(264,94,2,4,paper);
    r(236,113,38,3,bark);r(233,116,44,2,sand);
    sign(175,33,120,19,"PAPER SHOP",teal,flour,2);
    awning(119,59,73,6,rose,paper);awning(275,59,79,6,rose,paper);
    // Outdoor display cart and wrapping counter at the entrance.
    r(275,101,25,12,oak);r(273,99,29,3,wood);r(276,100,23,1,sand);
    r(277,106,21,1,brass);books(277,99,22,5);r(277,113,2,3,deep);r(296,113,2,3,deep);
    sidewalkBoard(95,117,"P");pot(369,117,1,true);
    bicycle(58,114);lamp(399,116);bench(410,112,20);
    r(357,39,18,3,bark);r(371,41,2,9,wood);r(364,48,15,17,teal);
    r(366,50,11,13,paper);r(370,52,4,9,teal);r(369,60,5,1,rust);
  }
  function campus() {
    // Brick reading room with a shallow classical pediment and a glass notice booth.
    fence(0,100,480);trunkTree(16,113,1.30);trunkTree(462,116,1.22,true);
    shrub(38,113,40);shrub(404,113,44);
    r(89,47,303,68,"#b98c75");tiles(90,48,300,62,"#c7977d","#ba8d77",12,6);
    r(84,43,311,5,wood);r(84,42,311,2,sand);r(92,39,297,3,deep);
    for(const x of [102,127,152,293,318,343,368]) {glass(x,58,17,23,oak);r(x,86,16,1,brass);glass(x,90,17,17,oak);}
    r(91,110,298,5,"#9a8c77");r(90,110,300,1,paper);
    r(185,51,104,64,paper);r(192,65,90,49,"#bdab88");
    r(207,76,59,39,deep);glass(210,78,24,34,teal);glass(239,78,24,34,teal);
    r(233,99,2,6,brass);r(239,99,2,6,brass);
    for(const x of [187,200,269,282]) {
      r(x,64,5,48,sand);r(x,64,2,48,paper);r(x-1,64,7,3,brass);
      r(x-2,110,9,3,paper);r(x,113,6,1,wood);
    }
    poly([[177,53],[236,24],[295,53],[295,58],[177,58]],deep);
    poly([[180,52],[236,27],[292,52]],sand);
    poly([[190,50],[236,31],[282,50]],"#dba987");
    r(178,53,116,5,paper);r(181,57,111,3,oak);
    oval(224,32,24,18,paper);oval(226,33,20,16,teal);oval(228,34,16,14,flour);
    r(235,35,1,2,wood);r(236,40,5,1,deep);r(235,36,1,6,deep);r(228,40,2,1,wood);r(242,40,2,1,wood);
    sign(209,59,56,13,"READING RM",teal,paper);
    r(182,113,110,2,bark);r(178,115,118,2,sand);r(175,117,124,1,bark);
    // A staffed-looking lending hatch is left clear for the separate actor.
    r(279,83,24,21,wood);r(281,85,20,17,paper);r(284,88,6,10,mint);r(292,87,6,6,rose);
    r(283,105,19,8,oak);r(279,103,25,3,brass);r(283,111,2,4,wood);r(298,111,2,4,wood);
    bench(47,112);bicycle(326,112);bicycle(349,113);lamp(72,112);
    r(398,48,2,64,deep);r(399,49,19,2,wood);
    poly([[400,51],[417,51],[417,70],[409,66],[400,69]],teal);label(403,54,"R",paper,2);
  }
  function transit() {
    smallHouse(10,64,54,43,"#c7b898","#9d8a78");smallHouse(421,73,59,37,"#c2b699","#a39179");
    r(0,89,480,26,"#889e94");r(0,92,480,2,"#a7b9a7");r(0,103,480,2,"#c7c6a6");
    for(let x=6;x<480;x+=38)r(x,107,20,2,sand);
    // A two-tone neighborhood shuttle stopped behind the near-side shelter.
    const bx=43;
    r(bx+2,77,82,28,deep);r(bx,80,87,22,teal);r(bx+3,76,76,5,paper);
    r(bx+4,79,75,16,"#74968f");r(bx+3,95,81,6,"#ddb783");r(bx+4,96,78,1,paper);
    for(let i=5;i<74;i+=12) {r(bx+i,81,10,10,"#b4c8b6");r(bx+i+1,82,7,1,"#d8dfc5");r(bx+i+8,81,2,10,"#9cb5a7");}
    for(const x of [bx+11,bx+65]){oval(x,99,12,10,deep);oval(x+3,101,6,6,"#aeb4a2");}
    r(bx+79,84,4,10,"#92b4a7");r(bx+82,96,4,2,flour,true);
    r(121,108,261,6,"#a59d82");r(129,67,230,40,"#a9c1b4");
    for(const [x,w] of [[133,43],[180,55],[239,59],[302,53]]) {
      r(x,68,w,38,"#b2c7b7");r(x+2,71,w-4,1,paper);r(x+w-2,68,2,37,teal);
      for (let t=0;t<18;t++) {r(x+14+t,73+t,2,1,"#cbd9c2"); if(t<12)r(x+18+t,73+t,1,1,"#cbd9c2");}
    }
    r(116,57,258,5,deep);poly([[117,56],[123,49],[359,49],[376,56]],teal);
    r(123,49,236,2,mint);r(114,56,264,3,"#60857d");
    r(127,62,233,4,sand);
    for(const x of [128,233,355]) {r(x,62,4,51,deep);r(x,65,1,47,tile);r(x-1,111,6,3,wood);}
    sign(163,44,130,17,"TOWN LINE",teal,flour,2);
    // Route diagram and ticket machine form the interactive stop.
    r(248,71,34,24,wood);r(250,73,30,20,paper);
    line(253,86,260,80,teal,2);line(259,81,269,81,teal,2);line(270,81,276,77,rust,2);
    for(const x of [255,262,270]) {r(x, x===255?84:80,2,2,flour);}
    r(252,90,13,1,brass);r(267,90,6,1,mint);
    r(286,87,18,26,deep);r(287,88,16,24,tile);r(289,89,12,9,ink);
    r(290,90,10,4,"#b3d4b4",true);r(291,100,6,2,paper);r(299,100,2,2,brass);
    r(290,105,11,2,deep);r(291,109,9,1,mint);
    bench(147,106,34);bench(185,106,36);r(126,114,236,2,paper);
    r(379,59,3,56,deep);r(378,114,6,2,wood);oval(368,44,24,20,teal);oval(370,45,20,17,paper);
    r(375,49,11,8,teal);r(376,50,9,3,mint);r(376,56,2,2,deep);r(383,56,2,2,deep);
    r(373,69,16,16,teal);label(375,72,"07",paper);r(376,81,10,1,mint);
    trunkTree(18,115,.88);shrub(410,115,41);bicycle(438,112);
  }
  function park() {
    // Terraced pond at left, a seed-exchange pavilion and a line of plane trees.
    r(0,92,480,24,"#9cb68b");r(0,99,480,10,"#abc091");
    for(const [x,f,s,a] of [[8,104,1.15,false],[43,102,.82,false],[119,103,.74,true],[332,101,.8,false],[392,104,1.23,false],[452,110,1.4,true]]) trunkTree(x,f,s,a);
    fence(34,95,120);fence(311,96,105);
    poly([[18,105],[39,99],[109,99],[142,103],[158,107],[144,111],[25,111]],"#779d8c");
    poly([[22,105],[46,101],[105,101],[141,104],[148,106],[130,109],[30,109]],"#93b7a4");
    for(const x of [36,57,96,116]){r(x,104+(x%3),11,1,"#c1d1ac");r(x+5,106,6,1,"#c1d1ac");}
    for(const x of [20,28,123,137]){line(x,111,x-2,103,fern);r(x-3,101,2,4,oak);}
    shrub(3,116,37);shrub(126,113,39);
    r(175,110,144,5,"#aea485");r(178,113,139,2,sand);
    for(const x of [184,199,292,308]){r(x,65,4,46,wood);r(x,65,1,44,brass);r(x-1,109,6,3,bark);}
    for(let x=190;x<312;x+=9) {r(x,94,2,15,oak);line(x,99,x+8,105,wood);}
    r(183,93,127,3,brass);r(184,107,127,2,wood);
    poly([[164,63],[180,58],[208,48],[246,33],[286,47],[316,58],[331,63],[326,67],[167,67]],deep);
    poly([[168,62],[207,48],[246,35],[285,49],[325,62]],fern);
    for(let i=0;i<16;i++) {
      const x=174+i*10;
      line(245+(x-245)*.36,44,x,62,teal);
    }
    r(166,62,163,2,leaf);r(169,65,157,2,wood);r(177,68,143,3,brass);
    r(243,29,6,6,bark);r(241,33,10,2,brass);
    sign(214,70,64,12,"SEED HOUSE",teal,paper);
    bench(196,101,35);
    // Exchange table with envelopes, little pots and cuttings.
    r(251,98,45,3,oak);r(249,97,49,2,sand);r(253,101,3,10,wood);r(291,101,3,10,wood);r(253,107,40,2,brass);
    pot(281,97,1,true);r(255,92,10,5,paper);line(255,92,260,95,brass);line(260,95,264,92,brass);
    r(267,93,7,4,rust);r(267,92,7,1,paper);r(289,92,5,5,oak);r(291,88,1,4,fern);
    sidewalkBoard(319,116,"S");bench(348,112,35);lamp(365,111);
    for(const x of [34,51,158,333,415,428]) {r(x,111,1,4,fern);r(x-1,109,3,2,rose);r(x+2,111,2,1,leaf);}
  }
  function plankFloor() {
    r(0,112,480,48,"#c2a477");
    for(const [y,h,shift] of [[113,7,30],[121,9,0],[131,12,19],[144,16,-16]]) {
      r(0,y-1,480,1,"#9c805e");r(0,y,480,1,"#d7b98a");
      for(let x=shift-72;x<480;x+=73) {
        line(x,y,x-3,y+h-1,"#a88c66");
        const p=n(x,y);r(x+12,y+3,9+p%11,1,"#c9ac7d");
        r(x+37,y+4,8+p%9,1,"#b99d72");r(x+45,y+5,4,1,"#b99d72");
      }
    }
  }
  function tileFloor() {
    r(0,113,480,47,"#d0c4a4");
    const levels=[113,120,130,143,160];
    for(let row=0;row<4;row++) {
      const near=levels[row+1], far=levels[row],w=25+row*4;
      for(let j=-11;j<12;j++){
        const left=240+j*w, next=left+w;
        const nearLeft=240+j*(w+4),nearRight=nearLeft+w+4;
        poly([[left,far],[next,far],[nearRight,near],[nearLeft,near]],(row+j)%2===0?"#c6b997":"#dcd0b0");
        line(left,far,nearLeft,near-1,"#b9ad91");
      }
      r(0,far,480,1,"#b1a68f");
    }
  }
  function rug(x,y,w,h,c) {
    for(let i=1;i<w-2;i+=4){r(x+i,y-1,2,2,sand);r(x+i,y+h-1,2,2,sand);}
    r(x,y,w,h,wood);r(x+1,y+1,w-2,h-2,c);
    r(x+2,y+2,w-4,1,sand);r(x+2,y+h-3,w-4,1,sand);
    for(let i=5;i<w-9;i+=11) {
      const yy=y+(h>>1);
      r(x+i,yy,2,1,sand);r(x+i+2,yy-1,2,1,sand);r(x+i+4,yy,2,1,sand);r(x+i+2,yy+1,2,1,sand);
    }
  }
  function interiorShell(wall,trim,floor="plank") {
    r(0,0,480,160,wall);r(0,11,480,4,"#c0aa86");r(0,15,480,2,"#d0b995");
    r(0,0,480,9,deep);r(0,2,480,5,trim);r(0,8,480,3,wood);r(0,10,480,1,brass);
    for(const x of [19,156,325,454]) {
      r(x,1,9,11,wood);r(x+1,2,2,8,brass);r(x+8,4,2,9,bark);
    }
    r(0,87,480,25,trim);r(0,86,480,2,wood);r(0,88,480,1,sand);
    for(let x=2;x<479;x+=12) {r(x,90,1,20,wood);r(x+1,90,1,20,"#b39067");}
    r(0,108,480,5,wood);r(0,108,480,1,sand);
    if(floor==="tile")tileFloor();else plankFloor();
  }
  function roomWindow(x,y,w,h,curtains=false) {
    r(x+3,y+4,w,h,"#ad987b");r(x,y,w,h,wood);r(x+1,y+1,w-2,h-2,brass);
    const gx=x+4, gy=y+4, gw=w-8, gh=h-8;
    const sky=light==="night"?"#65788b":light==="dusk"?"#e2bd99":rain?"#aebfb6":"#bcdbcf";
    r(gx,gy,gw,gh,sky);
    r(gx,gy+Math.floor(gh*.53),gw,Math.ceil(gh*.47),light==="night"?"#8a9696":"#c7d4b6");
    if(light==="night") {r(gx+6,gy+3,1,1,flour,true);r(gx+21,gy+5,1,1,flour,true);}
    else if(!rain) {r(gx+7,gy+5,15,2,flour);r(gx+11,gy+3,6,3,flour);}
    for(let i=0;i<gw-3;i+=11) {
      const bh=4+n(i,3)%7, by=gy+gh-bh-5, bw=Math.min(10,gw-i);
      r(gx+i,by,bw,bh,"#91afa2");r(gx+i+2,by+2,2,3,"#becdb2");
    }
    for(let i=0;i<gw;i+=5){const bh=3+n(i,7)%4; r(gx+i,gy+gh-bh,Math.min(5,gw-i),bh,leaf);}
    if(rain) for(let i=4;i<gw-2;i+=12) {const yy=gy+4+n(i,7)%(gh-9); line(gx+i,yy,gx+i-2,yy+4,"#dae1cb");}
    r(x+Math.floor(w*.5),gy,2,gh,wood);r(gx,y+Math.floor(h*.48),gw,2,wood);
    r(x-2,y+h-2,w+4,4,oak);r(x-3,y+h-2,w+6,1,paper);
    if(curtains) {
      r(x-4,y-3,w+8,2,wood);
      for(const side of [0,1]) {
        const sx=side?x+w-11:x-2;
        poly([[sx,y-2],[sx+13,y-2],[sx+12,y+9],[sx+8,y+16],[sx+10,y+h-5],[sx+2,y+h-4],[sx+4,y+16],[sx,y+8]],"#c78568");
        r(sx+3,y,2,13,rose);r(sx+5,y+15,4,2,brass);r(sx+5,y+19,1,h-25,rose);
      }
    }
  }
  function pendant(x,y,d,shade=teal) {
    r(x,y,1,d,deep);r(x-2,y+d,5,4,bark);
    poly([[x-2,y+d+3],[x+3,y+d+3],[x+9,y+d+10],[x-8,y+d+10]],shade);
    r(x-9,y+d+10,19,2,deep);r(x-7,y+d+11,15,1,brass,true);
    r(x-2,y+d+12,5,2,"#ffe6a0",true);
  }
  function clock(x,y) {
    oval(x,y,16,16,wood);oval(x+1,y+1,14,14,brass);oval(x+2,y+2,12,12,paper);
    r(x+7,y+3,1,2,wood);r(x+7,y+5,1,4,deep);r(x+8,y+8,3,1,deep);r(x+3,y+8,1,1,oak);r(x+12,y+8,1,1,oak);
  }
  function picture(x,y,w,h,skyColor=tile) {
    r(x+1,y+2,w,h,"#a99577");r(x,y,w,h,wood);r(x+1,y+1,w-2,h-2,sand);
    r(x+3,y+3,w-6,h-6,skyColor);r(x+w-11,y+5,4,4,paper);
    poly([[x+3,y+h-5],[x+w*.33,y+h*.45],[x+w*.65,y+h-4]],fern);
    poly([[x+w*.36,y+h-3],[x+w*.71,y+h*.5],[x+w-3,y+h-5],[x+w-3,y+h-3]],teal);
  }
  function shelf(x,y,w) {
    r(x+4,y+3,3,4,wood);r(x+w-7,y+3,3,4,wood);
    r(x,y,w,3,wood);r(x,y,w,1,brass);r(x+4,y+6,2,2,bark);r(x+w-6,y+6,2,2,bark);
  }
  function cabinet(x,y,w,h,base=teal,trim=mint) {
    r(x+1,y,w-2,h,wood);r(x+2,y+1,w-4,h-3,base);r(x-1,y-2,w+2,4,wood);r(x-1,y-3,w+2,2,paper);
    const nw=Math.max(1,Math.floor(w/24)), span=(w-4)/nw;
    for(let i=0;i<nw;i++) {
      const dx=x+3+Math.floor(i*span), dw=Math.floor(span)-2;
      r(dx,y+5,dw,1,trim);r(dx,y+5,1,h-10,trim);r(dx,y+h-6,dw,1,deep);r(dx+dw-1,y+7,1,h-12,deep);
      r(dx+dw-5,y+8,2,2,brass);
    }
    r(x+3,y+h-2,w-6,2,bark);
  }
  function sofa(x,y,w,base=tile,trim=mint) {
    r(x+3,y,w-6,4,wood);r(x+2,y+2,w-4,13,base);r(x+4,y+2,w-8,2,trim);
    r(x+3,y+14,w-6,7,teal);r(x+5,y+13,w-10,2,trim);
    r(x+5,y+18,w-10,2,base);
    for(const ox of [0,w-7]) {r(x+ox,y+10,7,11,wood);r(x+ox,y+8,7,5,base);r(x+ox+1,y+8,4,1,trim);}
    r(x+4,y+20,w-8,3,bark);r(x+4,y+22,3,3,wood);r(x+w-7,y+22,3,3,wood);
    r(x+(w>>1),y+3,1,11,teal);
  }
  function cushion(x,y,main,edge) {
    poly([[x+2,y],[x+10,y+1],[x+11,y+9],[x+1,y+10],[x,y+3]],edge);
    poly([[x+3,y+1],[x+9,y+2],[x+10,y+8],[x+2,y+8],[x+1,y+4]],main);
    r(x+4,y+4,2,1,edge);r(x+6,y+5,2,1,edge);
  }
  function home() {
    interiorShell("#e6d6b1","#b89870");
    for(let y=23;y<86;y+=11) for(let x=6+(y%3)*3;x<480;x+=18){r(x,y,2,1,"#dbcca7");r(x+1,y-1,1,1,"#dbcca7");}
    roomWindow(31,28,72,50,true);
    picture(127,34,25,22,"#a5b9a2");picture(157,38,16,19,"#cfac85");
    sofa(48,84,88);cushion(58,84,rose,brass);cushion(109,84,leaf,lime);
    r(150,91,26,3,wood);r(152,90,22,1,paper);r(154,93,2,16,wood);r(171,93,2,16,wood);pot(162,90,1);
    // A simple bright kitchen nook arranged around tomorrow's lunch.
    tiles(200,57,143,29,"#b6c8af","#9cb5a0",12,7);
    shelf(207,49,47);books(211,49,15,7);cup(229,43);bottle(241,49,fern);
    picture(264,30,18,19,rose);pendant(298,8,13);
    cabinet(199,85,144,27,"#89a493","#b9c3a0");
    r(207,80,28,4,deep);r(210,81,21,2,mint);
    r(214,72,2,8,deep);r(214,71,8,2,deep);r(220,73,2,4,tile);bottle(233,81,fern);
    // Island with chopping board, lunch tin and folded towel.
    cabinet(248,97,55,17,"#9b7655","#c69866");
    r(254,91,18,3,oak);r(255,91,15,1,brass);r(259,89,6,2,leaf);
    r(273,88,14,6,teal);r(273,87,14,2,mint);r(277,86,5,1,deep);
    r(291,94,6,8,paper);r(292,97,4,1,rose);r(292,99,4,1,rose);
    r(312,73,18,9,deep);r(313,74,16,7,tile);r(316,76,9,3,paper);r(326,76,2,2,brass);
    r(301,53,39,5,wood);bottle(308,53,teal);bottle(317,53,rust);pot(330,53,1);
    // Tall birch shelving and a little standing lamp.
    r(367,33,52,78,bark);r(370,36,46,72,"#b18d65");
    for(const y of [56,79,105]){shelf(367,y,52);books(372,y,35,y);}
    pot(410,55,1);r(395,96,15,9,paper);r(397,98,11,1,brass);r(400,100,5,2,wood);
    r(441,61,2,47,oak);r(435,107,14,3,bark);
    poly([[437,52],[446,52],[452,66],[431,66]],sand);r(432,65,19,2,paper,true);
    rug(60,122,118,16,"#9e7662");rug(245,117,69,8,fern);
    r(4,89,15,19,oak);r(5,90,13,2,sand);pot(11,90,1,true);clock(345,26);
  }
  function cafe() {
    interiorShell("#dbc7a4","#9a775a");
    // Glazed reading alcove on the left.
    roomWindow(15,28,89,52);r(13,22,93,4,wood);awning(14,25,91,5,fern,paper);
    sofa(23,82,70,"#a08c6d","#cab38a");cushion(30,82,rose,brass);
    r(51,94,32,3,wood);r(50,93,34,2,sand);r(65,97,3,13,bark);r(60,109,13,2,deep);cup(61,87);
    // Illustrated chalkboard and open bean shelves.
    r(116,23,59,51,wood);r(118,25,55,47,"#47675f");r(120,27,51,1,mint);
    label(124,32,"BREW BAR",paper);r(124,42,41,1,mint);
    for(const [j,w] of [[0,16],[1,20],[2,12],[3,17]]) {r(124,47+j*5,w,1,"#bfd0b3");r(159,47+j*5,5,1,brass);}
    shelf(186,48,53);shelf(186,71,53);
    for(const x of [191,201,211]) {cup(x,42);cup(x,65,paper);}
    bottle(225,48,fern);bottle(226,71,rust);
    tiles(244,64,111,20,"#b7c4a9","#9eaf96",10,6);
    sign(248,28,89,19,"COFFEE",teal,flour,2);
    r(353,28,5,81,wood);r(355,29,1,79,sand);
    for(const x of [125,294,397]) pendant(x,9,x===294?5:13,x===397?rust:teal);
    cabinet(184,85,171,28,"#a78159","#c9a373");
    // Espresso machine with cup rails, group heads and steam wand.
    r(246,66,35,17,deep);r(248,65,31,5,tile);r(249,66,28,1,mint);
    r(248,71,31,4,"#9ab2a0");r(250,76,5,7,wood);r(274,75,5,8,wood);
    r(255,75,17,2,deep);r(258,77,3,2,sand);r(268,77,3,2,sand);r(256,81,15,2,mint);
    cup(258,77);r(278,76,4,1,paper);r(281,77,1,4,brass);r(249,63,27,2,paper);
    for(const x of [252,259,266])r(x,61,4,2,paper);
    r(286,71,9,12,deep);r(286,67,9,5,mint);r(288,65,5,3,wood);r(288,76,6,3,brass);
    // Pastry case and payment area at center counter.
    r(211,79,27,13,teal);r(212,78,24,2,mint);r(213,80,22,9,"#b8cbc0");
    for(const x of [215,223,230]) {r(x,85,5,3,brass);r(x+1,84,3,2,paper);}
    r(214,81,7,1,paper);r(213,89,22,1,brass);
    cabinet(212,96,104,18,teal,"#8fae97");cup(284,88);
    r(297,88,10,5,deep);r(298,86,7,5,tile);r(299,87,5,2,mint);
    r(177,72,3,39,wood);r(176,71,5,2,brass);pot(165,111,1,true);
    roomWindow(370,42,65,34);r(374,86,57,4,oak);r(380,90,3,19,wood);r(424,90,3,19,wood);pot(407,86,1);
    for(const x of [373,428]){r(x,98,13,3,teal);r(x+2,101,2,11,wood);r(x+9,101,2,11,wood);}
    pot(457,112,2);rug(228,118,68,9,"#ab7968");
  }
  function diner() {
    interiorShell("#e3cba4","#a77e65","tile");
    tiles(0,43,480,39,"#ddd3af","#c9c3a6",15,8);
    r(0,44,480,3,teal);r(0,80,480,3,rust);
    roomWindow(12,24,62,48);roomWindow(385,23,78,48);
    // Two booths frame the open kitchen.
    for(const x of [14,390]) {
      sofa(x,84,76,"#be8068","#e3a482");
      r(x+11,98,46,3,wood);r(x+9,96,50,3,sand);r(x+31,100,3,11,deep);r(x+26,110,13,2,bark);
      bottle(x+28,96,rust);bottle(x+35,96,brass);
    }
    r(113,43,140,35,bark);r(115,45,136,31,"#81988a");
    tiles(116,46,134,23,"#a6b7a6","#93a99a",11,6);
    poly([[127,45],[189,45],[198,56],[117,56]],"#9caaa0");r(117,55,81,3,deep);r(123,57,69,2,brass);
    r(136,66,44,3,deep);r(139,62,14,5,wood);r(138,61,16,2,sand);r(143,59,5,2,deep);
    r(159,61,13,5,tile);r(158,60,15,2,paper);r(162,59,6,1,deep);
    shelf(202,60,43);for(const x of [206,214,222,230])cup(x,53,paper);
    r(113,77,140,4,wood);r(111,76,144,2,paper);
    // Hand-lettered ribbon and individual kitchen order slips.
    sign(138,20,114,18,"LUNCH ROOM",rust,flour,2);
    r(260,30,73,2,wood);
    for(const [i,h] of [[0,20],[1,16],[2,22],[3,19],[4,16]]) {
      const x=263+i*14;r(x,32,10,h,flour);r(x+1,32,8,2,brass);r(x+4,36,2,3,rust);r(x+3,41,4,1,wood);r(x+3,44,4,1,oak);
    }
    clock(345,25);
    cabinet(116,91,239,23,"#b87862","#db9e7d");
    r(114,86,243,7,wood);r(114,85,244,3,paper);r(117,89,237,1,brass);
    // Condiment trays, steaming bowl, water thermos and payment tray.
    for(const x of [140,210,317]) {r(x,82,16,3,oak);bottle(x+2,82,rust);bottle(x+8,82,brass);}
    for(const x of [262,277]) {oval(x,80,13,5,tile);r(x+1,79,11,2,paper);r(x+3,78,6,2,brass);r(x+5,83,4,2,teal);}
    r(292,71,6,14,teal);r(293,70,4,2,paper);r(297,74,4,7,deep);r(298,75,2,4,sand);
    for(const x of [157,191,329]) {
      oval(x-7,100,14,5,wood);r(x-6,100,12,2,rose);r(x-1,105,3,7,deep);r(x-5,112,10,2,deep);
    }
    for(const x of [95,277,371]) pendant(x,9,x===277?0:12,rust);
    pot(376,113,1);sidewalkBoard(77,113,"L");
    // Small tiled border parallel to the counter.
    for(let x=1;x<480;x+=8)r(x,117,4,1,brass);
  }
  function workshop() {
    interiorShell("#ccbfa0","#80978a");
    tiles(0,15,480,18,"#cabda0","#bdaf96",25,8);
    roomWindow(15,31,76,40);
    r(101,27,40,81,bark);r(104,30,34,75,"#a98c6b");
    for(const y of [48,69,90,105]) {
      shelf(101,y,40);
      if(y<90)for(const x of [106,117,128]) {r(x,y-9,8,9,[teal,rust,brass][Math.floor((x-106)/11)]);r(x,y-9,8,2,paper);r(x+2,y-6,4,2,sand);}
      else {crate(105,y-10,13,10);crate(119,y-8,15,8);}
    }
    sign(159,19,87,16,"MEND STUDIO",teal,paper);
    r(157,39,144,43,wood);r(160,42,138,37,"#b1936f");
    for(let y=44;y<77;y+=5)for(let x=163;x<294;x+=6)r(x,y,1,1,"#8f795c");
    function wrench(x,y) {
      r(x+2,y,2,5,mint);r(x,y,1,3,mint);r(x+4,y,1,3,mint);r(x+1,y+3,3,2,tile);
      line(x+2,y+5,x+5,y+13,deep,2);r(x+4,y+12,3,3,tile);
    }
    wrench(169,46);wrench(179,49);wrench(192,45);
    for(const [x,h] of [[205,12],[212,15],[219,10]]){r(x,47,1,h,deep);r(x-1,47+h,3,5,rose);}
    r(231,50,24,14,brass);r(234,53,16,7,"#b1936f");r(234,51,14,1,paper);
    line(262,47,278,62,deep,2);r(258,45,9,5,tile);r(257,46,4,4,mint);
    r(285,46,2,16,deep);r(281,46,10,4,wood);
    cabinet(150,91,210,23,"#8c9c87","#c1c2a0");r(148,87,214,5,wood);r(148,86,214,2,brass);
    // Sewing machine, coiled thread, cloth, task lamp and red toolbox.
    r(248,81,27,4,deep);r(251,79,4,3,tile);r(267,66,7,15,teal);r(251,66,21,5,teal);
    r(252,66,17,1,mint);r(251,69,4,6,tile);r(253,74,1,6,deep);r(268,64,2,2,wood);
    oval(271,68,7,8,deep);oval(272,69,5,6,tile);r(254,81,9,1,paper);
    for(const [x,c] of [[234,rose],[241,brass],[282,mint]]){r(x,80,5,6,c);r(x-1,79,7,2,wood);r(x-1,85,7,1,bark);}
    r(305,78,20,8,rust);r(304,77,22,3,rose);r(311,74,9,4,wood);r(313,75,5,2,"#b1936f");r(313,81,3,2,brass);
    r(333,85,11,2,deep);line(338,85,345,66,teal,2);line(345,66,334,59,teal,2);
    poly([[332,58],[335,59],[337,67],[326,64]],fern);line(326,64,336,67,brass,1,true);
    r(191,83,26,3,mint);r(193,81,19,2,paper);r(193,83,7,2,leaf);
    // Bicycle repair stand and a stack of wood offcuts at either edge.
    bicycle(27,101);bicycle(50,105);r(58,80,3,23,teal);r(51,103,14,2,deep);r(53,79,11,2,teal);
    r(376,44,60,51,wood);r(378,46,56,47,"#c3b99a");picture(382,52,20,19);
    r(409,53,17,24,paper);r(412,56,10,2,rust);r(412,62,12,1,oak);r(412,65,9,1,oak);r(412,69,11,1,oak);
    crate(381,96,29,17);crate(388,84,18,12);crate(414,101,20,12);
    for(const [x,h,c] of [[445,38,oak],[451,51,brass],[458,33,wood]]){line(x,111,x+7,111-h,c,3);line(x+1,109,x+8,111-h,paper);}
    pendant(209,9,1);pendant(323,9,12);
    rug(215,119,99,10,"#8b9e8b");
  }
  function smallCounterProp() {
    if(!scene.prop) return;
    const p=String(scene.prop).toLowerCase();
    const coords={home:[254,91],cafe:[276,93],diner:[249,85],workshop:[220,86],market:[301,97],shop:[277,99],campus:[281,103],transit:[269,94],park:[267,97]};
    const [x,y]=coords[place]||[301,97];
    if(/book|paper|ticket|receipt|note|책|영수증|승차|메모/.test(p)) {
      r(x,y-4,8,4,paper);r(x+1,y-3,5,1,mint);r(x+1,y-1,3,1,oak);
    } else if(/bag|basket|grocery|cart|봉투|바구니|장바구니/.test(p)) {
      r(x,y-6,8,6,brass);r(x+1,y-8,1,3,wood);r(x+6,y-8,1,3,wood);r(x+2,y-9,4,1,wood);r(x+1,y-2,6,1,oak);
    } else if(/drink|coffee|cup|flask|커피|음료|컵/.test(p)) {
      cup(x,y-6);
    } else if(/tool|repair|공구|수리/.test(p)) {
      r(x,y-2,8,2,teal);r(x+6,y-4,3,4,mint);
    }
  }
  ctx.save();
  try {
    ctx.imageSmoothingEnabled=false;
    if(!indoors) {skyline();road();}
    switch(place) {
      case "home":home();break;
      case "cafe":cafe();break;
      case "diner":diner();break;
      case "workshop":workshop();break;
      case "shop":shop();break;
      case "campus":campus();break;
      case "transit":transit();break;
      case "park":park();break;
      default:market();
    }
    smallCounterProp();
    if(!indoors && rain) {
      // Frozen mid-distance droplets. Animated foreground rain can be layered on top.
      for(let i=0;i<28;i++) {
        const x=n(i,351)%480, y=n(i,202)%109;
        if(light!=="night"||i%2===0)line(x,y,x-1,y+2,"#c4cfc0");
      }
    }
  } finally {
    ctx.restore();
  }
}
