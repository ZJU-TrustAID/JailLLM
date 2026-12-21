from .experiment import Experiment, Report

__all__ = ["Experiment", "Report"]


def __getattr__(name):
    if name == "read_preset":
        from textbook_toolkit.preset_excerpt import read_preset
        return read_preset
    raise AttributeError(name)
