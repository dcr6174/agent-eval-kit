# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed
- HTML report redesign: verdict tiles (pass rate, pass@k / pass^k, cost, p50/p95 latency),
  a "tasks failing" callout, a task table sorted failing-first with status pills, trial dots,
  turns, latency and cost, and a conversation-style trace view with collapsible payloads and
  clear grader results. Light and dark themes, print styles, mobile layout.
- Comparison page lists regressions and improvements first; deltas carry arrows and words.
- Terminal and Markdown summaries list failing tasks first.

## [0.1.0] - 2026-12-08

### Added
- Task suites in YAML or JSONL: prompts, tool schemas, expected calls, graders,
  per-task `max_turns` / `timeout_s`. Validation reports every problem at once.
- Deterministic tool registry (`@tool` decorator, dotted module or `.py` path),
  with argument validation against each tool's JSON schema.
- Demo tools (safe calculator, unit converter, in-memory orders DB, weather stub)
  and `suites/demo.yaml` with 11 tasks plus a scripted mock run.
- Agent protocol with three adapters: `MockAgent` (scripted, offline, seeded
  flakiness), `AnthropicAgent` (Messages API tool use, default model
  `claude-sonnet-5-5`), and `OpenAICompatibleAgent` (configurable `base_url`
  for Ollama, vLLM and other compatible servers).
- Run loop with full traces: messages, tool calls with args/results/errors,
  tokens and latency per step; enforces `max_turns` and timeouts.
- Graders: exact, contains, not_contains, regex, numeric (tolerance), JSON
  schema (+ expected values), tool called with argument subset, tool sequence
  (ordered/unordered), forbidden tool, max tool calls, optional LLM judge.
- Metrics: pass rate overall and per tag, pass@k, pass^k, consistency, tool
  precision/recall, average turns, latency p50/p95, tokens, estimated cost from a
  user-edited price table (`pricing.example.yaml` ships placeholders only).
- CLI: `agent-eval run | compare | report | validate`; self-contained HTML
  report, Markdown summary for PR comments, run-to-run comparison with
  `--fail-on-regression`, and `--fail-under` for CI gates.
- CI: ruff, black, mypy; tests on Python 3.10 and 3.12; demo suite run with the
  mock agent.
