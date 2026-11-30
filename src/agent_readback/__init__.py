"""agent-readback: verify what an AI agent actually changed."""
from .core import Expectation, expect, readback, run_check
from .receipt import OUTCOMES, SCHEMA_VERSION

__all__ = ["Expectation", "expect", "readback", "run_check", "OUTCOMES", "SCHEMA_VERSION"]
__version__ = "0.1.0"
