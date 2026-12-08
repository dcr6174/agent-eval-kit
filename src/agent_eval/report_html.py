"""Self-contained HTML reports: one file, inline CSS, JS and SVG icons, no network requests."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from agent_eval.report_md import first_failure
from agent_eval.results import RunResult, TaskResult

CSS = """
:root{color-scheme:light dark;
--bg:#f6f7f9;--surface:#fff;--surface-2:#f1f3f6;--ink:#151a21;--muted:#5a6472;--faint:#8a93a0;--line:#e3e6eb;
--line-2:#d5dae1;--accent:#2457a6;--accent-bg:#e9f0fb;
--pass:#17794a;--pass-bg:#e5f4ec;--fail:#c0321f;--fail-bg:#fdebe8;--warn:#8f5b00;--warn-bg:#fcf1d8;
--shadow:0 1px 2px rgba(16,24,40,.04),0 1px 3px rgba(16,24,40,.06);
--mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
--sans:Inter,"Inter var",ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--r:12px;--r-sm:8px}
@media (prefers-color-scheme:dark){:root{
--bg:#0e1116;--surface:#161b22;--surface-2:#1d232c;--ink:#e7eaee;--muted:#a1aab6;--faint:#78818d;--line:#29313b;
--line-2:#36404c;--accent:#7eaaf5;--accent-bg:rgba(126,170,245,.13);
--pass:#5cc893;--pass-bg:rgba(92,200,147,.13);--fail:#ff8a7a;--fail-bg:rgba(255,138,122,.13);--warn:#e8b54d;
--warn-bg:rgba(232,181,77,.13);--shadow:0 1px 2px rgba(0,0,0,.3),0 1px 3px rgba(0,0,0,.25)}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
main{max-width:1200px;margin:0 auto;padding:32px 24px 56px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
code,pre,.mono{font-family:var(--mono);font-size:13px}
svg.i{width:16px;height:16px;flex:none;stroke:currentColor;fill:none;stroke-width:2;stroke-linecap:round;
stroke-linejoin:round;vertical-align:-3px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:6px}
h1{font-size:28px;line-height:1.15;letter-spacing:-.02em;margin:6px 0 6px;font-weight:700}
h2{font-size:19px;line-height:1.2;letter-spacing:-.01em;margin:0;font-weight:650}
.brand{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px;font-weight:600}
.brand .mark{width:20px;height:20px;border-radius:6px;background:var(--accent);display:grid;place-items:center;color:#fff}
@media (prefers-color-scheme:dark){.brand .mark{color:#0e1116}}
.brand .mark svg{width:13px;height:13px;stroke-width:3}
.meta{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--muted);font-size:13px;margin:0}
.meta b{color:var(--ink);font-weight:600}.meta code{font-size:12.5px;color:var(--ink)}
section{margin-top:36px}.sec-head{display:flex;align-items:center;justify-content:space-between;gap:12px;
flex-wrap:wrap;margin-bottom:14px}.sec-head .count{color:var(--muted);font-size:13px;font-weight:500;margin-left:6px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);box-shadow:var(--shadow)}
/* verdict */
.verdict{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:24px}
.tile{padding:16px 18px;min-width:0}.tile .k{color:var(--muted);font-size:13px;font-weight:550}
.tile .v{font-size:26px;line-height:1.15;font-weight:680;letter-spacing:-.02em;margin-top:6px;
font-variant-numeric:tabular-nums;white-space:nowrap}
.tile .v small{font-size:15px;font-weight:550;color:var(--muted);letter-spacing:0}
.tile .h{color:var(--muted);font-size:13px;margin-top:4px}
.hero{grid-column:span 2;grid-row:span 2;padding:20px 22px;display:flex;flex-direction:column;gap:14px}
.hero .v{font-size:56px;line-height:1;letter-spacing:-.035em;margin-top:8px}
.meter{height:8px;border-radius:99px;background:var(--surface-2);overflow:hidden;border:1px solid var(--line)}
.meter>i{display:block;height:100%;background:var(--pass);border-radius:99px}
.hero .pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:auto;border-top:1px solid var(--line);
padding-top:14px}.hero .pair .v{font-size:24px;margin-top:2px}
.strip{display:flex;flex-wrap:wrap;gap:8px 28px;margin-top:12px;padding:12px 18px;font-size:13px;color:var(--muted)}
.strip b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums;margin-left:6px}
.callout{display:flex;gap:14px;align-items:flex-start;padding:16px 18px;margin-top:16px;border-radius:var(--r);
border:1px solid var(--line)}.callout>svg.i{width:20px;height:20px;margin-top:1px}
.callout.bad{background:var(--fail-bg);border-color:transparent}.callout.bad>svg.i{color:var(--fail)}
.callout.good{background:var(--pass-bg);border-color:transparent}.callout.good>svg.i{color:var(--pass)}
.callout.info{background:var(--surface)}.callout.info>svg.i{color:var(--muted)}
.callout .t{font-weight:650}.callout .d{color:var(--muted);font-size:13.5px}
.callout ul{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:6px}
.callout li{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;font-size:14px}
.callout li .why{color:var(--muted);font-size:13px}
.notes{margin-top:12px;color:var(--muted);font-size:13px;display:flex;gap:8px;align-items:flex-start}
/* pills, tags, dots */
.pill{display:inline-flex;align-items:center;gap:4px;padding:2px 9px 2px 7px;border-radius:99px;font-size:12.5px;
font-weight:600;line-height:18px;white-space:nowrap}.pill svg.i{width:13px;height:13px;stroke-width:2.6;vertical-align:0}
.pill.p{background:var(--pass-bg);color:var(--pass)}.pill.f{background:var(--fail-bg);color:var(--fail)}
.pill.w{background:var(--warn-bg);color:var(--warn)}.pill.n{background:var(--surface-2);color:var(--muted)}
.tag{display:inline-block;padding:0 7px;border-radius:6px;background:var(--surface-2);color:var(--muted);
font-size:12px;line-height:20px;margin:2px 4px 0 0}
.dots{display:inline-flex;gap:4px;align-items:center;vertical-align:middle}
.dots i{width:12px;height:12px;border-radius:50%;display:inline-block}
.dots i.p{background:var(--pass)}.dots i.f{border:2px solid var(--fail);background:transparent}
.frac{color:var(--muted);font-size:13px;margin-left:8px;font-variant-numeric:tabular-nums}
/* toolbar */
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.seg{display:inline-flex;background:var(--surface-2);border:1px solid var(--line);border-radius:10px;padding:3px;gap:2px}
.seg button{border:0;background:transparent;color:var(--muted);font:inherit;font-size:14px;font-weight:550;
padding:0 12px;min-height:36px;border-radius:7px;cursor:pointer;display:inline-flex;align-items:center;gap:6px;
transition:background .15s ease-out,color .15s ease-out}
.seg button:hover{color:var(--ink)}
.seg button[aria-pressed=true]{background:var(--surface);color:var(--ink);box-shadow:var(--shadow)}
.seg button .n{font-size:12px;color:var(--faint);font-variant-numeric:tabular-nums}
.search{position:relative;flex:1;min-width:200px;max-width:340px;margin-left:auto}
.search svg.i{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--faint)}
.search input{width:100%;min-height:42px;padding:0 12px 0 36px;border:1px solid var(--line-2);border-radius:10px;
background:var(--surface);color:var(--ink);font:inherit;font-size:14px}
.search input::placeholder{color:var(--faint)}
.search input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-bg)}
.btn{border:1px solid var(--line-2);background:var(--surface);color:var(--ink);font:inherit;font-size:14px;
font-weight:550;min-height:36px;padding:0 12px;border-radius:var(--r-sm);cursor:pointer;
transition:background .15s ease-out}.btn:hover{background:var(--surface-2)}
.btn.ghost{border-color:transparent;background:transparent;color:var(--muted)}.btn.ghost:hover{color:var(--ink);
background:var(--surface-2)}
/* tables */
.tbl{overflow:hidden}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12.5px;color:var(--muted);font-weight:600;background:var(--surface-2);padding-top:9px;padding-bottom:9px}
tbody tr:last-child td{border-bottom:0}
tbody tr[data-state]:hover td{background:color-mix(in srgb,var(--surface-2) 55%,transparent)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td .name{font-weight:600}.reason{display:flex;gap:6px;align-items:flex-start;color:var(--fail);font-size:13px;
margin-top:4px}.reason svg.i{width:14px;height:14px;margin-top:2px}
td.st,#tasks th:first-child{width:1%;white-space:nowrap;padding-right:22px}
.tbl.mid td{vertical-align:middle}#tasks td.st .pill{margin-top:2px}.tbl.mid td.st .pill{margin-top:0}
.callouts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-top:16px}
.callouts .callout{margin-top:0}.callout ul.inline{display:flex;flex-wrap:wrap;gap:6px 16px}
.empty td{text-align:center;color:var(--muted);padding:28px}
.tags-list{display:grid;gap:10px;padding:16px 18px}
.tagrow{display:grid;grid-template-columns:minmax(110px,180px) 1fr 64px 64px;gap:14px;align-items:center;font-size:14px}
.tagrow .pct{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.tagrow .runs{text-align:right;color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
/* traces */
details>summary{list-style:none;cursor:pointer}details>summary::-webkit-details-marker{display:none}
.chev{transition:transform .2s ease-out;color:var(--faint)}details[open]>summary .chev{transform:rotate(90deg)}
details.task{margin-bottom:10px;scroll-margin-top:16px;background:var(--surface);border:1px solid var(--line);
border-radius:var(--r);box-shadow:var(--shadow)}
details.task>summary{display:flex;align-items:center;gap:10px;padding:14px 16px;min-height:52px;flex-wrap:wrap}
details.task>summary .name{font-weight:650}details.task>summary .right{margin-left:auto;color:var(--muted);font-size:13px}
details.task:target,details.task.flash{box-shadow:0 0 0 2px var(--accent)}
.task-body{border-top:1px solid var(--line);padding:4px 16px 16px}
.sys{margin-top:12px;font-size:13px}.sys>summary{color:var(--muted);display:inline-flex;gap:6px;align-items:center;
min-height:32px}.sys p{margin:4px 0 0;color:var(--muted);white-space:pre-wrap;max-width:80ch}
details.trial{border:1px solid var(--line);border-radius:10px;margin-top:12px;background:var(--surface)}
details.trial>summary{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;min-height:46px}
details.trial>summary .tt{font-weight:650;font-size:14px}
details.trial>summary .stats{color:var(--muted);font-size:12.5px;margin-left:auto;font-variant-numeric:tabular-nums}
.trial-body{padding:4px 14px 14px;border-top:1px solid var(--line)}
ol.tl{list-style:none;margin:0;padding:0;position:relative}
ol.tl>li{position:relative;padding:14px 0 0 28px}
ol.tl>li:before{content:"";position:absolute;left:8px;top:0;bottom:0;width:2px;background:var(--line)}
ol.tl>li:first-child:before{top:20px}ol.tl>li:last-child:before{bottom:auto;height:20px}
ol.tl>li>.node{position:absolute;left:3px;top:18px;width:12px;height:12px;border-radius:50%;background:var(--surface);
border:2px solid var(--line-2)}
ol.tl>li.user>.node{border-color:var(--accent);background:var(--accent)}
ol.tl>li.final>.node{border-color:var(--pass);background:var(--pass)}ol.tl>li.final.bad>.node{border-color:var(--fail);background:var(--fail)}
.who{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;font-size:12.5px;color:var(--muted)}
.who b{color:var(--ink);font-size:13px;font-weight:650}.who .m{font-family:var(--mono);font-size:12px;color:var(--faint)}
.msg{margin-top:4px;white-space:pre-wrap;word-break:break-word;max-width:80ch}
li.final .msg{background:var(--pass-bg);border-radius:var(--r-sm);padding:10px 12px}
li.final.bad .msg{background:var(--fail-bg)}
.call{margin-top:8px;border:1px solid var(--line);border-radius:var(--r-sm);overflow:hidden}
.call-h{display:flex;gap:8px;align-items:center;padding:7px 12px;background:var(--surface-2);font-size:12.5px;
color:var(--muted);flex-wrap:wrap}.call-h code{color:var(--accent);font-weight:650;font-size:13px}
.call-h .m{margin-left:auto;font-family:var(--mono);font-size:12px;color:var(--faint)}
.io{padding:8px 12px;border-top:1px solid var(--line)}.io:first-of-type{border-top:0}
.io .lbl{font-size:11.5px;font-weight:650;color:var(--faint);text-transform:uppercase;letter-spacing:.05em}
.io.err .lbl{color:var(--fail)}.io.err pre{color:var(--fail)}
pre{margin:4px 0 0;white-space:pre-wrap;word-break:break-word;line-height:1.5;color:var(--ink)}
details.payload>summary{display:flex;gap:8px;align-items:center;min-height:28px;margin-top:2px}
details.payload>summary .pv{font-family:var(--mono);font-size:12.5px;color:var(--muted);white-space:nowrap;
overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1}
details.payload>summary .more{font-size:12.5px;color:var(--accent);white-space:nowrap;font-weight:550}
details.payload[open]>summary .pv{display:none}details.payload[open]>summary .more:after{content:" (hide)"}
details.payload pre{max-height:420px;overflow:auto}
.trace-err{display:flex;gap:8px;margin-top:12px;color:var(--fail);font-size:13.5px}
.checks{margin-top:16px;border-top:1px dashed var(--line-2);padding-top:12px}
.checks h4{margin:0 0 8px;font-size:12.5px;color:var(--muted);font-weight:650}
.checks ul{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.checks li{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;font-size:13.5px}
.checks li code{font-size:12.5px}.checks li .det{color:var(--muted)}.checks li.f .det{color:var(--ink)}
/* compare */
.runs-ab{display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:stretch;margin-top:20px}
.runs-ab .arrow{display:grid;place-items:center;color:var(--faint)}
.runs-ab .tile .v{font-size:17px;white-space:normal;word-break:break-all}
.delta{display:inline-flex;gap:4px;align-items:center;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.delta svg.i{width:14px;height:14px;stroke-width:2.6}
.delta.better{color:var(--pass)}.delta.worse{color:var(--fail)}.delta.same{color:var(--faint);font-weight:500}
.delta .w{font-weight:500;font-size:12.5px}
footer{color:var(--faint);font-size:12.5px;margin-top:48px;padding-top:16px;border-top:1px solid var(--line)}
.hide{display:none!important}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (max-width:900px){.verdict{grid-template-columns:repeat(2,minmax(0,1fr))}.hero{grid-row:auto}}
@media (max-width:760px){
main{padding:20px 14px 40px}h1{font-size:24px}.hero .v{font-size:48px}
.search{max-width:none;margin-left:0;flex-basis:100%}.seg{width:100%}.seg button{flex:1;justify-content:center;padding:0 6px}
#tasks thead{display:none}#tasks tr[data-state]{display:flex;flex-wrap:wrap;gap:6px 16px;padding:14px;
border-bottom:1px solid var(--line)}#tasks tr[data-state]:last-child{border-bottom:0}
#tasks td{border:0;padding:0}#tasks td.task{flex-basis:100%;order:-1}
#tasks td[data-label]{font-size:13px}#tasks td[data-label]:before{content:attr(data-label) " ";color:var(--muted)}
#tasks td.st{order:-2}
.tagrow{grid-template-columns:minmax(80px,1fr) 1.2fr 52px;gap:10px}.tagrow .runs{display:none}
.runs-ab{grid-template-columns:1fr}.runs-ab .arrow{transform:rotate(90deg)}
details.trial>summary .stats{margin-left:0;flex-basis:100%}
ol.tl>li{padding-left:24px}}
@media (max-width:420px){.verdict{grid-template-columns:1fr 1fr;gap:10px}.tile{padding:14px}.tile .v{font-size:22px}
.hero .v{font-size:46px}.hero .pair .v{font-size:22px}
.seg button .n{display:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
@media print{
:root{--bg:#fff;--surface:#fff;--surface-2:#f4f5f7;--shadow:none;color-scheme:light}
body{font-size:12px}main{max-width:none;padding:0}.toolbar,.noprint{display:none!important}
.card,details.task,details.trial,.tile,tr{break-inside:avoid}tr[data-state].hide{display:table-row!important}
details.payload>summary .pv{display:none}a{color:inherit}}
"""

ICONS = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
    '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "chev": '<path d="m9 18 6-6-6-6"/>',
    "up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
    "down": '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
    "minus": '<path d="M5 12h14"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "ok": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "wave": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "arrow": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "skip": '<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/>',
}

SPRITE = (
    '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
    + "".join(f'<symbol id="i-{k}" viewBox="0 0 24 24">{v}</symbol>' for k, v in ICONS.items())
    + "</defs></svg>"
)

JS = """
(function(){
  var rows=[].slice.call(document.querySelectorAll('#tasks tbody tr[data-state]'));
  var buttons=[].slice.call(document.querySelectorAll('[data-filter]'));
  var search=document.getElementById('q');var empty=document.getElementById('empty');
  var live=document.getElementById('shown');var mode='all';
  function apply(){
    var q=(search&&search.value||'').toLowerCase().trim();var n=0;
    rows.forEach(function(r){
      var st=r.getAttribute('data-state');
      var okMode=mode==='all'||st===mode||(mode==='failing'&&(st==='fail'||st==='flaky'));
      var okQ=!q||r.textContent.toLowerCase().indexOf(q)>=0;
      var show=okMode&&okQ;r.classList.toggle('hide',!show);if(show){n++;}
    });
    if(empty){empty.classList.toggle('hide',n>0);}
    if(live){live.textContent='Showing '+n+' of '+rows.length;}
  }
  buttons.forEach(function(b){b.addEventListener('click',function(){
    mode=b.getAttribute('data-filter');
    buttons.forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});apply();});});
  if(search){search.addEventListener('input',apply);}
  var clr=document.getElementById('clear');
  if(clr){clr.addEventListener('click',function(){if(search){search.value='';}
    var all=document.querySelector('[data-filter="all"]');if(all){all.click();}else{apply();}});}
  function setAll(open){[].slice.call(document.querySelectorAll('details.task')).forEach(function(d){d.open=open;});}
  var ex=document.getElementById('expand-all');var co=document.getElementById('collapse-all');
  if(ex){ex.addEventListener('click',function(){setAll(true);});}
  if(co){co.addEventListener('click',function(){setAll(false);});}
  function openTarget(id){var d=document.getElementById(id);if(!d){return;}d.open=true;
    d.classList.add('flash');setTimeout(function(){d.classList.remove('flash');},1600);}
  [].slice.call(document.querySelectorAll('a[data-open]')).forEach(function(a){
    a.addEventListener('click',function(){openTarget(a.getAttribute('data-open'));});
  });
  if(location.hash){openTarget(location.hash.slice(1));}
  window.addEventListener('beforeprint',function(){
    [].slice.call(document.querySelectorAll('details')).forEach(function(d){d.setAttribute('data-was',d.open?'1':'0');d.open=true;});});
  window.addEventListener('afterprint',function(){
    [].slice.call(document.querySelectorAll('details[data-was]')).forEach(function(d){d.open=d.getAttribute('data-was')==='1';});});
})();
"""

# A payload longer than this (characters or lines) is collapsed behind a one-line preview.
_LONG_CHARS = 320
_LONG_LINES = 10


def _icon(name: str, cls: str = "i") -> str:
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def _pct(v: Any) -> str:
    return "n/a" if v is None else f"{float(v) * 100:.1f}%"


def _ms(v: float) -> str:
    if 0 < v < 1:
        return "<1 ms"
    return f"{v:,.0f} ms" if v < 1000 else f"{v / 1000:.2f} s"


def _usd(v: Any) -> str:
    return "n/a" if v is None else f"${float(v):.4f}"


def _delta(v: Any) -> str:
    if v is None:
        return ""
    return "0" if v == 0 else f"{v:+.4g}"


def _payload(label: str, value: Any, err: bool = False) -> str:
    """A labelled monospace block; long values collapse behind a single-line preview."""
    if isinstance(value, str) and err:
        pretty = compact = value
    else:
        pretty = json.dumps(value, ensure_ascii=False, indent=2, default=str)
        compact = json.dumps(value, ensure_ascii=False, default=str)
    cls = "io err" if err else "io"
    lines = pretty.count("\n") + 1
    if len(pretty) <= _LONG_CHARS and lines <= _LONG_LINES:
        body = f"<pre>{escape(pretty)}</pre>"
    else:
        body = (
            f'<details class="payload"><summary><span class="pv">{escape(compact[:200])}</span>'
            f'<span class="more">{lines} lines</span></summary><pre>{escape(pretty)}</pre></details>'
        )
    return f'<div class="{cls}"><div class="lbl">{escape(label)}</div>{body}</div>'


def _state_pill(state: str) -> str:
    cls, icon, label = {
        "pass": ("p", "check", "Pass"),
        "fail": ("f", "x", "Fail"),
        "flaky": ("w", "alert", "Flaky"),
    }[state]
    return f'<span class="pill {cls}">{_icon(icon)}{label}</span>'


def _dots(rs: list[TaskResult]) -> str:
    words = ", ".join("pass" if r.passed else "fail" for r in rs)
    passes = sum(r.passed for r in rs)
    dots = "".join(f'<i class="{"p" if r.passed else "f"}"></i>' for r in rs)
    label = f"{passes} of {len(rs)} trials passed: {words}"
    return (
        f'<span class="dots" role="img" aria-label="{escape(label)}" title="{escape(label)}">{dots}</span>'
        f'<span class="frac">{passes}/{len(rs)}</span>'
    )


def _tile(k: str, v: str, hint: str = "", cls: str = "") -> str:
    h = f'<div class="h">{escape(hint)}</div>' if hint else ""
    return f'<div class="card tile {cls}"><div class="k">{escape(k)}</div><div class="v">{v}</div>{h}</div>'


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body>{SPRITE}<main>{body}"
        "<footer>Generated by agent-eval-kit. Self-contained: no external requests.</footer>"
        f"</main><script>{JS}</script></body></html>\n"
    )


def _brand() -> str:
    return f'<div class="brand"><span class="mark">{_icon("check")}</span>agent-eval</div>'


def _task_state(rs: list[TaskResult]) -> str:
    passes = sum(r.passed for r in rs)
    if rs and passes == len(rs):
        return "pass"
    return "fail" if passes == 0 else "flaky"


def _trial_html(r: TaskResult, prompt: str, open_: bool) -> str:
    t = r.trace
    status = ""
    if t.status != "completed":
        status = f' <span class="pill w">{_icon("alert")}{escape(t.status)}</span>'
    stats = (
        f"{t.turns} turns · {len(t.tool_calls)} tool calls · {_ms(t.latency_ms)} · "
        f"{t.input_tokens:,} in / {t.output_tokens:,} out tokens · {_usd(r.cost_usd)}"
    )
    pill = (
        f'<span class="pill p">{_icon("check")}Pass</span>'
        if r.passed
        else f'<span class="pill f">{_icon("x")}Fail</span>'
    )
    parts = [
        f'<details class="trial"{" open" if open_ else ""}><summary>{_icon("chev", "i chev")}'
        f'<span class="tt">Trial {r.trial + 1}</span>{pill}{status}<span class="stats">{stats}</span></summary>'
        '<div class="trial-body"><ol class="tl">'
    ]
    if prompt:
        parts.append(
            '<li class="user"><span class="node"></span><div class="who"><b>User</b></div>'
            f'<div class="msg">{escape(prompt)}</div></li>'
        )
    for s in t.steps:
        is_final = not s.tool_calls
        cls = "asst" + (" final" if is_final else "") + (" bad" if is_final and not r.passed else "")
        who = "Final answer" if is_final else "Assistant"
        parts.append(
            f'<li class="{cls}"><span class="node"></span><div class="who"><b>{who}</b>'
            f'<span class="m">step {s.index + 1} · {_ms(s.latency_ms)} · '
            f"{s.input_tokens:,}/{s.output_tokens:,} tok</span></div>"
        )
        if s.text:
            parts.append(f'<div class="msg">{escape(s.text)}</div>')
        for c in s.tool_calls:
            parts.append(
                f'<div class="call"><div class="call-h">Tool call <code>{escape(c.name)}</code>'
                f'<span class="m">{_ms(c.latency_ms)}</span></div>'
            )
            parts.append(_payload("Arguments", c.args))
            if c.error:
                parts.append(_payload("Error", c.error, err=True))
            else:
                parts.append(_payload("Result", c.result))
            parts.append("</div>")
        parts.append("</li>")
    parts.append("</ol>")
    if t.error:
        parts.append(f'<div class="trace-err">{_icon("alert")}<span>{escape(t.error)}</span></div>')
    if r.grades:
        parts.append('<div class="checks"><h4>Grader results</h4><ul>')
        for g in r.grades:
            cls, icon, word = {
                True: ("p", "check", "Pass"),
                False: ("f", "x", "Fail"),
                None: ("n", "skip", "Skipped"),
            }[g.passed]
            default = {True: "passed", False: "failed", None: "not counted"}[g.passed]
            detail = escape(g.detail) if g.detail else default
            parts.append(
                f'<li class="{cls}"><span class="pill {cls}">{_icon(icon)}{word}</span>'
                f'<code>{escape(g.type)}</code><span class="det">{detail}</span></li>'
            )
        parts.append("</ul></div>")
    parts.append("</div></details>")
    return "".join(parts)


def render_run_html(run: RunResult) -> str:
    m = run.metrics
    k = run.trials
    lat = m["latency_ms"]
    n_runs = m["runs"]
    cost = m["cost_usd"]

    # ---- verdict tiles
    pair_k = k if k > 1 else 1
    if k > 1:
        pair = (
            f'<div><div class="k">pass@{k}</div><div class="v">{_pct(m.get(f"pass@{k}"))}</div>'
            f'<div class="h">any of {k} trials passes</div></div>'
            f'<div><div class="k">pass^{k}</div><div class="v">{_pct(m.get(f"pass^{k}"))}</div>'
            f'<div class="h">all {k} trials pass</div></div>'
        )
    else:
        pair = (
            f'<div><div class="k">pass@{pair_k}</div><div class="v">{_pct(m.get("pass@1"))}</div>'
            '<div class="h">single-try success</div></div>'
            f'<div><div class="k">Consistency</div><div class="v">{_pct(m.get("consistency"))}</div>'
            '<div class="h">run more trials to measure</div></div>'
        )
    rate = float(m.get("pass_rate") or 0)
    hero = (
        '<div class="card tile hero"><div><div class="k">Pass rate</div>'
        f'<div class="v">{_pct(m["pass_rate"])}</div></div>'
        f'<div class="meter" role="img" aria-label="{_pct(rate)} of runs passed">'
        f'<i style="width:{rate * 100:.1f}%"></i></div>'
        f'<div class="h">{m["passed_runs"]} of {n_runs} runs passed · {m["tasks"]} tasks × {k} '
        f'trial{"s" if k != 1 else ""}</div><div class="pair">{pair}</div></div>'
    )
    tiles = [
        hero,
        _tile(
            "Est. cost",
            escape(_usd(cost["total"])),
            f"{_usd(cost['avg_per_run'])} per run",
        ),
        _tile(
            "Latency p50 / p95",
            f"{escape(_ms(lat['run_p50']))} <small>/ {escape(_ms(lat['run_p95']))}</small>",
            "per task run",
        ),
        _tile("Avg turns", f"{m['avg_turns']:.2f}", f"{m['avg_tool_calls']:.2f} tool calls per run"),
        _tile(
            "Tokens",
            f"{m['tokens']['input'] + m['tokens']['output']:,}",
            f"{m['tokens']['input']:,} in / {m['tokens']['output']:,} out",
        ),
    ]
    strip_items = [("pass@1", _pct(m.get("pass@1")))]
    if k > 1:
        strip_items.append(("Consistency", _pct(m.get("consistency"))))
    strip_items += [
        ("Tool precision", _pct(m.get("tool_precision"))),
        ("Tool recall", _pct(m.get("tool_recall"))),
        ("Cost per passed run", _usd(cost.get("per_passed_run"))),
    ]
    strip = "".join(f"<span>{escape(a)}<b>{escape(b)}</b></span>" for a, b in strip_items)

    # ---- per-task rows, failing first
    info = []
    for i, t in enumerate(run.tasks):
        rs = run.for_task(t["id"])
        info.append((i, t, rs, _task_state(rs)))
    rank = {"fail": 0, "flaky": 1, "pass": 2}
    ordered = sorted(info, key=lambda x: (rank[x[3]], x[0]))
    counts = {s: sum(1 for x in info if x[3] == s) for s in rank}

    task_rows = []
    trace_blocks = []
    attention = []
    for i, t, rs, state in ordered:
        tid = t["id"]
        n = len(rs) or 1
        anchor = f"trace-{i}"
        tags = "".join(f'<span class="tag">{escape(x)}</span>' for x in t.get("tags", []))
        why = first_failure(run, tid)
        reason = f'<div class="reason">{_icon("alert")}<span>{escape(why)}</span></div>' if why else ""
        turns = sum(r.trace.turns for r in rs) / n
        latency = sum(r.trace.latency_ms for r in rs) / n
        tcost = sum(r.cost_usd for r in rs)
        task_rows.append(
            f'<tr data-state="{state}"><td class="st">{_state_pill(state)}</td>'
            f'<td class="task"><a class="name" href="#{anchor}" data-open="{anchor}">{escape(tid)}</a>'
            f"<div>{tags}</div>{reason}</td>"
            f'<td data-label="Trials" class="trials">{_dots(rs)}</td>'
            f'<td class="num" data-label="Turns">{turns:.1f}</td>'
            f'<td class="num" data-label="Latency">{_ms(latency)}</td>'
            f'<td class="num" data-label="Cost">{_usd(tcost)}</td></tr>'
        )
        if state != "pass":
            attention.append(
                f'<li>{_state_pill(state)}<a href="#{anchor}" data-open="{anchor}">{escape(tid)}</a>'
                f'<span class="why">{escape(why)}</span></li>'
            )
        system = ""
        if rs and rs[0].trace.messages and rs[0].trace.messages[0].get("role") == "system":
            system = (
                f'<details class="sys"><summary>{_icon("chev", "i chev")}System prompt</summary>'
                f'<p>{escape(str(rs[0].trace.messages[0].get("content", "")))}</p></details>'
            )
        all_pass = state == "pass"
        trials = "".join(
            _trial_html(r, t.get("prompt", ""), open_=(not r.passed) or (all_pass and j == 0))
            for j, r in enumerate(rs)
        )
        trace_blocks.append(
            f'<details class="task" id="{anchor}"><summary>{_icon("chev", "i chev")}'
            f'{_state_pill(state)}<span class="name">{escape(tid)}</span><span>{tags}</span>'
            f'<span class="right">{sum(r.passed for r in rs)}/{len(rs)} trials passed</span></summary>'
            f'<div class="task-body">{system}{trials}</div></details>'
        )

    n_bad = counts["fail"] + counts["flaky"]
    if not info:
        callout = (
            f'<div class="callout info">{_icon("info")}<div><div class="t">No results in this run</div>'
            '<div class="d">Run a suite with <code>agent-eval run suite.yaml</code> to fill this report.'
            "</div></div></div>"
        )
    elif n_bad:
        detail = []
        if counts["fail"]:
            detail.append(f"{counts['fail']} fail every trial")
        if counts["flaky"]:
            detail.append(f"{counts['flaky']} flaky")
        callout = (
            f'<div class="callout bad" role="status">{_icon("alert")}<div>'
            f'<div class="t">{n_bad} task{"s" if n_bad != 1 else ""} failing</div>'
            f'<div class="d">{" · ".join(detail)}. Open one to see the trace and grader results.</div>'
            f'<ul>{"".join(attention)}</ul></div></div>'
        )
    else:
        callout = (
            f'<div class="callout good" role="status">{_icon("ok")}<div>'
            f'<div class="t">All {len(info)} tasks passed every trial</div></div></div>'
        )

    tag_rows = "".join(
        f'<div class="tagrow"><span><span class="tag">{escape(tag)}</span></span>'
        f'<div class="meter" role="img" aria-label="{escape(tag)}: {_pct(v["pass_rate"])}">'
        f'<i style="width:{v["pass_rate"] * 100:.1f}%"></i></div>'
        f'<span class="pct">{_pct(v["pass_rate"])}</span><span class="runs">{v["runs"]} runs</span></div>'
        for tag, v in m.get("per_tag", {}).items()
    )
    tags_section = (
        f'<section><div class="sec-head"><h2>Pass rate by tag</h2></div>'
        f'<div class="card tags-list">{tag_rows}</div></section>'
        if tag_rows
        else ""
    )

    notes = "".join(f"<div>{escape(n)}</div>" for n in run.notes)
    notes_html = f'<div class="notes">{_icon("info")}<div>{notes}</div></div>' if notes else ""

    def fbtn(key: str, label: str, n: int, on: bool = False) -> str:
        return (
            f'<button type="button" data-filter="{key}" aria-pressed="{"true" if on else "false"}">'
            f'{label}<span class="n">{n}</span></button>'
        )

    filters = (
        fbtn("all", "All", len(info), True)
        + fbtn("failing", "Failing", n_bad)
        + fbtn("flaky", "Flaky", counts["flaky"])
        + fbtn("pass", "Passing", counts["pass"])
    )
    created = escape(run.created_at.replace("T", " ")[:19]) if run.created_at else ""
    body = f"""
<header>{_brand()}
<h1>{escape(run.suite)}</h1>
<p class="meta"><span>Agent <b>{escape(run.agent)}</b></span><span>Model <code>{escape(run.model)}</code></span>
<span>Run <code>{escape(run.run_id)}</code></span><span>{created}</span></p></header>
<div class="verdict">{''.join(tiles)}</div>
<div class="card strip" aria-label="More metrics">{strip}</div>
{callout}
{notes_html}
<section aria-labelledby="h-tasks"><div class="sec-head"><h2 id="h-tasks">Tasks<span class="count">{len(info)}</span></h2></div>
<div class="toolbar"><div class="seg" role="group" aria-label="Filter tasks by status">{filters}</div>
<label class="search">{_icon("search")}<span class="sr">Search tasks</span>
<input id="q" type="search" placeholder="Search tasks, tags, reasons" autocomplete="off"></label></div>
<p class="sr" id="shown" aria-live="polite"></p>
<div class="card tbl"><table id="tasks"><thead><tr><th>Status</th><th>Task</th><th>Trials</th>
<th class="num">Turns</th><th class="num">Latency</th><th class="num">Cost</th></tr></thead>
<tbody>{''.join(task_rows)}<tr id="empty" class="empty hide"><td colspan="6">No tasks match.
<button type="button" class="btn ghost" id="clear">Clear filters</button></td></tr></tbody></table></div></section>
{tags_section}
<section aria-labelledby="h-traces"><div class="sec-head"><h2 id="h-traces">Traces</h2>
<div class="noprint"><button type="button" class="btn ghost" id="expand-all">Expand all</button>
<button type="button" class="btn ghost" id="collapse-all">Collapse all</button></div></div>
{''.join(trace_blocks)}</section>
"""
    return _page(f"agent-eval · {run.suite} · {run.agent}", body)


RATE_METRICS = {"pass rate", "pass@1", "consistency", "tool precision", "tool recall"}


def _fmt_metric(name: str, v: Any) -> str:
    if v is None:
        return "n/a"
    if name.startswith("cost"):
        return f"${v:.4f}"
    return _pct(v) if name in RATE_METRICS else f"{v:,.4g}"


def _fmt_delta(name: str, d: Any) -> str:
    if d is None:
        return ""
    if d == 0:
        return "0"
    if name in RATE_METRICS:
        return f"{d * 100:+.1f} pts"
    if name.startswith("cost"):
        return f"{'+' if d > 0 else '-'}${abs(d):.4f}"
    return _delta(d)


def _delta_html(text: str, verdict: str) -> str:
    if not text:
        return '<span class="delta same">n/a</span>'
    if verdict == "same":
        return (
            f'<span class="delta same">{_icon("minus")}{escape(text)}<span class="w">no change</span></span>'
        )
    icon = "up" if text.startswith("+") else "down"
    return (
        f'<span class="delta {verdict}">{_icon(icon)}{escape(text)}'
        f'<span class="w">{"better" if verdict == "better" else "worse"}</span></span>'
    )


def render_compare_html(diff: dict[str, Any]) -> str:
    a, b = diff["a"], diff["b"]
    regs, imps = diff["regressions"], diff["improvements"]

    mrows = "".join(
        f"<tr><td>{escape(r['metric'])}</td><td class=\"num\">{_fmt_metric(r['metric'], r['a'])}</td>"
        f"<td class=\"num\">{_fmt_metric(r['metric'], r['b'])}</td>"
        f"<td class=\"num\">{_delta_html(_fmt_delta(r['metric'], r['delta']), r['verdict'])}</td></tr>"
        for r in diff["metrics"]
    )

    change_meta = {
        "regressed": ("f", "down", "Regressed", "worse"),
        "improved": ("p", "up", "Improved", "better"),
        "added": ("w", "info", "Added", "same"),
        "removed": ("w", "minus", "Removed", "same"),
        "unchanged": ("n", "minus", "Unchanged", "same"),
    }
    rank = {"regressed": 0, "improved": 1, "added": 2, "removed": 3, "unchanged": 4}
    tasks = sorted(enumerate(diff["tasks"]), key=lambda x: (rank[x[1]["change"]], x[0]))
    trows = []
    for _, t in tasks:
        cls, icon, word, verdict = change_meta[t["change"]]
        d = None if t["a"] is None or t["b"] is None else t["b"] - t["a"]
        dtxt = _fmt_delta("pass rate", d) if d is not None else ""
        delta = _delta_html(dtxt, verdict) if dtxt else '<span class="delta same">—</span>'
        trows.append(
            f'<tr data-state="{t["change"]}"><td class="st"><span class="pill {cls}">{_icon(icon)}{word}</span>'
            f'<span class="sr">{t["change"]}</span></td>'
            f'<td class="task"><span class="name">{escape(t["task_id"])}</span></td>'
            f'<td class="num" data-label="A">{_pct(t["a"])}</td><td class="num" data-label="B">{_pct(t["b"])}</td>'
            f'<td class="num" data-label="Change">{delta}</td></tr>'
        )

    def chips(ids: list[str]) -> str:
        return "".join(f"<li><code>{escape(x)}</code></li>" for x in ids)

    callouts = []
    if regs:
        callouts.append(
            f'<div class="callout bad" role="status">{_icon("down")}<div>'
            f'<div class="t">{len(regs)} task{"s" if len(regs) != 1 else ""} regressed</div>'
            f'<div class="d">Pass rate dropped from A to B.</div><ul class="inline">{chips(regs)}</ul></div></div>'
        )
    if imps:
        callouts.append(
            f'<div class="callout good">{_icon("up")}<div>'
            f'<div class="t">{len(imps)} task{"s" if len(imps) != 1 else ""} improved</div>'
            f'<div class="d">Pass rate rose from A to B.</div><ul class="inline">{chips(imps)}</ul></div></div>'
        )
    if not regs and not imps:
        callouts.append(
            f'<div class="callout info" role="status">{_icon("minus")}<div>'
            '<div class="t">No per-task pass-rate changes</div></div></div>'
        )
    notes = ""
    if not diff["same_suite"]:
        notes = (
            f'<div class="notes">{_icon("info")}<div>Comparing different suites '
            f'(<code>{escape(a["suite"])}</code> vs <code>{escape(b["suite"])}</code>).</div></div>'
        )

    def run_tile(label: str, r: dict[str, Any]) -> str:
        return (
            f'<div class="card tile"><div class="k">{label}</div><div class="v mono">{escape(r["run_id"])}</div>'
            f'<div class="h">{escape(r["agent"])} · <code>{escape(r["model"])}</code></div></div>'
        )

    counts = {c: sum(1 for t in diff["tasks"] if t["change"] == c) for c in rank}

    def fbtn(key: str, label: str, n: int, on: bool = False) -> str:
        return (
            f'<button type="button" data-filter="{key}" aria-pressed="{"true" if on else "false"}">'
            f'{label}<span class="n">{n}</span></button>'
        )

    filters = (
        fbtn("all", "All", len(diff["tasks"]), True)
        + fbtn("regressed", "Regressed", counts["regressed"])
        + fbtn("improved", "Improved", counts["improved"])
        + fbtn("unchanged", "Unchanged", counts["unchanged"])
    )
    body = f"""
<header>{_brand()}<h1>Run comparison</h1>
<p class="meta"><span>Suite <b>{escape(b["suite"])}</b></span><span>A is the baseline, B the candidate</span></p></header>
<div class="runs-ab">{run_tile("A · baseline", a)}<div class="arrow">{_icon("arrow")}</div>{run_tile("B · candidate", b)}</div>
<div class="callouts">{''.join(callouts)}</div>{notes}
<section aria-labelledby="h-tasks"><div class="sec-head"><h2 id="h-tasks">Tasks<span class="count">{len(diff["tasks"])}</span></h2></div>
<div class="toolbar"><div class="seg" role="group" aria-label="Filter tasks by change">{filters}</div>
<label class="search">{_icon("search")}<span class="sr">Search tasks</span>
<input id="q" type="search" placeholder="Search tasks" autocomplete="off"></label></div>
<p class="sr" id="shown" aria-live="polite"></p>
<div class="card tbl mid"><table id="tasks"><thead><tr><th>Change</th><th>Task</th><th class="num">A pass rate</th>
<th class="num">B pass rate</th><th class="num">Delta</th></tr></thead><tbody>{''.join(trows)}
<tr id="empty" class="empty hide"><td colspan="5">No tasks match.
<button type="button" class="btn ghost" id="clear">Clear filters</button></td></tr></tbody></table></div></section>
<section aria-labelledby="h-metrics"><div class="sec-head"><h2 id="h-metrics">Metrics</h2></div>
<div class="card tbl mid"><table><thead><tr><th>Metric</th><th class="num">A</th><th class="num">B</th>
<th class="num">Delta</th></tr></thead><tbody>{mrows}</tbody></table></div></section>
"""
    return _page("agent-eval · compare", body)
