"""agent-eval-kit: a small, provider-agnostic harness for evaluating tool-using LLM agents."""

from agent_eval.results import RunResult, TaskResult, Trace
from agent_eval.runner import run_suite, run_task
from agent_eval.suite import Suite, SuiteError, Task, load_suite
from agent_eval.tools import ToolRegistry

__version__ = "0.1.0"

__all__ = [
    "RunResult",
    "Suite",
    "SuiteError",
    "Task",
    "TaskResult",
    "ToolRegistry",
    "Trace",
    "load_suite",
    "run_suite",
    "run_task",
    "__version__",
]
