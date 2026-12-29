"""Headlessly exercise the customer-facing Streamlit experience.

AppTest scenarios cover order-number collection, the absence of developer
controls, order detail visibility, concise/detailed feedback, and conversation
reset. Tests set DEMO_MODE so they require no provider credentials or API calls.

BEGINNER NOTES  (testing a web UI)
----------------------------------
"Headless" = no real browser window. Streamlit's ``AppTest`` runs app.py in
memory and lets the test "type" into the chat box and "click" buttons:

    app = AppTest.from_file("app.py").run()       # first page load
    app.chat_input[0].set_value("hi").run()        # type + press Enter
    app.button(key="new_conversation").click().run()

Each ``.run()`` is one Streamlit rerun. Afterwards we inspect what is on the
page (``app.markdown``, ``app.title``, ``app.subheader``) and the memory
(``app.session_state``).

These tests use pytest style: plain functions named ``test_...`` and plain
``assert`` statements (assert fails the test if the condition is False).

``monkeypatch`` is a pytest "fixture": pytest passes it in automatically
because of the parameter name. ``monkeypatch.setenv`` sets an environment
variable only for this test, then restores it afterwards. We set
DEMO_MODE=true so the app uses free offline answers, no API key needed.
"""

from pathlib import Path

from streamlit.testing.v1 import AppTest


# Path to app.py: this file's folder (tests/) -> parents[1] = project folder.
APP = Path(__file__).resolve().parents[1] / "app.py"


def test_chat_and_reset(monkeypatch):
    """Collect a missing order number, answer the pending question, and reset."""
    monkeypatch.setenv("DEMO_MODE", "true")
    # default_timeout=20: give each rerun up to 20 seconds.
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception  # the page loaded without crashing

    # Turn 1: question without an order number -> bot asks for it.
    app.chat_input[0].set_value("Can I return my order?").run()
    assert not app.exception
    # any(...) = True if at least one markdown element contains the text.
    assert any("provide your order number" in element.value for element in app.markdown)
    assert app.session_state.customer.last_order is None

    # Turn 2: give the number -> bot answers the return question.
    app.chat_input[0].set_value("DEMO-1001").run()
    assert not app.exception
    assert any("30-day" in element.value for element in app.markdown)
    # 2 user messages + 2 assistant replies.
    assert len(app.session_state.messages) == 4

    # Click "New conversation" -> everything is cleared.
    app.button(key="new_conversation").click().run()
    assert not app.exception
    assert app.session_state.messages == []
    assert app.session_state.customer.authorized_order is None
    assert app.session_state.customer.last_order is None


def test_customer_window_has_no_developer_controls_or_preselected_order(monkeypatch):
    """Keep the customer window free of backend selectors and assumed order data."""
    monkeypatch.setenv("DEMO_MODE", "true")
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    assert app.title[0].value == "ClearCart support"
    # Customers must not see developer controls: no dropdowns, no sidebar,
    # no expanders, no raw JSON, and no product image before an order.
    # An empty list is falsy, so `not app.selectbox` means "there are none".
    assert not app.selectbox
    assert not app.sidebar.children
    assert not app.expander
    assert not app.json
    assert not app.get("imgs")
    assert app.session_state.customer.authorized_order is None
    # Join all visible text into one string and check its wording.
    text = " ".join(element.value for element in app.markdown)
    assert "order number" in text
    assert "DEMO-1001" not in text  # no pre-filled demo order
    assert "RAG" not in text  # no technical jargon for customers
    assert "baseline" not in text.lower()


def test_feedback_and_new_order_conversation(monkeypatch):
    """Persist response detail within a chat and clear it on reset."""
    monkeypatch.setenv("DEMO_MODE", "true")
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.chat_input[0].set_value("Can I return DEMO-1001?").run()
    # The Concise/Detailed control appears once an order is known. Find it
    # by its key and choose "Concise" (this triggers update_preference).
    app.get_by_key("feedback_preference").set_value("Concise").run()
    assert not app.exception
    assert app.session_state.customer.detail == "concise"
    # Reset clears the preference and the history.
    app.button(key="new_conversation").click().run()
    assert not app.exception
    assert app.session_state.customer.detail == "standard"
    assert app.session_state.messages == []
    # In the new conversation a different order can be used.
    app.chat_input[0].set_value("Can I return DEMO-1002?").run()
    assert not app.exception
    assert app.session_state.customer.last_order == "DEMO-1002"
    assert any("outside" in element.value for element in app.markdown)


def test_order_details_only_appear_after_a_valid_number(monkeypatch):
    """Render product details only after an order lookup succeeds."""
    monkeypatch.setenv("DEMO_MODE", "true")
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    # Unknown order -> no product card (subheader) shown.
    app.chat_input[0].set_value("DEMO-9999").run()
    assert not app.exception
    assert not app.subheader
    # Valid order -> product card with its name.
    app.chat_input[0].set_value("DEMO-1003").run()
    assert not app.exception
    assert app.subheader[0].value == "Desk lamp"
    assert app.session_state.customer.last_order == "DEMO-1003"
    # After reset, a new order shows its own product card.
    app.button(key="new_conversation").click().run()
    app.chat_input[0].set_value("DEMO-1004").run()
    assert not app.exception
    assert app.subheader[0].value == "Smartwatch"
    assert app.session_state.customer.last_order == "DEMO-1004"
