"""HTML/CSS/JS for the interactive poster (filled in by make_web.py).

The poster is drawn as one SVG with the same geometry as the PNG. Tap a name or a ribbon
(one term), a place on the map (everyone born there) or an era (bar, legend or chip) to
light up only those ribbons; zoom buttons enlarge the poster inside a scrollable frame
so the names can be read on a phone.

Security: a Content-Security-Policy meta tag blocks every outside resource (no CDNs, no
network requests) and allows only the page's own <style> and <script>, pinned by their
SHA-256 hashes (no 'unsafe-inline'), so any injected script or style would not run. The
data is embedded as JSON (escaped so it cannot close its <script> element) and every value
from the spreadsheet is put on the page with textContent / setAttribute, never as HTML.
Colours from the config are checked to be hex codes before they go into the CSS.

Mobile: toolbar wraps, eras become a dropdown, details open as a bottom sheet (above the
phone's home bar), 16 px search box (no iOS auto-zoom), 44 px touch targets on touch
screens, zoom up to 8x keeping the centre in view, and pinch-zoom is never disabled.
"""

import base64
import hashlib
import json
import re

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src '__STYLE_HASH__'; script-src '__SCRIPT_HASH__'; img-src data:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light">
<title>__TITLE__</title>
<style>
:root{--paper:__PAPER__;--ink:__INK__;--grid:__GRID__;--land:__LAND__;--landf:__LANDF__;--border:__BORDER__;--muted:#6b665f;--hl:#c0392b}
*{box-sizing:border-box}
html,body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.bar{position:sticky;top:0;z-index:5;background:var(--paper);border-bottom:1px solid var(--grid);padding:8px 12px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.btn{min-height:36px;min-width:36px;padding:6px 12px;border:1px solid var(--border);border-radius:18px;background:#fff9;color:var(--ink);font:inherit;font-size:14px;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.btn[aria-pressed="true"]{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.dot{width:11px;height:11px;border-radius:50%;flex:none}
.search{min-height:36px;padding:6px 12px;border:1px solid var(--border);border-radius:18px;font:inherit;font-size:14px;background:#fff;color:var(--ink);width:210px}
.status{flex-basis:100%;margin:0;font-size:13px;color:var(--muted)}
.frame{overflow:auto;-webkit-overflow-scrolling:touch}
#poster{display:block;width:100%;height:auto;font-family:Georgia,"DejaVu Serif",serif}
.rib{fill:none;transition:opacity .15s}
.hit{fill:none;stroke:transparent;cursor:pointer;pointer-events:stroke}
.nm,.node,.erabar,.leg{cursor:pointer}
.nm:focus,.node:focus,.erabar:focus{outline:none}
.focus .rib{opacity:.05}
.focus .rib.hl{opacity:1}
.focus .nm{opacity:.3}
.focus .nm.hl{opacity:1;fill:var(--hl)}
.focus .tdot{opacity:.25}
.focus .tdot.hl{opacity:1}
.node.hl{stroke:var(--hl)}
.halo{paint-order:stroke;stroke:var(--paper);stroke-linejoin:round}
.card{position:fixed;right:14px;bottom:14px;z-index:6;width:min(360px,calc(100vw - 28px));max-height:60vh;overflow:auto;background:#fff;border:1px solid var(--grid);border-radius:12px;padding:12px 14px;box-shadow:0 2px 10px #0002;display:none}
.card.show{display:block}
.card h2{margin:0 26px 4px 0;font:600 19px/1.25 Georgia,"DejaVu Serif",serif}
.card p{margin:3px 0;font-size:14px}
.card .close{position:absolute;top:6px;right:6px;min-height:32px;min-width:32px;border:0;background:none;font-size:20px;cursor:pointer;color:var(--ink)}
.card ul{margin:6px 0 0;padding:0;list-style:none}
.card li button{border:0;background:none;padding:4px 0;font:inherit;font-size:14px;color:var(--ink);text-align:left;cursor:pointer;text-decoration:underline}
.tag{display:inline-block;font-size:11px;padding:0 7px;border-radius:9px;border:1px solid var(--ink);margin-left:6px;vertical-align:middle}
footer{padding:10px 14px 90px;font-size:13px;color:var(--muted)}
footer p{margin:3px 0}
.sr{position:absolute;left:-9999px}
.erasel{display:none;min-height:36px;padding:6px 10px;border:1px solid var(--border);border-radius:18px;background:#fff;color:var(--ink);font:inherit;font-size:14px}
.contents{display:contents}
@media (pointer:coarse){.btn,.search,.erasel{min-height:44px}.btn{min-width:44px}.card .close{min-height:44px;min-width:44px}.card li button{padding:10px 0}}
@media (max-width:700px){.bar{position:static}.card{right:0;left:0;bottom:0;width:100%;border-radius:12px 12px 0 0;max-height:50vh;padding-bottom:calc(12px + env(safe-area-inset-bottom))}.search{flex:1 1 100%;width:auto;font-size:16px}.erasel{font-size:16px}#eras{display:none!important}.erasel{display:inline-block;flex:1 1 auto}}
</style>
</head>
<body>
<div class="bar" role="toolbar" aria-label="Explore the poster">
  <label class="sr" for="q">Search a name</label>
  <input id="q" class="search" type="search" placeholder="Search a name" autocomplete="off">
  <span id="eras" class="contents"></span>
  <label class="sr" for="erasel">Era</label><select id="erasel" class="erasel"><option value="">All eras</option></select>
  <button class="btn" id="zout" type="button" aria-label="Zoom out">−</button>
  <button class="btn" id="zin" type="button" aria-label="Zoom in">+</button>
  <button class="btn" id="zfit" type="button">Fit</button>
  <button class="btn" id="clear" type="button">Clear</button>
  <p class="status" id="status" aria-live="polite"></p>
</div>
<div class="frame" id="frame"><svg id="poster" role="img" xmlns="http://www.w3.org/2000/svg"></svg></div>
<div class="card" id="card" role="dialog" aria-label="Details"><button class="close" id="close" type="button" aria-label="Close">×</button><div id="cardbody"></div></div>
<footer><p id="intro"></p><p id="sources"></p><p id="version"></p></footer>
<script type="application/json" id="data">__DATA__</script>
<script>
(function(){
"use strict";
var D=JSON.parse(document.getElementById("data").textContent);
var NS="http://www.w3.org/2000/svg",svg=document.getElementById("poster");
var MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
function $(id){return document.getElementById(id);}
function S(tag,attrs,text){var e=document.createElementNS(NS,tag);for(var k in attrs){if(attrs[k]!=null)e.setAttribute(k,attrs[k]);}if(text!=null)e.textContent=text;return e;}
function H(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
function fold(s){return (s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();}
function fmt(iso){if(!iso)return "?";var p=iso.split("-");return (+p[2])+" "+MONTHS[+p[1]-1]+" "+p[0];}
function num(x){return x==null?"?":x.toLocaleString("en-US");}
var color=D.eras.map(function(e){return e.color;}),F=D.fonts;
var placeBy={};D.places.forEach(function(p){placeBy[p.key]=p;});
svg.setAttribute("viewBox","0 0 "+D.W+" "+D.H);
svg.setAttribute("aria-label",D.title+". "+D.subtitle);
svg.appendChild(S("rect",{x:0,y:0,width:D.W,height:D.H,fill:D.style.paper}));

/* basemap */
D.shapes.forEach(function(s){svg.appendChild(S("path",{d:s.d,fill:s.home?D.style.land:D.style.land_foreign,stroke:D.style.border,"stroke-width":s.home?0.6:0.5}));});
/* timeline grid */
var G=D.grid;
G.years.forEach(function(y){svg.appendChild(S("line",{x1:y.x,x2:y.x,y1:G.y1,y2:G.y0,stroke:D.style.grid,"stroke-width":0.4}));svg.appendChild(S("text",{x:y.x,y:y.ty,"font-size":F.axis,"text-anchor":"middle",fill:D.style.ink},y.label));});
G.rows.forEach(function(y){svg.appendChild(S("line",{x1:G.tx0,x2:G.tx1,y1:y,y2:y,stroke:D.style.grid,"stroke-width":0.25}));});

/* terms: timeline dots, names, ribbons (+ wide invisible hit lines) */
var ribs={},names={},dots={};
var gR=S("g"),gH=S("g"),gN=S("g"),gD=S("g");
var nameX=G.tx0-0.005*D.W;
D.terms.forEach(function(t){
  var c=color[t.e],dash=t.defacto?D.dash.join(" "):null;
  var a=S("path",{d:t.p1,class:"rib",stroke:c,"stroke-width":D.lw,"stroke-opacity":0.45,"stroke-dasharray":dash});
  var b=S("path",{d:t.p2,class:"rib",stroke:c,"stroke-width":D.lw,"stroke-opacity":0.4,"stroke-dasharray":dash});
  gR.appendChild(a);gR.appendChild(b);ribs[t.seq]=[a,b];
  [t.p1,t.p2].forEach(function(d){var h=S("path",{d:d,class:"hit","stroke-width":Math.max(D.lw*4,6)});h.addEventListener("click",function(){select({kind:"term",seq:t.seq});});gH.appendChild(h);});
  var dc=S("circle",{cx:t.dx,cy:t.ny,r:Math.max(t.dr,0.6),fill:c,"fill-opacity":0.55,class:"tdot"});gD.appendChild(dc);
  gD.appendChild(S("circle",{cx:t.dx,cy:t.ny,r:0.7,fill:D.style.ink,class:"tdot"}));dots[t.seq]=dc;
  var n=S("text",{x:nameX,y:t.ny,"font-size":F.names,"text-anchor":"end","dominant-baseline":"central",fill:D.style.ink,class:"nm",tabindex:0,role:"button"},t.label);
  n.addEventListener("click",function(){select({kind:"term",seq:t.seq});});
  n.addEventListener("keydown",function(ev){if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();select({kind:"term",seq:t.seq});}});
  gN.appendChild(n);names[t.seq]=n;
});
svg.appendChild(gD);svg.appendChild(gN);svg.appendChild(gR);svg.appendChild(gH);

/* era column */
D.era_bars.forEach(function(e){
  var g=S("g",{class:"erabar",tabindex:0,role:"button"});
  g.appendChild(S("line",{x1:e.x,x2:e.x,y1:e.y0,y2:e.y1,stroke:D.style.ink,"stroke-width":D.erabar}));
  g.appendChild(S("rect",{x:e.x-6,y:e.y0,width:12,height:e.y1-e.y0,fill:"transparent"}));
  g.appendChild(S("text",{x:e.tx,y:e.ty,"font-size":F.era,"font-weight":"bold","dominant-baseline":"central",fill:D.style.ink,class:"halo","stroke-width":D.halo},e.label));
  g.addEventListener("click",function(){select({kind:"era",e:e.i});});
  g.addEventListener("keydown",function(ev){if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();select({kind:"era",e:e.i});}});
  svg.appendChild(g);
});

/* place nodes */
var nodeEl={};
D.places.forEach(function(p){
  var c=S("circle",{cx:p.x,cy:p.y,r:p.r,fill:D.style.paper,stroke:D.style.ink,"stroke-width":0.7,class:"node",tabindex:0,role:"button","aria-label":p.label+": "+p.n+" term"+(p.n===1?"":"s")});
  c.appendChild(S("title",{},p.label+" · "+p.n+" term"+(p.n===1?"":"s")));
  c.addEventListener("click",function(){select({kind:"place",key:p.key});});
  c.addEventListener("keydown",function(ev){if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();select({kind:"place",key:p.key});}});
  svg.appendChild(c);nodeEl[p.key]=c;
  svg.appendChild(S("text",{x:p.lx,y:p.ly,"font-size":F.places,"text-anchor":p.anchor,"dominant-baseline":"central",fill:D.style.ink,class:"halo","stroke-width":D.halo,"pointer-events":"none"},p.label));
});

/* titles, legend, credits */
var T=D.titlepos;
svg.appendChild(S("text",{x:T.x,y:T.ty,"font-size":F.title,"font-weight":"bold",fill:D.style.ink},D.title));
svg.appendChild(S("text",{x:T.x,y:T.sy,"font-size":F.subtitle,"font-style":"italic",fill:D.style.ink},D.subtitle));
svg.appendChild(S("text",{x:T.cx,y:T.cy,"font-size":F.credits,"text-anchor":"end",fill:D.style.ink},D.credits));
D.legend.forEach(function(l){
  var g=S("g",{class:"leg"});g.appendChild(S("line",{x1:l.x,x2:l.x2,y1:l.y,y2:l.y,stroke:color[l.i],"stroke-width":3*D.lw}));
  g.appendChild(S("text",{x:l.tx,y:l.y,"font-size":F.legend,"dominant-baseline":"central",fill:D.style.ink},D.eras[l.i].name));
  g.appendChild(S("rect",{x:l.x,y:l.y-F.legend,width:(l.tx-l.x)+F.legend*14,height:F.legend*2,fill:"transparent"}));
  g.addEventListener("click",function(){select({kind:"era",e:l.i});});svg.appendChild(g);
});

/* toolbar */
var eraBtns=D.eras.map(function(e,i){var b=H("button","btn");b.type="button";var d=H("span","dot");d.style.background=e.color;b.appendChild(d);b.appendChild(document.createTextNode(e.name));b.addEventListener("click",function(){select({kind:"era",e:i});});$("eras").appendChild(b);return b;});
D.eras.forEach(function(e,i){var o=document.createElement("option");o.value=String(i);o.textContent=e.name;$("erasel").appendChild(o);});
$("erasel").addEventListener("change",function(){if(this.value==="")select(null);else select({kind:"era",e:+this.value});});
var zoom=1,frame=$("frame");
function setZoom(z){var maxZ=window.innerWidth<700?8:5;z=Math.max(1,Math.min(maxZ,z));
  var cx=(frame.scrollLeft+frame.clientWidth/2)/frame.scrollWidth,cy=(window.scrollY+window.innerHeight/2-frame.offsetTop)/Math.max(frame.scrollHeight,1);
  zoom=z;svg.style.width=(zoom*100)+"%";
  frame.scrollLeft=cx*frame.scrollWidth-frame.clientWidth/2;
  window.scrollTo(window.scrollX,Math.max(0,cy*frame.scrollHeight+frame.offsetTop-window.innerHeight/2));}
$("zin").addEventListener("click",function(){setZoom(zoom*1.5);});
$("zout").addEventListener("click",function(){setZoom(zoom/1.5);});
$("zfit").addEventListener("click",function(){setZoom(1);});
$("clear").addEventListener("click",function(){$("q").value="";select(null);});
$("close").addEventListener("click",function(){select(null);});
document.addEventListener("keydown",function(ev){if(ev.key==="Escape")select(null);});
$("q").addEventListener("input",function(){var q=fold(this.value.trim());if(!q){select(null);return;}select({kind:"search",q:q,raw:this.value.trim()});});
$("intro").textContent=D.intro;
$("sources").textContent=D.sources.length?"Sources: "+D.sources.join(" · "):"";
$("version").textContent="Interactive version "+D.version+", drawn from the same spreadsheet and rules as the poster.";

/* selection */
var cur=null;
function matches(sel,t){
  if(sel.kind==="term")return t.seq===sel.seq;
  if(sel.kind==="place")return t.place===sel.key;
  if(sel.kind==="era")return t.e===sel.e;
  if(sel.kind==="search")return fold(t.name).indexOf(sel.q)>=0;return false;}
function select(sel){
  if(sel&&cur&&sel.kind===cur.kind&&sel.kind!=="search"&&(sel.seq===cur.seq&&sel.key===cur.key&&sel.e===cur.e))sel=null;
  cur=sel;var hits=[];
  D.terms.forEach(function(t){var on=!!sel&&matches(sel,t);if(on)hits.push(t);
    ribs[t.seq].forEach(function(p){p.classList.toggle("hl",on);p.setAttribute("stroke-opacity",on?0.95:(ribs[t.seq][0]===p?0.45:0.4));p.setAttribute("stroke-width",on?D.lw*2.2:D.lw);});
    names[t.seq].classList.toggle("hl",on);dots[t.seq].classList.toggle("hl",on);});
  svg.classList.toggle("focus",!!sel);
  var hp={};hits.forEach(function(t){hp[t.place]=1;});
  Object.keys(nodeEl).forEach(function(k){nodeEl[k].classList.toggle("hl",!!hp[k]);nodeEl[k].setAttribute("stroke-width",hp[k]?2:0.7);});
  eraBtns.forEach(function(b,i){b.setAttribute("aria-pressed",String(!!sel&&sel.kind==="era"&&sel.e===i));});
  $("erasel").value=(sel&&sel.kind==="era")?String(sel.e):"";
  $("status").textContent=sel?hits.length+" of "+D.terms.length+" terms highlighted":"Tap a name, a ribbon, a place or an era. Use + to zoom in and read.";
  renderCard(sel,hits);
}
function line(box,label,value){if(!value)return;var p=H("p");p.appendChild(H("strong",null,label+": "));p.appendChild(document.createTextNode(value));box.appendChild(p);}
function renderCard(sel,hits){
  var card=$("card"),box=$("cardbody");box.textContent="";
  if(!sel){card.classList.remove("show");return;}
  card.classList.add("show");
  if(sel.kind==="term"&&hits.length){var t=hits[0];
    var h=H("h2",null,t.name);if(t.defacto)h.appendChild(H("span","tag","de facto"));box.appendChild(h);
    var e=H("p");var d=H("span","dot");d.style.display="inline-block";d.style.marginRight="6px";d.style.background=color[t.e];e.appendChild(d);e.appendChild(document.createTextNode(t.era||""));box.appendChild(e);
    line(box,"Term","#"+t.seq+" · "+fmt(t.took)+" – "+fmt(t.left)+" · "+num(t.days)+" days");
    line(box,"Status",t.status);line(box,"Party",t.party);
    line(box,"Born",[t.birthplace,(t.department&&t.department!==t.country)?t.department:null,t.country].filter(Boolean).join(", ")||"Unknown");
    line(box,"On the map",placeBy[t.place].label);
    if(t.terms_total>1)box.appendChild(H("p",null,"One of "+t.terms_total+" terms held by "+t.name+"."));
    return;}
  var title=sel.kind==="place"?placeBy[sel.key].label:sel.kind==="era"?D.eras[sel.e].name:"Names with “"+sel.raw+"”";
  box.appendChild(H("h2",null,title));box.appendChild(H("p",null,hits.length+" term"+(hits.length===1?"":"s")));
  var ul=H("ul");hits.forEach(function(t){var li=H("li"),b=H("button",null,"#"+t.seq+"  "+t.name+" ("+(t.took||"?").slice(0,4)+")");b.type="button";b.addEventListener("click",function(){select({kind:"term",seq:t.seq});});li.appendChild(b);ul.appendChild(li);});box.appendChild(ul);
}

select(null);
})();
</script>
</body>
</html>
"""


HEX = re.compile(r"^#[0-9A-Fa-f]{3,8}$")


def _csp_hash(html, tag):
    """SHA-256 (base64) of the first <tag>…</tag> body that has no attributes."""
    m = re.search(rf"<{tag}>(.*?)</{tag}>", html, re.S)
    return "sha256-" + base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode()


def render_page(data):
    """Fill the template. JSON is made safe to sit inside a <script> element."""
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    blob = (blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    st = data["style"]
    html = PAGE
    for key, name in (("__PAPER__", "paper"), ("__INK__", "ink"), ("__GRID__", "grid"),
                      ("__LAND__", "land"), ("__LANDF__", "land_foreign"), ("__BORDER__", "border")):
        if not HEX.match(str(st[name])):
            raise ValueError(f"style.{name} must be a hex colour like #2b2620, got {st[name]!r}")
        html = html.replace(key, st[name])
    title = (data["title"].replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))
    html = html.replace("__TITLE__", title).replace("__DATA__", blob)
    # hashes last, over the exact bytes the browser will see
    return (html.replace("__STYLE_HASH__", _csp_hash(html, "style"))
                .replace("__SCRIPT_HASH__", _csp_hash(html, "script")))
