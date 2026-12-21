"""Request-local numeric progress for the workbench, with no model dependencies."""

import math
from contextlib import contextmanager
from contextvars import ContextVar

_listener = ContextVar("jailllm_metrics", default=None)


@contextmanager
def observe_metrics(listener):
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def report_metric(iteration, loss):
    listener = _listener.get()
    if listener is not None and iteration > 0 and math.isfinite(loss):
        listener(int(iteration), float(loss))
