"""Run one synthetic support request from the command line.

main parses a question plus explicit developer mode, fixture order, and prompt
version; it builds a policy index, creates a fixture-bound Session, delegates
to SupportService.ask, and prints the structured Reply. This CLI is for
development/evaluation and is separate from the order-first customer window.

BEGINNER NOTES
--------------
Why is the file called ``__main__.py``?
    Python runs this file when you execute the *package* as a program:

        python -m support_agent "Can I return my order?" --mode offline

    ``-m`` means "run a module". For a package, Python looks for ``__main__.py``.

What is a CLI?
    CLI = Command-Line Interface. Instead of clicking buttons, you type the
    question and options in the terminal. ``argparse`` (built into Python)
    reads those typed words and turns them into Python variables.

The five "modes" (ways of answering) you can try:
    baseline -> a dumb keyword template, no AI. Used as a comparison point.
    offline  -> no AI model; returns the policy text directly. Free and fast.
    llm      -> asks the AI model directly, WITHOUT giving it the policies.
    rag      -> retrieves relevant policies first, then asks the AI model.
    crew     -> RAG + two cooperating AI "agents" (CrewAI). The default.
"""

# --- Imports -----------------------------------------------------------------
# Standard-library modules (they ship with Python, no install needed).
import argparse  # parses command-line arguments like --mode offline
import json  # converts Python dicts to JSON text for pretty printing

# Our own project modules.
from support_agent.config import Settings
from support_agent.core import Session
from support_agent.engine import SupportService
from support_agent.retrieval import PolicyIndex


def main() -> None:
    """Run one request with an explicitly selected developer backend."""
    # 1) Describe which arguments the program accepts.
    parser = argparse.ArgumentParser(description="ClearCart support CLI. Use fictional data only.")
    # A "positional" argument (no dashes): the question text is required.
    parser.add_argument("question")
    # "Optional" arguments start with "--". `choices` rejects anything else,
    # and `default` is used when the user does not type the option.
    parser.add_argument("--mode", choices=["baseline", "offline", "llm", "rag", "crew"], default="crew")
    parser.add_argument("--order", choices=["DEMO-1001", "DEMO-1002", "DEMO-1003"], default="DEMO-1001")
    parser.add_argument("--prompt", choices=["v1", "v2", "v3"], default="v3")

    # 2) Read what the user actually typed. `arguments.mode`, `arguments.order`
    #    etc. now hold the values.
    arguments = parser.parse_args()

    # 3) Build the support service.
    #    - Settings.from_env() reads the API key / model name from .env.
    #    - PolicyIndex(semantic=True) uses AI embeddings for search; we only
    #      need that (slower) mode for "rag" and "crew". Other modes use a
    #      simple keyword search.
    service = SupportService(Settings.from_env(), PolicyIndex(semantic=arguments.mode in {"rag", "crew"}))

    # 4) Ask the question. A Session remembers the conversation and which
    #    order this "customer" is allowed to see (authorized_order).
    reply = service.ask(arguments.question, Session(authorized_order=arguments.order), arguments.mode, arguments.prompt)

    # 5) Print the answer as nicely indented JSON.
    print(json.dumps(reply.public_dict(), indent=2))


# This condition is True only when the file is run directly (not imported).
# It is the standard Python way to say "start the program here".
if __name__ == "__main__":
    main()
