"""Render the customer-facing ClearCart conversation.

Responsibilities:
    - Initialize per-browser Streamlit session state and the local backend.
    - Collect order numbers and questions through one chat input.
    - Render order details only after a successful service lookup.
    - Persist an explicit concise/detailed preference and support reset.

Functions:
    get_index: Cache the semantic or keyword policy index across reruns.
    reset_session: Clear messages, preference, and fictional order binding.
    update_preference: Persist the selected response-detail preference.
    render_reply: Display the customer answer and escalation notice.
    render_order_details: Display a looked-up order and its illustrative image.

Flow: chat input -> SupportService.ask -> customer reply -> session history.
The UI always uses CrewAI unless server-side DEMO_MODE enables offline preview.

BEGINNER NOTES  (how Streamlit works - the most important idea!)
----------------------------------------------------------------
Start the app with:     streamlit run app.py

Streamlit turns a normal Python script into a web page. Its key rule:

    EVERY time the user interacts (types a message, clicks a button),
    Streamlit RE-RUNS THIS WHOLE FILE from top to bottom.

So ordinary variables are lost after each run. To remember things between
runs (chat history, the customer's Session), we store them in
``st.session_state`` - a dictionary-like object that survives reruns and is
separate for each browser tab/user.

Other Streamlit helpers used below:
    st.cache_resource - build an expensive object once and reuse it.
    st.chat_message   - a chat bubble ("user" or "assistant").
    st.chat_input     - the text box at the bottom of the chat.
    on_click / on_change - "callbacks": functions Streamlit runs when a
                        button is clicked / a widget changes, BEFORE the rerun.
"""

import streamlit as st  # "st" is the conventional short name

from support_agent.config import Settings
from support_agent.core import ORDERS, FeedbackStore, Session
from support_agent.engine import SupportService
from support_agent.retrieval import PolicyIndex


# Browser tab title/icon and a centered page layout.
# This must be the first Streamlit command in the script.
st.set_page_config(page_title="ClearCart | Support", page_icon=":material/support_agent:", layout="centered")

# Illustrative product photos (from Unsplash) for each demo order.
PRODUCT_IMAGES = {
    "DEMO-1001": "https://images.unsplash.com/photo-1546435770-a3e426bf472b?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1002": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1003": "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1004": "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1005": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1006": "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1007": "https://images.unsplash.com/photo-1565026057447-bc90a3dceb87?auto=format&fit=crop&w=240&h=180&q=80",
    "DEMO-1008": "https://images.unsplash.com/photo-1608248543803-ba4f8c70ae0b?auto=format&fit=crop&w=240&h=180&q=80",
}


# @st.cache_resource: the first call builds the PolicyIndex; later calls
# (on every rerun, from every user) get the SAME object back instantly.
# Building the vector index means loading an AI model, which is slow, so we
# must not repeat it each rerun. max_entries=2 -> one cached index per
# value of `semantic` (True / False).
@st.cache_resource(max_entries=2)
def get_index(semantic: bool) -> PolicyIndex:
    """Reuse a semantic or keyword policy index across Streamlit reruns."""
    return PolicyIndex(semantic=semantic)


def reset_session() -> None:
    """Start an unbound customer conversation and forget active preferences."""
    # Used by the "New conversation" button and when a session expires.
    # Note: `settings` is a module-level variable defined further below;
    # it exists by the time this function is actually called.
    FeedbackStore(settings.runtime / "feedback.db").forget(st.session_state.customer)
    st.session_state.customer.reset()
    st.session_state.customer.authorized_order = None  # ask for a new order number
    st.session_state.messages = []  # clear the chat history
    # Remove the Concise/Detailed choice; pop(key, None) = no error if missing.
    st.session_state.pop("feedback_preference", None)


def update_preference() -> None:
    """Persist the selected response-detail preference for this session."""
    # A widget created with key="feedback_preference" automatically stores
    # its current value in st.session_state["feedback_preference"].
    preference = st.session_state.get("feedback_preference")
    if preference:
        # "Concise" -> "concise" (the store only accepts lowercase values).
        FeedbackStore(settings.runtime / "feedback.db").save(st.session_state.customer, preference.lower())


def render_reply(reply: dict) -> None:
    """Show the customer answer and a concise human-escalation notice."""
    st.markdown(reply["answer"])
    if reply["status"] == "escalated":
        st.caption("Human support review needed")  # small grey text


def render_order_details(placeholder) -> None:
    """Show fictional product details only after a successful order lookup."""
    # `placeholder` is an st.empty() slot whose content we can replace later.
    order_id = st.session_state.customer.last_order
    if order_id not in ORDERS:  # no (valid) order yet -> show nothing
        placeholder.empty()
        return
    order = ORDERS[order_id]
    with placeholder.container():
        # Two columns side by side with width ratio 1 : 4.
        image_column, detail_column = st.columns([1, 4], vertical_alignment="center")
        with image_column:
            st.image(PRODUCT_IMAGES[order_id], alt=order["product"] + " illustrative product photo", width=112)
        with detail_column:
            st.subheader(order["product"], anchor=False)
            # e.g. "Order DEMO-1001 / Delivered / Delivered 12 days ago"
            # "in_transit".replace("_", " ").capitalize() -> "In transit".
            st.caption(f"Order {order_id} / {order['status'].replace('_', ' ').capitalize()}" + (f" / Delivered {order['days_since_delivery']} days ago" if order["days_since_delivery"] is not None else ""))


# ===========================================================================
# MAIN SCRIPT - runs top to bottom on EVERY rerun.
# ===========================================================================
settings = Settings.from_env()

# First visit (or an old saved state format): create a fresh session.
# authorized_order=None -> the customer must type their order number first.
# "customer_ui_version" lets us reset old state if the format ever changes.
if "customer" not in st.session_state or st.session_state.get("customer_ui_version") != 2:
    st.session_state.customer = Session(authorized_order=None)
    st.session_state.messages = []  # list of {"role": ..., ...} dicts
    st.session_state.customer_ui_version = 2
# After 30 idle minutes, start over.
if st.session_state.customer.expire():
    reset_session()

# ---- Header ---------------------------------------------------------------
st.title("ClearCart support")
st.caption("Returns, warranty, delivery, and refunds")
# A right-aligned row holding the reset button. on_click runs reset_session
# before the rerun; key gives the button a stable name (used by tests).
with st.container(horizontal=True, horizontal_alignment="right"):
    st.button("New conversation", icon=":material/refresh:", on_click=reset_session, key="new_conversation")

# ---- Order card (filled in once an order was found) -----------------------
order_details = st.empty()  # reserve a spot on the page
render_order_details(order_details)

# ---- Chat history -----------------------------------------------------------
history = st.container()
with history:
    if not st.session_state.messages:
        # Greeting shown before the first message.
        with st.chat_message("assistant"):
            st.markdown("Hello! Please share your order number so I can help with your order.")
    # Redraw every earlier message (the page is rebuilt on each rerun).
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                render_reply(message["reply"])
            else:
                st.markdown(message["content"])

# ---- Chat input -------------------------------------------------------------
# Returns the typed text on the rerun right after the user presses Enter,
# otherwise None. submit_mode="disable" blocks new input while we process.
with st.container():
    prompt = st.chat_input("Enter your order number or ask a question", max_chars=4000, submit_mode="disable")
if prompt:
    # 1) Save and show the user's message.
    st.session_state.messages.append({"role": "user", "content": prompt})
    with history:
        with st.chat_message("user"):
            st.markdown(prompt)
        # 2) Get and show the assistant's answer.
        with st.chat_message("assistant"):
            with st.spinner("Checking your request..."):  # loading animation
                # DEMO_MODE=true -> free offline answers (no API key needed);
                # otherwise the full CrewAI pipeline.
                mode = "offline" if settings.demo_mode else "crew"
                service = SupportService(settings, get_index(semantic=not settings.demo_mode))
                # The Session object is passed in, so the engine can update
                # its memory (last order, topic, ...) directly.
                reply = service.ask(prompt, st.session_state.customer, mode, "v3").public_dict()
            render_reply(reply)
    st.session_state.messages.append({"role": "assistant", "reply": reply})
    # Keep only the last 20 messages ([-20:] = last 20 items of a list).
    st.session_state.messages = st.session_state.messages[-20:]
    # The order may have just been found -> refresh the order card.
    render_order_details(order_details)

# ---- Feedback control (only after an order is known) ------------------------
# Changing it calls update_preference(), which saves the choice and makes
# future answers shorter ("Concise") or longer ("Detailed").
if st.session_state.customer.last_order:
    st.segmented_control("Response detail", ["Concise", "Detailed"], selection_mode="single", key="feedback_preference", on_change=update_preference)
