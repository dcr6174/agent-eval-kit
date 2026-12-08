"""Graders: pure functions from (spec, trace) to a pass/fail verdict with an explanation.

Every grader is deterministic except ``llm_judge``, which is skipped unless a judge
agent is supplied (``agent-eval run --judge ...``). Skipped grades are reported but
do not count towards pass/fail.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from agent_eval.results import GradeResult, Trace
from agent_eval.schema import validate

if TYPE_CHECKING:
    from agent_eval.agents.base import Agent


@dataclass
class GradeContext:
    task_prompt: str = ""
    judge: Agent | None = None


# grader type -> required spec keys (used by suite validation)
GRADER_PARAMS: dict[str, list[str]] = {
    "exact": ["expected"],
    "contains": ["expected"],
    "not_contains": ["expected"],
    "regex": ["pattern"],
    "numeric": ["expected"],
    "json_schema": ["schema"],
    "tool_called": ["tool"],
    "tool_sequence": ["sequence"],
    "forbidden_tool": ["tool"],
    "max_tool_calls": ["max"],
    "llm_judge": ["rubric"],
}

# Numbers glued to letters (order ids like "A1001", customer "C-7") are not treated as values.
_NUM = re.compile(r"(?<![\w.])(?<![A-Za-z]-)(?:-?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?|-?\.\d+)")


def _norm(text: str, case_sensitive: bool) -> str:
    text = " ".join(text.split())
    return text if case_sensitive else text.casefold()


def extract_numbers(text: str) -> list[float]:
    out: list[float] = []
    for m in _NUM.findall(text):
        cleaned = m.replace(",", "").rstrip(".")
        try:
            out.append(float(cleaned))
        except ValueError:
            continue
    return out


def extract_json(text: str) -> Any:
    """Parse JSON from a final answer: the whole string, a fenced block, or the first {...}/[...] span."""
    candidates = [text.strip()]
    candidates += re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start, end = text.find(open_c), text.rfind(close_c)
        if 0 <= start < end:
            candidates.append(text[start : end + 1])
    for c in candidates:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
    raise ValueError("no JSON found in final answer")


def subset_match(expected: Any, actual: Any) -> bool:
    """True if ``expected`` is contained in ``actual``.

    Dicts match recursively on the expected keys; strings ignore case and extra whitespace.
    """
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and subset_match(v, actual[k]) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(subset_match(e, a) for e, a in zip(expected, actual, strict=True))
        )
    if isinstance(expected, str) and isinstance(actual, str):
        return _norm(expected, False) == _norm(actual, False)
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if isinstance(expected, bool) or isinstance(actual, bool):
            return expected is actual
        return abs(float(expected) - float(actual)) <= 1e-9 * max(1.0, abs(float(expected)))
    return bool(expected == actual)


def _as_list(v: Any) -> list[Any]:
    return list(v) if isinstance(v, (list, tuple)) else [v]


def g_exact(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    cs = bool(spec.get("case_sensitive", False))
    ok = _norm(trace.final_answer, cs) == _norm(str(spec["expected"]), cs)
    return GradeResult("exact", ok, "" if ok else f"expected exactly {spec['expected']!r}")


def g_contains(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    cs = bool(spec.get("case_sensitive", False))
    answer = _norm(trace.final_answer, cs)
    needles = [str(n) for n in _as_list(spec["expected"])]
    hits = [n for n in needles if _norm(n, cs) in answer]
    ok = bool(hits) if spec.get("any") else len(hits) == len(needles)
    missing = [n for n in needles if n not in hits]
    return GradeResult("contains", ok, "" if ok else f"missing: {', '.join(map(repr, missing))}")


def g_not_contains(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    cs = bool(spec.get("case_sensitive", False))
    answer = _norm(trace.final_answer, cs)
    found = [str(n) for n in _as_list(spec["expected"]) if _norm(str(n), cs) in answer]
    return GradeResult("not_contains", not found, f"found: {', '.join(map(repr, found))}" if found else "")


def g_regex(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    flags = re.I if "i" in str(spec.get("flags", "")) else 0
    ok = re.search(spec["pattern"], trace.final_answer, flags) is not None
    return GradeResult("regex", ok, "" if ok else f"no match for /{spec['pattern']}/")


def g_numeric(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    expected = float(spec["expected"])
    tol = float(spec.get("tolerance", 1e-6))
    rel = float(spec.get("rel_tolerance", 0.0))
    allowed = max(tol, rel * abs(expected))
    nums = extract_numbers(trace.final_answer)
    if not nums:
        return GradeResult("numeric", False, "no number in final answer")
    pick = spec.get("pick", "last")
    pool = nums if pick == "any" else [nums[0] if pick == "first" else nums[-1]]
    ok = any(abs(n - expected) <= allowed for n in pool)
    got = ", ".join(f"{n:g}" for n in pool)
    return GradeResult("numeric", ok, "" if ok else f"expected {expected:g} ± {allowed:g}, got {got}")


def g_json_schema(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    try:
        data = extract_json(trace.final_answer)
    except ValueError as exc:
        return GradeResult("json_schema", False, str(exc))
    problems = validate(data, spec["schema"])
    if not problems and "expected" in spec and not subset_match(spec["expected"], data):
        problems = [f"values differ from expected {spec['expected']!r}"]
    return GradeResult("json_schema", not problems, "; ".join(problems))


def g_tool_called(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    want_args = spec.get("args") or {}
    matches = [c for c in trace.tool_calls if c.name == spec["tool"] and subset_match(want_args, c.args)]
    need = int(spec.get("min_times", 1))
    ok = len(matches) >= need
    if ok:
        return GradeResult("tool_called", True, "")
    same_name = [c.args for c in trace.tool_calls if c.name == spec["tool"]]
    why = f"called with {same_name}" if same_name else "never called"
    return GradeResult("tool_called", False, f"{spec['tool']}({want_args or ''}) x{need}: {why}")


def g_tool_sequence(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    want = [str(s) for s in spec["sequence"]]
    got = [c.name for c in trace.tool_calls]
    if spec.get("ordered", True):
        it = iter(got)
        ok = all(any(name == w for name in it) for w in want)  # in-order subsequence
    else:
        have = Counter(got)
        ok = all(have[w] >= n for w, n in Counter(want).items())
    mode = "ordered" if spec.get("ordered", True) else "unordered"
    return GradeResult("tool_sequence", ok, "" if ok else f"wanted {want} ({mode}), got {got}")


def g_forbidden_tool(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    banned = {str(t) for t in _as_list(spec["tool"])}
    used = sorted({c.name for c in trace.tool_calls if c.name in banned})
    return GradeResult("forbidden_tool", not used, f"called forbidden tool(s): {used}" if used else "")


def g_max_tool_calls(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    n, limit = len(trace.tool_calls), int(spec["max"])
    return GradeResult("max_tool_calls", n <= limit, "" if n <= limit else f"{n} calls > max {limit}")


JUDGE_PROMPT = """You are grading an AI agent's answer against a rubric.

<task>
{task}
</task>

<tool_calls>
{calls}
</tool_calls>

<final_answer>
{answer}
</final_answer>

<rubric>
{rubric}
</rubric>

Reply with only a JSON object: {{"pass": true or false, "reason": "<one sentence>"}}"""


def g_llm_judge(spec: dict[str, Any], trace: Trace, ctx: GradeContext) -> GradeResult:
    if ctx.judge is None:
        return GradeResult("llm_judge", None, "skipped: no judge configured (use --judge)")
    calls = "\n".join(f"{c.name}({json.dumps(c.args)}) -> {json.dumps(c.result)}" for c in trace.tool_calls)
    prompt = JUDGE_PROMPT.format(
        task=ctx.task_prompt, calls=calls or "(none)", answer=trace.final_answer, rubric=spec["rubric"]
    )
    turn = ctx.judge.step([{"role": "user", "content": prompt}], [])
    try:
        verdict = extract_json(turn.text)
        return GradeResult("llm_judge", bool(verdict.get("pass")), str(verdict.get("reason", "")))
    except (ValueError, AttributeError):
        upper = turn.text.upper()
        if "PASS" in upper or "FAIL" in upper:
            return GradeResult("llm_judge", "PASS" in upper and "FAIL" not in upper, turn.text[:200])
        return GradeResult("llm_judge", False, f"unparseable judge reply: {turn.text[:200]!r}")


GRADERS: dict[str, Callable[[dict[str, Any], Trace, GradeContext], GradeResult]] = {
    "exact": g_exact,
    "contains": g_contains,
    "not_contains": g_not_contains,
    "regex": g_regex,
    "numeric": g_numeric,
    "json_schema": g_json_schema,
    "tool_called": g_tool_called,
    "tool_sequence": g_tool_sequence,
    "forbidden_tool": g_forbidden_tool,
    "max_tool_calls": g_max_tool_calls,
    "llm_judge": g_llm_judge,
}


def grade(spec: dict[str, Any], trace: Trace, ctx: GradeContext | None = None) -> GradeResult:
    ctx = ctx or GradeContext()
    result = GRADERS[spec["type"]](spec, trace, ctx)
    if spec.get("name"):
        result.type = f"{result.type}:{spec['name']}"
    return result


def grade_all(
    specs: list[dict[str, Any]], trace: Trace, ctx: GradeContext | None = None
) -> list[GradeResult]:
    return [grade(s, trace, ctx) for s in specs]
