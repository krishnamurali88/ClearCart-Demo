"""ClearCart's policy-grounded customer-support package.

Submodules separate deterministic domain rules, service orchestration, policy
retrieval, configuration, CLI evaluation, and submission packaging.

BEGINNER NOTES
--------------
What is this file?
    A folder becomes a Python *package* when it contains an ``__init__.py``
    file. This lets you write ``from support_agent.core import Session`` from
    anywhere in the project. The file can be empty; here it only holds this
    documentation string ("docstring").

Map of the package (read in this order to learn the project):

    policies.py   -> The store's rules written as plain text (the "knowledge").
    config.py     -> Reads settings such as the OpenAI API key from ``.env``.
    core.py       -> Pure Python rules: orders, safety checks, sessions, logging.
    retrieval.py  -> Turns policy text into vectors and finds relevant passages
                     (the "R" in RAG = Retrieval-Augmented Generation).
    engine.py     -> The "brain": decides what to do with each customer message,
                     calls the AI model / AI agents, and double-checks answers.
    evaluate.py   -> Runs a fixed list of test questions and scores the answers.
    package.py    -> Zips the project for submission.
    __main__.py   -> Lets you run ``python -m support_agent "question"``.

The web user interface lives one folder up in ``app.py`` (built with Streamlit).
"""
