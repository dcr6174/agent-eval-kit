# agent-eval-kit

Measure a tool-using agent against a repeatable suite. After installation, run `agent-eval run suites/demo.yaml --agent mock --trials 3 --out runs/ --name demo-mock --prices pricing.example.yaml --fail-under 0.7 --quiet`. Open `runs/demo-mock/summary.md` to see 26 passes across 33 trials, including deliberately failing examples.

Use a fraction from 0 to 1 for `--fail-under`. Invalid thresholds exit with code 2 before the suite loads. A valid threshold above the measured pass rate returns 1.

A small, provider-agnostic harness for evaluating **tool-using LLM agents**. Describe tasks in YAML, back the tools with deterministic Python functions, grade each run with pure, tested graders, and get a single-file HTML report with every trace one click away.

Reports contain prompts, tool calls, arguments and responses. Use synthetic examples for CI and check traces for sensitive content before sharing.

The whole loop runs **offline by default**. The scripted mock agent, demo tools and graders need no API key or network, so you can try the harness, write suites and run CI for free. Real model adapters are thin, optional extras.

![Python](https://img.shields.io/badge/Python-3.10%2B-276749) ![License](https://img.shields.io/badge/license-MIT-276749)
[![CI](https://github.com/dcr6174/agent-eval-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/dcr6174/agent-eval-kit/actions/workflows/ci.yml)

![The HTML report: pass rate with pass@k and pass^k, cost and latency tiles, a callout for the three failing tasks, and the task table with failing tasks first](docs/report.png)

## What it does

1. Loads a **task suite** (YAML or JSONL): prompt, the tools the agent may use (name + JSON-schema params), expected calls, and graders.
2. Runs an **agent** through each task: executes its tool calls against your registered Python tools, validates the arguments, feeds results or errors back, and enforces `max_turns` and a timeout.
3. Records a **full trace**: messages, tool calls with args/results/errors, tokens and latency per step.
4. **Grades** the final answer and the tool-use behaviour: exact/regex/contains, numeric tolerance, JSON schema, "called this tool with these args", tool order, forbidden tools, call budgets, and an optional LLM judge.
5. Repeats with `--trials N` and reports **pass@k, pass^k and consistency**, plus tool-call precision/recall, turns, latency p50/p95, tokens and estimated cost.
6. Writes `results.json`, a **self-contained HTML report** (inline CSS/JS, no CDN) and a **Markdown summary** for PR comments. `agent-eval compare` diffs two runs.

![An expanded trace: a flaky task where one trial summed a cancelled order, shown as a user, assistant and tool-call timeline with grader results](docs/report-trace.png)

## Why these choices

**Deterministic tools, not live APIs.** If the weather tool hits a real API, a failing eval tells you nothing about the agent. Tools here are plain Python functions over fixed data, so a change in score means the agent changed.

**Grade behaviour, not just the answer.** A correct number reached by guessing is a latent bug. `tool_called`, `tool_sequence`, `forbidden_tool` and `max_tool_calls` check *how* the agent got there; tool-call precision/recall summarises it across the suite.

**Trials and pass^k.** Agents are stochastic. pass@k ("did any of k tries work") flatters; pass^k ("did all k work") is what a user who asks twice experiences. Both are computed with unbiased estimators from your N trials, alongside the share of tasks whose trials all agree.

**A provider-neutral message format.** The run loop owns the conversation; adapters only translate one request/response. Adding a provider is one small class. Blocks a provider needs echoed back verbatim (for example thinking blocks) ride along opaquely.

**No price claims.** Costs come from a YAML price table you maintain. The shipped `pricing.example.yaml` holds clearly labelled placeholder numbers.

**One HTML file.** Reports are attachable to a CI run, emailable, and open offline years later. No CDN, no build step.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[rich]"        # core needs only PyYAML; rich gives nicer terminal tables

agent-eval run suites/demo.yaml --agent mock --trials 3 --out runs/ --prices pricing.example.yaml
```

Expected output (abridged):

```text
status  task                    trials  passed  first failure
FAIL    calc-budget             ○○○        0/3  max_tool_calls: 2 calls > max 1
FAIL    weather-fahrenheit      ○○○        0/3  numeric: expected 26.6 ± 0.1, got -3
FLAKY   order-customer-total    ○●●        2/3  numeric: expected 94.4 ± 0.005, got 109.4
PASS    calc-basic              ●●●        3/3
...
pass_rate=0.79  pass@3=0.82  pass^3=0.73  tool_p/r=0.9231/0.9231  avg_turns=2.18  p50=1366ms  cost=$0.0173
results: runs/demo-mock-<timestamp>/results.json
report:  runs/demo-mock-<timestamp>/report.html
summary: runs/demo-mock-<timestamp>/summary.md
```

The mock agent passes most of the 11 demo tasks and fails three on purpose: it blows a one-call budget, forgets a unit conversion, and is flaky on a multi-step sum. Open `report.html` in any browser.

Compare two runs (exit code 1 on regressions with `--fail-on-regression`):

```bash
agent-eval compare runs/A/results.json runs/B/results.json --out runs/compare
```

![The comparison page: regressions and improvements first, with labelled deltas](docs/compare.png)

Other commands: `agent-eval validate suites/demo.yaml` checks a suite without running it; `agent-eval report results.json` re-renders the HTML/Markdown.

## Writing a suite

```yaml
name: support-bot
tools_module: my_tools.py          # dotted module path or a .py file next to the suite
system_prompt: You are a support agent. Never delete data.
defaults: {max_turns: 6, timeout_s: 60}

tools:
  - name: get_order
    description: Look up one order by id.
    parameters:
      type: object
      properties: {order_id: {type: string}}
      required: [order_id]

tasks:
  - id: order-status
    prompt: What's the status of order A1002?
    tags: [orders]
    tools: [get_order]                       # default: every suite tool
    expected_calls:                          # feeds tool precision/recall
      - {tool: get_order, args: {order_id: A1002}}
    graders:
      - {type: contains, expected: shipped}
      - {type: tool_called, tool: get_order, args: {order_id: A1002}}
```

```python
# my_tools.py
from agent_eval.tools import tool

ORDERS = {"A1002": {"status": "shipped"}}

@tool("get_order")
def get_order(order_id: str) -> dict:
    return ORDERS[order_id]          # exceptions are returned to the agent as tool errors
```

Arguments are validated against each tool's schema before your function runs; invalid calls go back to the agent as errors, just like a real API would respond. `expected_calls: []` means "no tool calls expected" (any call counts against precision); leaving it out excludes the task from precision/recall.

JSONL suites put one task per line, with an optional first line `{"suite": {"name": ..., "tools_module": ...}}`.

## Graders

| type | passes when | key options |
|---|---|---|
| `exact` | final answer equals `expected` | `case_sensitive` |
| `contains` / `not_contains` | answer contains (all of / none of) `expected` | `any`, `case_sensitive` |
| `regex` | `pattern` matches the answer | `flags: i` |
| `numeric` | a number in the answer is within tolerance | `tolerance`, `rel_tolerance`, `pick: last\|first\|any` |
| `json_schema` | answer parses as JSON and matches `schema` | `expected` (subset of values) |
| `tool_called` | `tool` was called with args containing `args` | `min_times` |
| `tool_sequence` | tools appear in `sequence` | `ordered` (default true: in-order subsequence) |
| `forbidden_tool` | none of `tool` (name or list) was called | |
| `max_tool_calls` | total calls ≤ `max` | |
| `llm_judge` | a judge model says the answer meets `rubric` | off unless `--judge` is set |

A trial passes only if the agent finished (not `max_turns`, `timeout` or `error`) and every counted grader passes. Skipped graders (an `llm_judge` without `--judge`) are shown but not counted. Add `name:` to any grader to label it in reports.

## Agent adapters

| `--agent` | class | needs |
|---|---|---|
| `mock` | `MockAgent` | nothing: scripted from the suite's `mock_script` YAML |
| `anthropic` | `AnthropicAgent` | `pip install -e ".[anthropic]"`, `ANTHROPIC_API_KEY`; `--model` (default `claude-sonnet-5-5`) |
| `openai` | `OpenAICompatibleAgent` | `pip install -e ".[openai]"`; `--base-url` for local servers, `OPENAI_API_KEY` if required |

```bash
# Anthropic
export ANTHROPIC_API_KEY=...
agent-eval run suites/demo.yaml --agent anthropic --trials 3

# A local model through Ollama (or vLLM, LM Studio, ...)
agent-eval run suites/demo.yaml --agent openai --base-url http://localhost:11434/v1 --model llama3.1

# Turn on the LLM judge for llm_judge graders
agent-eval run suites/demo.yaml --agent anthropic --judge anthropic
```

The Anthropic adapter enables the server-side refusal fallback by default (construct `AnthropicAgent(refusal_fallback=False)` to measure raw refusals). Your own adapter only needs `name`, `model`, `reset(task, trial)` and `step(messages, tools) -> AgentTurn`; see `src/agent_eval/agents/base.py`.

The mock agent's script uses Python format strings over earlier tool results (`{r0[status]}`), and `flaky: 0.4` with `alt_steps` to take an alternate path on some trials, seeded per task and trial. Its latencies are simulated and token counts estimated; the report says so.

## Cost estimates

```bash
cp pricing.example.yaml pricing.yaml   # picked up automatically; or pass --prices
```

```yaml
currency: USD
models:
  your-model-id: {input_per_mtok: 0.00, output_per_mtok: 0.00}   # fill in published prices
default: {input_per_mtok: 0.00, output_per_mtok: 0.00}           # optional fallback
```

Prices are per million tokens. Model ids match exactly or by longest prefix. A model with no price shows cost 0 and a note in the report.

## Using it in CI

The repo's own [workflow](.github/workflows/ci.yml) runs the demo suite with the mock agent on every push. To gate a project of your own on a real model:

```yaml
# .github/workflows/agent-eval.yml
name: agent-eval
on: [pull_request]
jobs:
  eval:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install "agent-eval-kit[anthropic] @ git+https://github.com/dcr6174/agent-eval-kit"
      - name: Run the suite
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: agent-eval run evals/suite.yaml --agent anthropic --trials 3 --name pr --out runs/ --fail-under 0.85
      - name: Post the summary on the PR
        if: always()
        env:
          GH_TOKEN: ${{ github.token }}
        run: gh pr comment ${{ github.event.pull_request.number }} --body-file runs/pr/summary.md
      - uses: actions/upload-artifact@v4
        if: always()
        with: {name: agent-eval-report, path: runs/pr/}
```

To fail only on regressions against a stored baseline, keep a `baseline.json` in the repo and add `agent-eval compare baseline.json runs/pr/results.json --fail-on-regression`.

## Project layout

```text
src/agent_eval/
  suite.py           YAML/JSONL loading and validation
  tools.py           @tool registry, argument validation, error capture
  demo_tools.py      calculator, unit converter, orders DB, weather stub
  schema.py          small in-tree JSON-Schema validator (no extra dependency)
  agents/            Agent protocol, MockAgent, AnthropicAgent, OpenAICompatibleAgent
  runner.py          the run loop: tool execution, max_turns, timeout, traces
  graders.py         pure graders + optional LLM judge
  metrics.py         pass rates, pass@k / pass^k, consistency, tool P/R, latency, cost
  pricing.py         price table loading and cost estimation
  compare.py         run-to-run diff
  report_html.py     single-file HTML report and comparison page
  report_md.py       Markdown summaries for PR comments
  cli.py             agent-eval run | compare | report | validate
suites/              demo.yaml and its mock script
pricing.example.yaml placeholder price table
tests/               Real adapters are tested only against mocked HTTP
```

## Testing

```bash
pip install -e ".[dev]"
pytest -q
ruff check src tests && black --check src tests && mypy src/agent_eval
```

The adapter tests drive the real `anthropic` and `openai` SDK clients through a mocked HTTP transport, so they check the wire format without network access or API keys.

## License

MIT - see [LICENSE](LICENSE).
