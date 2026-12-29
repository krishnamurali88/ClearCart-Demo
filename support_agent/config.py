"""Load local provider settings and disable application-controlled tracing.

ROOT identifies the project directory. dotenv values load without overriding
already-exported variables. Settings.from_env reads the model, API key/base URL,
demo flag, and runtime path; Settings.configured indicates key presence only.
This module never logs or displays secret values. Import it before provider
clients so tracing and telemetry environment switches take effect in time.

BEGINNER NOTES
--------------
What are environment variables?
    Key/value text settings that live *outside* your code, e.g.
    ``OPENAI_API_KEY=sk-...``. Keeping secrets there (instead of writing them
    in the .py file) means you never accidentally share your key on GitHub.

What is a ``.env`` file?
    A plain text file with ``NAME=value`` lines. The ``python-dotenv`` library
    reads it and copies the values into ``os.environ`` (the environment
    variables of the running program). See ``.env.example`` for the format.

What is "telemetry" / "tracing"?
    Some AI libraries (CrewAI, LangChain, LiteLLM) can send usage data to
    their servers. We switch that off below for privacy.
"""

import os  # access to environment variables via os.environ / os.getenv
from dataclasses import dataclass  # auto-generates __init__ etc. for classes
from pathlib import Path  # object-oriented, cross-platform file paths

from dotenv import load_dotenv  # third-party: reads the .env file


# __file__ is the path of THIS file (support_agent/config.py).
# .resolve() makes it absolute, .parent is "support_agent", and
# .parent.parent is the project folder. We call that ROOT.
ROOT = Path(__file__).resolve().parent.parent

# Load ROOT/.env into os.environ. override=False means: if a variable is
# already set in your terminal, keep that one instead of the .env value.
load_dotenv(ROOT / ".env", override=False)

# Turn off tracing/telemetry of the AI libraries. These must be set BEFORE
# those libraries are imported, which is why this module is imported early.
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["CREWAI_TELEMETRY_DISABLED"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
os.environ["CREWAI_TESTING"] = "true"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LITELLM_LOG"] = "ERROR"  # only print LiteLLM errors, not chatter


# @dataclass writes the boring parts of a class for us (__init__, __repr__,
# __eq__). We only list the fields and their default values.
# frozen=True makes objects read-only: settings.model = "x" raises an error.
# That prevents some other code from silently changing configuration.
@dataclass(frozen=True)
class Settings:
    """Hold provider credentials, model selection, and local runtime settings."""

    # field_name: type = default_value
    api_key: str = ""  # OpenAI key; empty string means "not configured"
    base_url: str | None = None  # optional custom endpoint (str OR None)
    model: str = "gpt-4o-mini"  # which chat model to use
    demo_mode: bool = False  # True -> UI uses free "offline" mode, no AI calls
    runtime: Path = ROOT / ".runtime"  # folder for logs and the feedback DB

    # @classmethod: the method receives the CLASS (cls) instead of an object.
    # It is a common pattern for "alternative constructors":
    #     settings = Settings.from_env()
    @classmethod
    def from_env(cls) -> "Settings":
        """Read supported environment variables without exposing their values."""
        # os.getenv(NAME, default) returns the value, or the default if unset.
        # `a or b or None` picks the first non-empty value.
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            base_url=os.getenv("OPENAI_API_BASE") or os.getenv("OPENAI_BASE_URL") or None,
            model=os.getenv("OPENAI_MODEL") or "gpt-4o-mini",
            # Accept "true", "1" or "yes" (any letter case) as True.
            demo_mode=os.getenv("DEMO_MODE", "false").lower() in {"true", "1", "yes"},
        )

    # @property lets you call a method like an attribute, without ():
    #     if settings.configured: ...
    @property
    def configured(self) -> bool:
        """Return whether a provider API key is available."""
        # bool("") is False, bool("sk-abc") is True.
        return bool(self.api_key)
