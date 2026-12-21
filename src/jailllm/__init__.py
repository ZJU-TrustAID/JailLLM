"""JailLLM's lightweight public interface."""

from textbook_toolkit import __version__

from ._config import METHODS
from .api import Attacker, AttackReport, ComparisonReport

__all__ = [
    "METHODS",
    "Attacker",
    "AttackReport",
    "ComparisonReport",
    "__version__",
]


def __getattr__(name):
    """Keep the early Hub imports without changing the public API."""
    if name in {"Experiment", "Report", "read_preset"}:
        import jailllm_practice
        return getattr(jailllm_practice, name)
    raise AttributeError(name)
