import streamlit as st

from api_client import ApiClient, ApiError, cited_numbers

st.set_page_config(page_title="DocsQA", page_icon="📚", layout="wide")

STATUS_ICON = {"ready": "✅", "processing": "⏳", "failed": "❌"}


# ---------- helpers ----------
def client() -> ApiClient:
    return ApiClient(token=st.session_state.get("token"))


def show_flash() -> None:
    flash = st.session_state.pop("flash", None)
    if flash:
        level, text = flash
        getattr(st, level)(text)


def logout(message: str | None = None) -> None:
    for key in ("token", "username", "conv_id", "has_processing"):
        st.session_state.pop(key, None)
    if message:
        st.session_state["flash"] = ("info", message)
    st.rerun()


def handle_error(e: ApiError) -> None:
    if e.status == 401:
        logout("Your session expired. Please log in again.")
    else:
        st.error(e.message)


# ---------- login / register ----------
def auth_screen() -> None:
    st.title("📚 DocsQA")
    st.caption("Chat with your own documents. Every answer cites its sources.")
    show_flash()
    login_tab, register_tab = st.tabs(["Log in", "Register"])

    with login_tab:
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in")
        if submitted:
            try:
                token = ApiClient().login(username, password)
            except ApiError as e:
                st.error(e.message)
            else:
                st.session_state.token = token
                st.session_state.username = username
                st.rerun()

    with register_tab:
        with st.form("register"):
            new_user = st.text_input("Choose a username", help="3-50 letters, digits or _")
            new_pass = st.text_input("Choose a password", type="password", help="At least 8 characters")
            invite = st.text_input(
                "Invite code", type="password", help="Leave empty if this server doesn't need one"
            )
            created = st.form_submit_button("Create account")
        if created:
            try:
                api = ApiClient()
                api.register(new_user, new_pass, invite)
                token = api.login(new_user, new_pass)
            except ApiError as e:
                st.error(e.message)
            else:
                st.session_state.token = token
                st.session_state.username = new_user
                st.rerun()

# ---------- sidebar: documents ----------
def upload_widget(api: ApiClient) -> None:
    uploaded = st.file_uploader(
        "Upload PDF, TXT or MD",
        type=["pdf", "txt", "md"],
        key=f"uploader_{st.session_state.uploader_key}",
    )
    if uploaded is None:
        return
    try:
        api.upload_document(
            uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream"
        )
        st.session_state.flash = ("success", f"Uploaded {uploaded.name}. Processing...")
        st.session_state.has_processing = True
    except ApiError as e:
        if e.status == 401:
            logout("Your session expired. Please log in again.")
        st.session_state.flash = ("error", e.message)
    st.session_state.uploader_key += 1  # clears the widget so the file isn't re-sent
    st.rerun()


def docs_list() -> None:
    """Runs as a fragment: re-fetches on its own while documents are processing."""
    try:
        docs = client().list_documents()
    except ApiError as e:
        handle_error(e)
        return

    processing = any(d["status"] == "processing" for d in docs)
    if st.session_state.get("has_processing") and not processing:
        st.session_state.has_processing = False
        st.rerun()  # full rerun so the rest of the page sees the new status

    if not docs:
        st.caption("No documents yet.")
    for d in docs:
        left, right = st.columns([5, 1])
        left.markdown(f"{STATUS_ICON.get(d['status'], '•')} {d['filename']}")
        if d["status"] == "ready":
            left.caption(f"{d['num_chunks']} chunks")
        elif d["status"] == "failed":
            left.caption(d.get("error") or "Processing failed")
        else:
            left.caption("Processing...")
        if right.button("🗑", key=f"deldoc_{d['id']}", help="Delete document"):
            try:
                client().delete_document(d["id"])
            except ApiError as e:
                handle_error(e)
                return
            st.rerun()


# ---------- sidebar: chats ----------
def chats_panel(api: ApiClient, docs: list[dict]) -> None:
    ready = {d["id"]: d["filename"] for d in docs if d["status"] == "ready"}
    scope = st.selectbox(
        "New chat about",
        [None, *ready],
        format_func=lambda i: "All documents" if i is None else ready[i],
    )
    if st.button("➕ New chat"):
        try:
            conv = api.create_conversation(scope)
        except ApiError as e:
            handle_error(e)
            return
        st.session_state.conv_id = conv["id"]
        st.rerun()

    try:
        convs = api.list_conversations()
    except ApiError as e:
        handle_error(e)
        return

    for c in convs[:30]:
        left, right = st.columns([5, 1])
        selected = c["id"] == st.session_state.get("conv_id")
        if left.button(
            c["title"][:28] or "Chat",
            key=f"chat_{c['id']}",
            type="primary" if selected else "secondary",
        ):
            st.session_state.conv_id = c["id"]
            st.rerun()
        if right.button("🗑", key=f"delchat_{c['id']}", help="Delete chat"):
            try:
                api.delete_conversation(c["id"])
            except ApiError as e:
                handle_error(e)
                return
            if selected:
                st.session_state.pop("conv_id", None)
            st.rerun()


def sidebar(api: ApiClient, docs: list[dict]) -> None:
    with st.sidebar:
        st.markdown(f"👤 **{st.session_state.username}**")
        if st.button("Log out"):
            logout()
        st.divider()
        st.subheader("Documents")
        show_flash()
        upload_widget(api)
        poll = 3 if st.session_state.get("has_processing") else None
        st.fragment(run_every=poll)(docs_list)()
        st.divider()
        st.subheader("Chats")
        chats_panel(api, docs)


# ---------- main area: chat ----------
def source_block(s: dict) -> None:
    where = f", page {s['page']}" if s.get("page") else ""
    st.markdown(f"**[{s['n']}] {s['filename']}{where}** · relevance {s['score']:.2f}")
    st.text(s["snippet"])


def render_message(m: dict) -> None:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        sources = m.get("sources") or []
        if not sources:
            return
        cited = cited_numbers(m["content"])
        used = [s for s in sources if s["n"] in cited]
        other = [s for s in sources if s["n"] not in cited]
        if used:
            with st.expander(f"Sources cited ({len(used)})"):
                for s in used:
                    source_block(s)
        if other:
            with st.expander(f"Also retrieved ({len(other)})"):
                for s in other:
                    source_block(s)


def chat_view(api: ApiClient, docs: list[dict]) -> None:
    conv_id = st.session_state.get("conv_id")
    if not conv_id:
        st.title("📚 DocsQA")
        st.info("Upload a document in the sidebar, wait for ✅, then click **New chat**.")
        return

    try:
        conv = api.get_conversation(conv_id)
    except ApiError as e:
        if e.status == 404:
            st.session_state.pop("conv_id", None)
            st.rerun()
        handle_error(e)
        return

    names = {d["id"]: d["filename"] for d in docs}
    st.header(conv["title"])
    if conv["document_id"] is None:
        st.caption("Searching across all your documents")
    else:
        st.caption(f"Searching in: {names.get(conv['document_id'], 'a document')}")

    for m in conv["messages"]:
        render_message(m)

    prompt = st.chat_input("Ask about your documents")
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Searching your documents..."):
                try:
                    api.send_message(conv_id, prompt)
                except ApiError as e:
                    handle_error(e)
                    return
        st.rerun()  # reload the saved history, now including the new answer


# ---------- entry point ----------
def main() -> None:
    st.session_state.setdefault("uploader_key", 0)
    if "token" not in st.session_state:
        auth_screen()
        return

    api = client()
    try:
        docs = api.list_documents()
    except ApiError as e:
        handle_error(e)
        return

    st.session_state.has_processing = any(d["status"] == "processing" for d in docs)
    sidebar(api, docs)
    chat_view(api, docs)


main()