"""Local-first business automation education lab."""

import os

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
__version__ = "0.3.0"
