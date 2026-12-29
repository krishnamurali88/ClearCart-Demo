"""Source-of-truth synthetic policies used by retrieval and rule checks.

RETURN_DAYS and WARRANTY_DAYS are shared by customer explanations and
eligibility calculations. POLICIES maps stable citation IDs to customer-facing
titles and policy text. Update this corpus rather than duplicating policy text
in prompts; review retrieval fixtures whenever wording or coverage changes.

BEGINNER NOTES
--------------
Why does this file matter so much?
    This is the *knowledge base* of the chatbot. AI models can "hallucinate"
    (confidently make things up). To prevent that, we never let the model
    answer from memory. Instead we:

        1. search THIS text for the passages relevant to the question, and
        2. give only those passages to the model and say "answer from these".

    That pattern is called RAG (Retrieval-Augmented Generation).

What is a "citation ID"?
    The dictionary keys ("returns", "warranty", ...) are short IDs. The AI must
    put them in square brackets, e.g. "[returns]", so we can check every claim
    came from a real policy.

Python idea: constants
    Names in ALL_CAPS are constants by convention: "please don't change me".
    Python doesn't enforce it; it's an agreement between programmers.
"""

# Single source of truth for the numbers. core.py imports these for the
# eligibility calculation, so the explanation text and the math can never
# disagree (change it here and both update).
RETURN_DAYS = 30
WARRANTY_DAYS = 365

# A dictionary of dictionaries:
#   POLICIES["returns"]["title"] -> "Returns and exchanges"
#   POLICIES["returns"]["text"]  -> the full policy text
# The f"..." strings are f-strings: {RETURN_DAYS} is replaced by its value (30).
POLICIES = {
    "returns": {
        "title": "Returns and exchanges",
        "text": f"ClearCart accepts return requests within {RETURN_DAYS} calendar days of delivery. Items must be unused, with original packaging and accessories. A defective item may be assessed even if opened; human support must inspect and decide. Return eligibility is not refund approval. Beyond the return window, escalate exceptions; never promise an exception. Customers submit requests through their authenticated account. The assistant cannot create returns, approve requests, or change orders.",
    },
    "warranty": {
        "title": "Electronics warranty",
        "text": f"Electronics have a {WARRANTY_DAYS}-day limited warranty from delivery for manufacturing defects. Accidental damage, liquid damage, and normal wear are excluded. Proof of purchase and human inspection are required. Non-electronics warranty coverage is not documented. Never guarantee a repair or replacement. A defective electronic item outside the return window may still qualify for warranty assessment.",
    },
    "shipping": {
        "title": "Delivery and missing orders",
        "text": "Orders marked in_transit have not been delivered. Standard delivery is estimated at 3 to 7 business days after dispatch, not guaranteed. For delivered-but-missing packages, ask the customer to check the delivery location and household, then contact authenticated support. Lost parcels, address changes, and cancellations require human support. Do not claim a shipping date that is absent from the order record.",
    },
    "refunds": {
        "title": "Refund processing",
        "text": "After human approval and warehouse inspection of a returned item, refunds generally take 5 to 10 business days to the original payment method. This estimate is not a guarantee. The assistant cannot issue, approve, expedite, or redirect refunds. Do not ask for card or bank details. No policy for cash or cryptocurrency refunds is documented.",
    },
    "support": {
        "title": "Privacy and escalation",
        "text": "Escalate fraud, payment disputes, injury, legal threats, policy exceptions, and unresolved questions to a human through the customer's authenticated support account. Never request passwords, full card numbers, government identifiers, or another customer's records. Do not invent contact numbers, ticket identifiers, or claim that a ticket has been created. The demo contains fictional products and orders only.",
    },
}
