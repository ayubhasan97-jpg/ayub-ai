
import streamlit as st
import io
import os
import time
import uuid
import mimetypes

from google import genai
from supabase import create_client

from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook


# =====================================
# PAGE CONFIG
# =====================================

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")

BUCKET_NAME = "ayub-ai-library"
MODEL = "gemini-3.5-flash-lite"
MAX_CONTEXT_CHARS = 25000


# =====================================
# SESSION
# =====================================

defaults = {
    "logged_in": False,
    "messages": [],
    "document_context": "",
    "document_name": "",
    "library_files": []
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# =====================================
# SECRETS
# =====================================

def get_secret(name):
    return st.secrets.get(name, None)


# =====================================
# LOGIN
# =====================================

APP_PASSWORD = get_secret("APP_PASSWORD")

if not APP_PASSWORD:
    st.error("APP_PASSWORD missing in Secrets.")
    st.stop()

if not st.session_state.logged_in:

    st.subheader("🔐 Login")

    password = st.text_input(
        "Enter Password",
        type="password"
    )

    if st.button("Login"):

        if password == APP_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Incorrect Password")

    st.stop()


# =====================================
# SUPABASE
# =====================================

@st.cache_resource
def get_supabase():

    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_KEY")

    if not url or not key:
        raise ValueError("Supabase Secrets missing.")

    return create_client(url, key)


try:
    supabase = get_supabase()
except Exception as e:
    st.error("Supabase Connection Error")
    st.code(str(e))
    st.stop()


# =====================================
# GEMINI
# =====================================

def get_ai():

    key = get_secret("GEMINI_API_KEY")

    if not key:
        raise ValueError("GEMINI_API_KEY missing.")

    return genai.Client(api_key=key)


# =====================================
# DOCUMENT READER
# =====================================

def read_document(file_name, file_bytes):

    ext = os.path.splitext(file_name)[1].lower()

    try:

        if ext == ".pdf":

            reader = PdfReader(io.BytesIO(file_bytes))

            return "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

        elif ext == ".docx":

            doc = Document(io.BytesIO(file_bytes))

            return "\n".join(
                p.text for p in doc.paragraphs
            )

        elif ext == ".xlsx":

            wb = load_workbook(
                io.BytesIO(file_bytes),
                data_only=True
            )

            output = []

            for sheet in wb.worksheets:

                output.append("Sheet: " + sheet.title)

                for row in sheet.iter_rows(values_only=True):

                    output.append(
                        " | ".join(
                            str(cell) if cell is not None else ""
                            for cell in row
                        )
                    )

            return "\n".join(output)

        elif ext == ".txt":

            return file_bytes.decode(
                "utf-8",
                errors="replace"
            )

        return "Unsupported file format."

    except Exception as e:
        return "Document Reading Error: " + str(e)


# =====================================
# FILE NAME
# =====================================

def make_safe_name(file_name):

    name = os.path.basename(file_name)

    name = name.replace("/", "_").replace("\\", "_")

    return (
        str(int(time.time()))
        + "_"
        + uuid.uuid4().hex[:8]
        + "_"
        + name
    )


# =====================================
# UPLOAD
# =====================================


def upload_to_library(file_name, file_bytes):

    safe_name = make_safe_name(file_name)

    mime_type, _ = mimetypes.guess_type(file_name)

    if not mime_type:
        mime_type = "application/octet-stream"

    try:
        result = supabase.storage.from_(BUCKET_NAME).upload(
            path=safe_name,
            file=file_bytes,
            file_options={
                "content-type": mime_type,
                "cache-control": "3600",
                "upsert": "false"
            }
        )

        return safe_name

    except Exception as e:
        raise RuntimeError(
            f"Upload API Error: {type(e).__name__}: {e}"
        )


    except Exception as e:

        raise RuntimeError(
            "Supabase Upload Failed: " + str(e)
        )


# =====================================
# LIST FILES
# =====================================

def get_library_files():

    try:

        return supabase.storage.from_(
            BUCKET_NAME
        ).list()

    except Exception as e:

        raise RuntimeError(
            "Library List Error: " + str(e)
        )


# =====================================
# DOWNLOAD
# =====================================

def download_from_library(file_name):

    try:

        result = supabase.storage.from_(
            BUCKET_NAME
        ).download(file_name)

        return bytes(result)

    except Exception as e:

        raise RuntimeError(
            "Download Failed: " + str(e)
        )


# =====================================
# DELETE
# =====================================

def delete_from_library(file_name):

    try:

        return supabase.storage.from_(
            BUCKET_NAME
        ).remove([file_name])

    except Exception as e:

        raise RuntimeError(
            "Delete Failed: " + str(e)
        )


# =====================================
# SIDEBAR
# =====================================

with st.sidebar:

    st.header("⚙️ AYUB AI")

    st.success("AI Assistant Active")

    if st.button("Logout"):

        st.session_state.logged_in = False
        st.session_state.messages = []
        st.session_state.document_context = ""
        st.session_state.document_name = ""

        st.rerun()

    if st.button("Clear Chat"):

        st.session_state.messages = []
        st.rerun()

    if st.button("Clear Loaded Document"):

        st.session_state.document_context = ""
        st.session_state.document_name = ""

        st.success("Document cleared.")


# =====================================
# TABS
# =====================================

tab1, tab2, tab3 = st.tabs([
    "💬 AI CHAT",
    "📤 UPLOAD DOCUMENT",
    "📚 MY LIBRARY"
])


# =====================================
# AI CHAT
# =====================================

with tab1:

    st.subheader("Ask AYUB AI")

    if st.session_state.document_name:

        st.success(
            "Loaded: " + st.session_state.document_name
        )

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask anything...")

    if question:

        st.session_state.messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):

            try:

                with st.spinner("Thinking..."):

                    client = get_ai()

                    history = st.session_state.messages[-8:]

                    conversation = "\n".join(
                        f'{m["role"]}: {m["content"]}'
                        for m in history
                    )

                    context = st.session_state.document_context[
                        :MAX_CONTEXT_CHARS
                    ]

                    prompt = f"""
You are AYUB AI, a helpful personal assistant.

Answer in the same language as the user.

For Chemistry, explain concepts accurately
with equations and step-by-step solutions.

DOCUMENT:
{context}

CONVERSATION:
{conversation}

Answer the user's latest question.
"""

                    response = client.models.generate_content(
                        model=MODEL,
                        contents=prompt
                    )

                    answer = (
                        response.text
                        or "No answer received."
                    )

                    st.markdown(answer)

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer
                    })

            except Exception as e:

                st.error("AI Error")
                st.code(str(e))


# =====================================
# UPLOAD DOCUMENT
# =====================================

with tab2:

    st.subheader("📤 Upload to My Library")

    uploaded_file = st.file_uploader(
        "Select Document",
        type=["pdf", "docx", "xlsx", "txt"]
    )

    if uploaded_file:

        file_bytes = uploaded_file.getvalue()

        st.write("File:", uploaded_file.name)

        st.write(
            "Size:",
            round(len(file_bytes) / 1024, 2),
            "KB"
        )

        col1, col2 = st.columns(2)

        with col1:

            if st.button("📖 Read with AI"):

                content = read_document(
                    uploaded_file.name,
                    file_bytes
                )

                if content.startswith("Document Reading Error"):

                    st.error(content)

                else:

                    st.session_state.document_context = content
                    st.session_state.document_name = uploaded_file.name

                    st.success("Document loaded into AI.")


        with col2:

            if st.button(
                "☁️ Save to My Library",
                type="primary"
            ):

                try:

                    with st.spinner("Uploading..."):

                        saved_name = upload_to_library(
                            uploaded_file.name,
                            file_bytes
                        )

                    st.success("Document saved successfully!")

                    st.write("Saved as:", saved_name)

                    st.session_state.library_files = []

                except Exception as e:

                    st.error("UPLOAD FAILED")
                    st.exception(e)


# =====================================
# MY LIBRARY
# =====================================

with tab3:

    st.subheader("📚 Private Document Library")

    if st.button("🔄 Refresh Library"):

        st.session_state.library_files = []

    try:

        if not st.session_state.library_files:

            st.session_state.library_files = get_library_files()

        files = st.session_state.library_files or []

        file_names = [
            item["name"]
            for item in files
            if item.get("name")
        ]

        if not file_names:

            st.info("Your library is empty.")

        else:

            selected_file = st.selectbox(
                "Select Document",
                file_names
            )

            col1, col2 = st.columns(2)

            with col1:

                if st.button("📖 Open with AI"):

                    try:

                        with st.spinner("Downloading..."):

                            data = download_from_library(
                                selected_file
                            )

                            content = read_document(
                                selected_file,
                                data
                            )

                        if content.startswith("Document Reading Error"):

                            st.error(content)

                        else:

                            st.session_state.document_context = content
                            st.session_state.document_name = selected_file

                            st.success(
                                "Document loaded. Ask questions in AI Chat."
                            )

                    except Exception as e:

                        st.error("DOWNLOAD ERROR")
                        st.exception(e)

            with col2:

                if st.button("🗑️ Delete Document"):

                    try:

                        delete_from_library(selected_file)

                        st.success("Document deleted.")

                        st.session_state.library_files = []

                        if st.session_state.document_name == selected_file:

                            st.session_state.document_name = ""
                            st.session_state.document_context = ""

                        st.rerun()

                    except Exception as e:

                        st.error("DELETE ERROR")
                        st.exception(e)

            st.divider()

            st.write("### Saved Documents")

            for name in file_names:
                st.write("📄 " + name)

    except Exception as e:

        st.error("LIBRARY ERROR")
        st.exception(e)


# =====================================
# FOOTER
# =====================================

st.divider()
st.caption("🤖 AYUB AI | Your Personal AI Assistant")
