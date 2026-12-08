"""Self-contained HTML reports: one file, inline CSS and JS, no network requests."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from agent_eval.report_md import first_failure
from agent_eval.results import RunResult, TaskResult

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d2327;--muted:#5f6b73;--line:#e3e5e8;--pass:#276749;--pass-bg:#e6f2ea;
--fail:#b42318;--fail-bg:#fbe9e7;--warn:#9a6700;--warn-bg:#fff4d6;--accent:#2b5c8a;--mono:ui-monospace,SFMono-Regular,
Menlo,Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,
"Segoe UI",Roboto,sans-serif}main{max-width:1180px;margin:0 auto;padding:28px 24px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:32px 0 10px}.sub{color:var(--muted);margin:0}
.sub code{font-family:var(--mono);font-size:12.5px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px;margin-top:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .k{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.card .v{font-size:22px;font-weight:650;margin-top:2px;font-variant-numeric:tabular-nums}
.card .h{color:var(--muted);font-size:12px}
.card.hero{border-color:var(--pass);background:linear-gradient(180deg,var(--pass-bg),var(--card) 70%)}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;
overflow:hidden}th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600;background:#fafbfb}tr:last-child td{border-bottom:0}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.bar{height:8px;border-radius:4px;background:var(--fail-bg);min-width:90px;overflow:hidden}
.bar>i{display:block;height:100%;background:var(--pass)}
.dot{display:inline-block;width:18px;height:18px;line-height:18px;text-align:center;border-radius:5px;
margin-right:3px;font-size:11px;font-weight:700;color:#fff}.dot.p{background:var(--pass)}.dot.f{background:var(--fail)}
.tag{display:inline-block;padding:0 7px;border-radius:999px;background:#eef1f4;color:var(--muted);font-size:12px;
margin:0 4px 2px 0}.why{color:var(--fail);font-size:12.5px}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:600}
.pill.p{background:var(--pass-bg);color:var(--pass)}.pill.f{background:var(--fail-bg);color:var(--fail)}
.pill.w{background:var(--warn-bg);color:var(--warn)}.pill.n{background:#eef1f4;color:var(--muted)}
.toolbar{display:flex;gap:8px;align-items:center;margin:0 0 10px;flex-wrap:wrap}
.toolbar button{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:5px 11px;cursor:pointer;
font:inherit;color:var(--ink)}.toolbar button.on{border-color:var(--accent);color:var(--accent);font-weight:600}
.toolbar input{border:1px solid var(--line);border-radius:8px;padding:5px 10px;font:inherit;min-width:220px}
.toolbar .sp{flex:1}a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
details.task{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:8px}
details.task>summary{padding:10px 14px;cursor:pointer;font-weight:600;list-style:none;display:flex;gap:10px;
align-items:center}details.task>summary::-webkit-details-marker{display:none}
details.task>summary:before{content:"\\25B8";color:var(--muted);transition:transform .15s}
details.task[open]>summary:before{transform:rotate(90deg)}
.trial{border-top:1px solid var(--line);padding:12px 16px}.trial h4{margin:0 0 8px;font-size:13px}
.prompt{background:#f3f5f7;border-radius:8px;padding:8px 12px;margin:0 0 10px;white-space:pre-wrap}
.step{border-left:3px solid var(--line);padding:2px 0 2px 12px;margin:8px 0}
.step .meta{color:var(--muted);font-size:12px;font-family:var(--mono)}
.call{font-family:var(--mono);font-size:12.5px;background:#f6f8fa;border:1px solid var(--line);border-radius:8px;
padding:8px 10px;margin:6px 0;white-space:pre-wrap;word-break:break-word;max-height:240px;overflow:auto}.call .err{color:var(--fail)}
.call b{color:var(--accent)}.final{border-left-color:var(--pass)}.final.bad{border-left-color:var(--fail)}
ul.grades{margin:8px 0 0;padding:0;list-style:none}ul.grades li{margin:2px 0;font-size:13px}
.notes{color:var(--muted);font-size:12.5px;margin-top:14px}.hide{display:none!important}
.delta.better{color:var(--pass);font-weight:600}.delta.worse{color:var(--fail);font-weight:600}
footer{color:var(--muted);font-size:12px;margin-top:40px}
"""

JS = """
(function(){
  var rows=[].slice.call(document.querySelectorAll('#tasks tbody tr'));
  var buttons=[].slice.call(document.querySelectorAll('[data-filter]'));
  var search=document.getElementById('q');var mode='all';
  function apply(){
    var q=(search&&search.value||'').toLowerCase();
    rows.forEach(function(r){
      var st=r.getAttribute('data-state');
      var okMode=mode==='all'||st===mode||(mode==='failing'&&(st==='fail'||st==='flaky'));
      var okQ=!q||r.textContent.toLowerCase().indexOf(q)>=0;
      r.classList.toggle('hide',!(okMode&&okQ));
    });
  }
  buttons.forEach(function(b){b.addEventListener('click',function(){
    mode=b.getAttribute('data-filter');buttons.forEach(function(x){x.classList.toggle('on',x===b);});apply();});});
  if(search){search.addEventListener('input',apply);}
  function setAll(open){[].slice.call(document.querySelectorAll('details.task')).forEach(function(d){d.open=open;});}
  var ex=document.getElementById('expand-all');var co=document.getElementById('collapse-all');
  if(ex){ex.addEventListener('click',function(){setAll(true);});}
  if(co){co.addEventListener('click',function(){setAll(false);});}
  [].slice.call(document.querySelectorAll('a[data-open]')).forEach(function(a){
    a.addEventListener('click',function(){var d=document.getElementById(a.getAttribute('data-open'));if(d){d.open=true;}});
  });
})();
"""


def _pct(v: Any) -> str:
    return "n/a" if v is None else f"{float(v) * 100:.1f}%"


def _delta(v: Any) -> str:
    if v is None:
        return ""
    return "0" if v == 0 else f"{v:+.4g}"


def _j(value: Any) -> str:
    return escape(json.dumps(value, ensure_ascii=False, default=str))


def _card(k: str, v: str, hint: str = "", hero: bool = False) -> str:
    cls = "card hero" if hero else "card"
    h = f'<div class="h">{escape(hint)}</div>' if hint else ""
    return f'<div class="{cls}"><div class="k">{escape(k)}</div><div class="v">{escape(v)}</div>{h}</div>'


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>{body}"
        "<footer>Generated by agent-eval-kit. Self-contained: no external requests.</footer>"
        f"</main><script>{JS}</script></body></html>\n"
    )


def _trial_html(r: TaskResult) -> str:
    t = r.trace
    parts = [f'<div class="trial"><h4>Trial {r.trial + 1} ']
    parts.append('<span class="pill p">pass</span>' if r.passed else '<span class="pill f">fail</span>')
    if t.status != "completed":
        parts.append(f' <span class="pill w">{escape(t.status)}</span>')
    parts.append(
        f' <span class="meta" style="color:var(--muted);font-weight:400;font-size:12px">'
        f"{t.turns} turns · {len(t.tool_calls)} tool calls · {t.latency_ms:,.0f} ms · "
        f"{t.input_tokens:,} in / {t.output_tokens:,} out tokens</span></h4>"
    )
    for s in t.steps:
        is_final = not s.tool_calls
        cls = "step" + (" final" if is_final else "") + (" bad" if is_final and not r.passed else "")
        parts.append(
            f'<div class="{cls}"><div class="meta">step {s.index + 1} · {s.latency_ms:,.0f} ms · '
            f"{s.input_tokens:,}/{s.output_tokens:,} tok</div>"
        )
        if s.text:
            label = "<b>final answer</b><br>" if is_final else ""
            parts.append(f'<div style="white-space:pre-wrap">{label}{escape(s.text)}</div>')
        for c in s.tool_calls:
            res = f'<span class="err">error: {escape(c.error)}</span>' if c.error else _j(c.result)
            parts.append(
                f'<div class="call"><b>{escape(c.name)}</b>({escape(json.dumps(c.args, ensure_ascii=False))})'
                f"\n&rarr; {res}</div>"
            )
        parts.append("</div>")
    if t.error:
        parts.append(f'<div class="why">{escape(t.error)}</div>')
    parts.append('<ul class="grades">')
    for g in r.grades:
        pill = {True: ("p", "pass"), False: ("f", "fail"), None: ("n", "skip")}[g.passed]
        detail = f" - {escape(g.detail)}" if g.detail else ""
        parts.append(
            f'<li><span class="pill {pill[0]}">{pill[1]}</span> <code>{escape(g.type)}</code>{detail}</li>'
        )
    parts.append("</ul></div>")
    return "".join(parts)


def render_run_html(run: RunResult) -> str:
    m = run.metrics
    k = run.trials
    lat = m["latency_ms"]
    cards = [
        _card("Pass rate", _pct(m["pass_rate"]), f"{m['passed_runs']}/{m['runs']} runs", hero=True),
        _card("pass@1", _pct(m.get("pass@1")), "expected single-try success"),
    ]
    if k > 1:
        cards += [
            _card(f"pass@{k}", _pct(m.get(f"pass@{k}")), f"any of {k} trials passes"),
            _card(f"pass^{k}", _pct(m.get(f"pass^{k}")), f"all {k} trials pass"),
            _card("Consistency", _pct(m.get("consistency")), "tasks with identical outcomes"),
        ]
    cards += [
        _card("Tool precision", _pct(m.get("tool_precision")), "calls that were expected"),
        _card("Tool recall", _pct(m.get("tool_recall")), "expected calls made"),
        _card("Avg turns", f"{m['avg_turns']:.2f}", f"{m['avg_tool_calls']:.2f} tool calls / run"),
        _card("Latency p50 / p95", f"{lat['run_p50']:,.0f} / {lat['run_p95']:,.0f}", "ms per task run"),
        _card(
            "Tokens",
            f"{m['tokens']['input'] + m['tokens']['output']:,}",
            f"{m['tokens']['input']:,} in / {m['tokens']['output']:,} out",
        ),
        _card("Est. cost", f"${m['cost_usd']['total']:.4f}", "from your price table"),
    ]

    tag_rows = "".join(
        f"<tr><td><span class=\"tag\">{escape(tag)}</span></td><td class=\"num\">{_pct(v['pass_rate'])}</td>"
        f"<td><div class=\"bar\"><i style=\"width:{v['pass_rate'] * 100:.1f}%\"></i></div></td>"
        f"<td class=\"num\">{v['runs']}</td></tr>"
        for tag, v in m.get("per_tag", {}).items()
    )

    task_rows = []
    trace_blocks = []
    for i, t in enumerate(run.tasks):
        tid = t["id"]
        rs = run.for_task(tid)
        passes = sum(r.passed for r in rs)
        state = "pass" if passes == len(rs) else ("fail" if passes == 0 else "flaky")
        dots = "".join(
            f'<span class="dot {"p" if r.passed else "f"}">{"✓" if r.passed else "✗"}</span>' for r in rs
        )
        tags = "".join(f'<span class="tag">{escape(x)}</span>' for x in t.get("tags", []))
        why = first_failure(run, tid)
        anchor = f"trace-{i}"
        pill = {"pass": "p", "fail": "f", "flaky": "w"}[state]
        task_rows.append(
            f'<tr data-state="{state}"><td><a href="#{anchor}" data-open="{anchor}">{escape(tid)}</a><br>{tags}</td>'
            f'<td>{dots}</td><td><span class="pill {pill}">{state}</span></td>'
            f'<td class="num">{passes}/{len(rs)}</td>'
            f'<td class="why">{escape(why)}</td></tr>'
        )
        trace_blocks.append(
            f'<details class="task" id="{anchor}"><summary>{escape(tid)} <span class="pill {pill}">{state}'
            f'</span></summary><div class="trial" style="border-top:0;padding-bottom:0">'
            f'<div class="prompt">{escape(t.get("prompt", ""))}</div></div>'
            + "".join(_trial_html(r) for r in rs)
            + "</details>"
        )

    notes = "".join(f"<div>{escape(n)}</div>" for n in run.notes)
    body = f"""
<h1>{escape(run.suite)} <span style="color:var(--muted);font-weight:400">· {escape(run.agent)}</span></h1>
<p class="sub">model <code>{escape(run.model)}</code> · run <code>{escape(run.run_id)}</code> ·
{escape(run.created_at)} · {m['tasks']} tasks × {k} trial(s)</p>
<div class="cards">{''.join(cards)}</div>
<div class="notes">{notes}</div>
<h2>By tag</h2>
<table><thead><tr><th>tag</th><th>pass rate</th><th style="width:40%"></th><th>runs</th></tr></thead>
<tbody>{tag_rows}</tbody></table>
<h2>Tasks</h2>
<div class="toolbar"><button class="on" data-filter="all">All</button>
<button data-filter="failing">Failing</button><button data-filter="flaky">Flaky</button>
<button data-filter="pass">Passing</button><span class="sp"></span>
<input id="q" type="search" placeholder="Filter tasks, tags, reasons" aria-label="Filter tasks"></div>
<table id="tasks"><thead><tr><th>task</th><th>trials</th><th>state</th><th>passed</th><th>first failure</th></tr>
</thead><tbody>{''.join(task_rows)}</tbody></table>
<h2>Traces</h2>
<div class="toolbar"><button id="expand-all">Expand all</button><button id="collapse-all">Collapse all</button></div>
{''.join(trace_blocks)}
"""
    return _page(f"agent-eval · {run.suite} · {run.agent}", body)


def render_compare_html(diff: dict[str, Any]) -> str:
    a, b = diff["a"], diff["b"]
    rate_metrics = {"pass rate", "pass@1", "consistency", "tool precision", "tool recall"}

    def fmt(name: str, v: Any) -> str:
        if v is None:
            return "n/a"
        if name.startswith("cost"):
            return f"${v:.4f}"
        return _pct(v) if name in rate_metrics else f"{v:,.4g}"

    mrows = "".join(
        f"<tr><td>{escape(r['metric'])}</td><td class=\"num\">{fmt(r['metric'], r['a'])}</td>"
        f"<td class=\"num\">{fmt(r['metric'], r['b'])}</td>"
        f"<td class=\"num delta {r['verdict']}\">{_delta(r['delta'])}</td></tr>"
        for r in diff["metrics"]
    )
    pill = {"regressed": "f", "improved": "p", "unchanged": "n", "added": "w", "removed": "w"}
    trows = "".join(
        f'<tr data-state="{t["change"]}"><td>{escape(t["task_id"])}</td><td class="num">{_pct(t["a"])}</td>'
        f'<td class="num">{_pct(t["b"])}</td><td><span class="pill {pill[t["change"]]}">{t["change"]}</span></td></tr>'
        for t in diff["tasks"]
    )
    cards = [
        _card("Regressions", str(len(diff["regressions"])), "tasks whose pass rate dropped"),
        _card("Improvements", str(len(diff["improvements"])), "tasks whose pass rate rose"),
    ]
    body = f"""
<h1>Run comparison</h1>
<p class="sub">A <code>{escape(a['run_id'])}</code> ({escape(a['agent'])}, <code>{escape(a['model'])}</code>)
&rarr; B <code>{escape(b['run_id'])}</code> ({escape(b['agent'])}, <code>{escape(b['model'])}</code>)</p>
<div class="cards">{''.join(cards)}</div>
<h2>Metrics</h2>
<table><thead><tr><th>metric</th><th>A</th><th>B</th><th>delta</th></tr></thead><tbody>{mrows}</tbody></table>
<h2>Tasks</h2>
<table id="tasks"><thead><tr><th>task</th><th>A pass rate</th><th>B pass rate</th><th>change</th></tr></thead>
<tbody>{trows}</tbody></table>
"""
    return _page("agent-eval · compare", body)
