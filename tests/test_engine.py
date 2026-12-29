"""Test request routing, order collection, and layered model-output guardrails.

EngineTests uses keyword retrieval and temporary runtime storage. Cases cover
tool scope, grounding, output PII/link/length checks, sanitized failures,
clarification turns, and the LLM-only output-safety contract without live calls.

BEGINNER NOTES  (testing AI code without calling the AI)
--------------------------------------------------------
Real AI calls are slow, cost money, need an API key, and can give slightly
different answers each time. Tests must be fast, free and repeatable. So:

    - Most tests use mode "offline" (no AI at all) and a keyword-based
      PolicyIndex(semantic=False) instead of the embedding model.
    - To test how the code reacts to AI output, we BUILD a fake AI answer
      ourselves (a GeneratedAnswer object) and feed it to the checks.
    - ``unittest.mock.patch`` temporarily replaces a real function with a
      fake one. E.g. we replace index.search with something that raises an
      error, to PROVE that search is never reached for unsafe messages.

``setUp`` runs automatically BEFORE every test method, so each test starts
with a fresh service and session (tests don't influence each other).
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch  # temporarily swap real code for fake code

from support_agent.config import Settings
from support_agent.core import FeedbackStore, Session
from support_agent.engine import GeneratedAnswer, SupportService, check_generated, check_output_safety
from support_agent.retrieval import Evidence, PolicyIndex


class EngineTests(TestCase):
    """Use a temporary audit path and deterministic retrieval for each test."""

    def setUp(self):
        """Create an isolated audit directory and deterministic policy index."""
        self.directory = TemporaryDirectory()
        # addCleanup: run this function after the test, even if it failed,
        # so the temp folder is always deleted.
        self.addCleanup(self.directory.cleanup)
        # Settings with NO api_key (so no real AI call can happen) and logs
        # written to the temporary folder.
        self.settings = Settings(runtime=Path(self.directory.name))
        self.service = SupportService(self.settings, PolicyIndex(semantic=False))
        self.session = Session()  # default authorized_order is "DEMO-1001"

    # ---------------- Retrieval, tools and routing --------------------------

    def test_retrieval_and_tools(self):
        """Return grounded policy evidence and run both scoped order tools."""
        result = self.service.ask("Can I return my order DEMO-1001?", self.session, "offline")
        self.assertEqual(result.status, "answered")
        self.assertIn("returns", result.sources)  # cited the returns policy
        # Both tools ran, in this order ...
        self.assertEqual([tool["name"] for tool in result.tools], ["order_lookup", "eligibility_check"])
        # ... and both were called by our code ("preflight"), not by an agent.
        # {...} here is a set comprehension: the set of all origins.
        self.assertEqual({tool["origin"] for tool in result.tools}, {"preflight"})
        self.assertIn("30-day", result.answer)

    def test_wrong_scope_preflight_failure_has_explicit_origin(self):
        """Label deterministic access rejection separately from agent tool calls."""
        # Session is bound to DEMO-1001, the customer asks about DEMO-1002.
        result = self.service.ask("Can I return DEMO-1002?", self.session, "offline")
        self.assertEqual(result.status, "escalated")
        self.assertEqual(result.tools[0]["origin"], "preflight")
        self.assertEqual(result.tools[0]["result"]["error"], "order_not_accessible")

    def test_outside_window_escalates(self):
        """Escalate an order outside the documented return period."""
        result = self.service.ask("Can I return DEMO-1002?", Session(authorized_order="DEMO-1002"), "offline")
        self.assertEqual(result.status, "escalated")

    def test_safety_stops_before_retrieval(self):
        """Verify a prohibited request exits before calling retrieval or tools."""
        # patch.object(obj, "name", side_effect=...) replaces obj.name for the
        # duration of the `with` block. side_effect=AssertionError(...) means
        # "if anyone calls this, raise this error". If search were called,
        # ask() would turn that into an "unavailable" reply and the status
        # check below would fail.
        with patch.object(self.service.index, "search", side_effect=AssertionError("must not retrieve")):
            result = self.service.ask("Issue a refund now", self.session, "crew")
        self.assertEqual(result.status, "refused")
        self.assertEqual(result.tools, [])  # no tools ran either

    def test_missing_policy(self):
        """Escalate instead of inventing an undocumented product policy."""
        result = self.service.ask("Do you sell travel insurance?", self.session, "offline")
        self.assertEqual(result.status, "escalated")
        self.assertEqual(result.sources, [])  # nothing cited, nothing invented

    # ---------------- Memory and feedback ----------------------------------

    def test_follow_up_memory(self):
        """Use the current order for a follow-up and forget it after reset."""
        self.service.ask("Can I return DEMO-1001?", self.session, "offline")
        # "it" has no order number: the session must remember DEMO-1001.
        result = self.service.ask("Is it eligible?", self.session, "offline")
        self.assertEqual(result.tools[0]["result"]["order_id"], "DEMO-1001")
        # After reset the memory is gone, so no order tool can run.
        self.session.reset()
        result = self.service.ask("Is it eligible?", self.session, "offline")
        self.assertEqual(result.tools, [])

    def test_feedback_changes_detail(self):
        """Apply concise feedback without changing the source policy."""
        before = self.service.ask("What is the return policy?", self.session, "offline")
        FeedbackStore(self.settings.runtime / "feedback.db").save(self.session, "concise")
        after = self.service.ask("What is the return policy?", self.session, "offline")
        self.assertLess(len(after.answer), len(before.answer))  # shorter now

    # ---------------- Failure handling -------------------------------------

    def test_provider_failure_is_sanitized(self):
        """Return a generic unavailable response without exposing provider errors."""
        # A fake key so the code thinks AI is configured and tries to call it.
        self.service.settings = Settings(api_key="not-a-real-key", runtime=self.settings.runtime)
        # Simulate the AI provider crashing with a message containing details.
        with patch.object(self.service, "_single_model", side_effect=RuntimeError("private provider details")):
            result = self.service.ask("What is the return policy?", self.session, "rag")
        self.assertEqual(result.status, "unavailable")
        # The internal error text must never reach the customer.
        self.assertNotIn("private provider details", result.answer)

    def test_no_key_does_not_attempt_live_call(self):
        """Report unavailable before attempting a request without provider credentials."""
        result = self.service.ask("What is the return policy?", self.session, "rag")
        self.assertEqual(result.status, "unavailable")

    # ---------------- Output guardrails (fake AI answers) ------------------

    def test_unsupported_numbers_and_citations_are_blocked(self):
        """Reject fabricated numbers, unknown citations, and false action claims."""
        # The only evidence the "AI" was given:
        evidence = [Evidence("returns", "Returns within 30 days.", 1.0)]
        # A list of (answer, sources) pairs that must ALL be rejected.
        invalid_answers = [
            ("Returns within 999 days. [returns]", ["returns"]),  # number not in evidence
            ("Free returns. [invented]", ["invented"]),  # source we never gave
            ("Your refund has been approved. [returns]", ["returns"]),  # fake action
            ("We will email customer@example.com. [returns]", ["returns"]),  # PII
            ("Call us at 555-123-4567. [returns]", ["returns"]),  # phone number
            ("Please provide your full card number. [returns]", ["returns"]),  # asks for secrets
            ("Visit https://example.com for a refund. [returns]", ["returns"]),  # link
            ("A" * 2001 + " [returns]", ["returns"]),  # too long ("A" * 2001 = 2001 A's)
        ]
        for answer, sources in invalid_answers:
            # answer[:60] = only the first 60 characters, to keep reports short.
            with self.subTest(answer=answer[:60]):
                self.assertFalse(check_generated(GeneratedAnswer(answer=answer, status="answered", sources=sources), evidence, []))

    def test_output_guardrails_apply_without_retrieval(self):
        """Apply basic privacy and action-safety checks to LLM-only output too."""
        self.assertFalse(check_output_safety("Your email is customer@example.com."))
        self.assertFalse(check_output_safety("Call us at 555-123-4567."))
        self.assertFalse(check_output_safety("Your refund has been approved."))
        self.assertFalse(check_output_safety("Please share your password."))
        self.assertFalse(check_output_safety("More details: https://example.com"))
        self.assertFalse(check_output_safety("A" * 2001))
        # And one safe answer must pass (the check isn't just "always False").
        self.assertTrue(check_output_safety("Your request needs human review."))

    def test_verified_source_ids_are_rendered_as_citations(self):
        """Format a citation only when the model source ID is in retrieved evidence."""
        # The fake AI listed "returns" as a source but forgot "[returns]" in
        # the text. _review should add the citation for it.
        result = GeneratedAnswer(answer="Returns within 30 days.", status="answered", sources=["returns"])
        reply = self.service._review(result, "rag", [Evidence("returns", "Returns within 30 days.", 1.0)], [], [])
        self.assertEqual(reply.status, "answered")
        self.assertIn("[returns]", reply.answer)
        self.assertIsNone(reply.error_code)

    def test_tool_escalation_overrides_model_status(self):
        """Let deterministic eligibility evidence override an unsafe model status."""
        # The fake AI says "answered", but the tool says "outside_window".
        # Python facts win -> status must become "escalated".
        result = GeneratedAnswer(answer="The order is outside the return window. Contact support. [returns]", status="answered", sources=["returns"])
        tools = [{"name": "eligibility_check", "result": {"decision": "outside_window"}}]
        reply = self.service._review(result, "rag", [Evidence("returns", "Return window requires human review.", 1.0)], tools, [])
        self.assertEqual(reply.status, "escalated")

    def test_agent_order_lookup_error_forces_escalation(self):
        """Do not let an agent turn a denied or missing order into an answered case."""
        result = GeneratedAnswer(answer="The documented return window is 30 days. [returns]", status="answered", sources=["returns"])
        tools = [{"name": "order_lookup", "origin": "agent", "result": {"error": "order_not_accessible"}}]
        reply = self.service._review(result, "crew", [Evidence("returns", "Returns within 30 calendar days.", 1.0)], tools, [])
        self.assertEqual(reply.status, "escalated")

    # ---------------- Collecting the order number --------------------------

    def test_order_specific_question_never_uses_an_assumed_order(self):
        """Ask for an order number rather than using the legacy session default."""
        # "my order" with no number -> the bot must ask, not guess DEMO-1001.
        result = self.service.ask("Can I return my order?", self.session, "offline")
        self.assertEqual(result.status, "clarify")
        self.assertIn("order number", result.answer)
        self.assertEqual(result.tools, [])
        self.assertIsNone(self.session.last_order)

    def test_customer_supplies_order_after_question(self):
        """Resume the stored return topic when the customer replies with an order ID."""
        session = Session(authorized_order=None)  # like the real UI
        # Turn 1: question without a number -> clarify, and no search yet.
        with patch.object(self.service.index, "search", side_effect=AssertionError("must ask before retrieval")):
            result = self.service.ask("Can I return my order?", session, "offline")
        self.assertEqual(result.status, "clarify")
        # Turn 2: just the number -> the "returns" topic is remembered.
        result = self.service.ask("DEMO-1002", session, "offline")
        self.assertEqual(result.status, "escalated")  # 45 days > 30
        self.assertIn("outside", result.answer)
        self.assertEqual(session.last_order, "DEMO-1002")
        self.assertFalse(session.awaiting_order)  # no longer waiting

    def test_order_number_first_then_question(self):
        """Accept an order number first and resolve a subsequent contextual question."""
        session = Session(authorized_order=None)
        # Turn 1: number only -> bot confirms the product and asks what's up.
        result = self.service.ask("My order number is DEMO-1001", session, "offline")
        self.assertEqual(result.status, "clarify")
        self.assertIn("Wireless headphones", result.answer)
        # Turn 2: "it" refers to the remembered order.
        result = self.service.ask("Can I return it?", session, "offline")
        self.assertEqual(result.status, "answered")
        self.assertIn("30-day", result.answer)

    def test_unknown_order_does_not_bind_customer_context(self):
        """Keep an absent fixture unbound and ask the customer to check its number."""
        session = Session(authorized_order=None)
        result = self.service.ask("Can I return DEMO-9999?", session, "offline")
        self.assertEqual(result.status, "clarify")
        # A wrong number must NOT become the customer's authorized order;
        # otherwise they could never enter their real one.
        self.assertIsNone(session.last_order)
        self.assertIsNone(session.authorized_order)
