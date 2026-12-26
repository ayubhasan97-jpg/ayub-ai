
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


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")


# ==========================================
# CONFIGURATION
# ==========================================

BUCKET_NAME = "ayub-ai-library"
MODEL="gemini-3.5-flash-lite"

MAX_CONTEXT_CHARS = 25000


# ==========================================
# SESSION STATE
# ==========================================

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


# ==========================================
# READ SECRETS
# ==========================================

def get_secret(name):

    try:
        return st.secrets[name]
    except Exception:
        return None


# ==========================================
# LOGIN
# ==========================================

APP_PASSWORD = get_secret("APP_PASSWORD")

if not APP_PASSWORD:
    st.error("APP_PASSWORD Streamlit Secrets में नहीं मिली।")
    st.stop()

if not st.session_state.logged_in:

    st.subheader("🔐 AYUB AI Login")

    password = st.text_input(
        "Enter Your Password",
        type="password"
    )

    if st.button("Login", type="primary"):

        if password == APP_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Wrong Password")

    st.stop()


# ==========================================
# SUPABASE CONNECTION
# ==========================================

@st.cache_resource
def get_supabase_client():

    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_KEY")

    if not url or not key:
        raise ValueError(
            "SUPABASE_URL या SUPABASE_KEY उपलब्ध नहीं है।"
        )

    return create_client(url, key)


try:

    supabase = get_supabase_client()

except Exception as e:

    st.error("Supabase Connection Error")
    st.code(str(e))
    st.stop()


# ==========================================
# GEMINI CONNECTION
# ==========================================

def get_ai_client():

    api_key = get_secret("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY नहीं मिली।")

    return genai.Client(api_key=api_key)


# ==========================================
# DOCUMENT READER
# ==========================================

def read_document(file_name, file_bytes):

    extension = os.path.splitext(file_name)[1].lower()

    try:

        if extension == ".pdf":

            reader = PdfReader(io.BytesIO(file_bytes))

            pages = []

            for page in reader.pages:
                pages.append(page.extract_text() or "")

            return "\n".join(pages)

        elif extension == ".docx":

            doc = Document(io.BytesIO(file_bytes))

            return "\n".join(
                paragraph.text
                for paragraph in doc.paragraphs
            )

        elif extension == ".xlsx":

            workbook = load_workbook(
                io.BytesIO(file_bytes),
                data_only=True
            )

            output = []

            for sheet in workbook.worksheets:

                output.append("Sheet: " + sheet.title)

                for row in sheet.iter_rows(values_only=True):

                    output.append(
                        " | ".join(
                            str(cell) if cell is not None else ""
                            for cell in row
                        )
                    )

            return "\n".join(output)

        elif extension == ".txt":

            return file_bytes.decode(
                "utf-8",
                errors="replace"
            )

        else:

            return "Unsupported file format."

    except Exception as e:

        return "Document Reading Error: " + str(e)


# ==========================================
# UPLOAD DOCUMENT TO SUPABASE
# ==========================================

def upload_to_library(file_name, file_bytes):

    safe_name = os.path.basename(file_name)

    unique_name = (
        str(int(time.time()))
        + "_"
        + uuid.uuid4().hex[:8]
        + "_"
        + safe_name
    )

    mime_type, _ = mimetypes.guess_type(safe_name)

    if not mime_type:
        mime_type = "application/octet-stream"

    result = supabase.storage.from_(BUCKET_NAME).upload(
        path=unique_name,
        file=file_bytes,
        file_options={
            "content-type": mime_type,
            "cache-control": "3600",
            "upsert": "false"
        }
    )

    return unique_name


# ==========================================
# GET LIBRARY DOCUMENTS
# ==========================================

def get_library_files():

    result = supabase.storage.from_(BUCKET_NAME).list()

    return result or []


# ==========================================
# DOWNLOAD DOCUMENT
# ==========================================

def download_from_library(file_name):

    result = supabase.storage.from_(BUCKET_NAME).download(
        file_name
    )

    return bytes(result)


# ==========================================
# DELETE DOCUMENT
# ==========================================

def delete_from_library(file_name):

    result = supabase.storage.from_(BUCKET_NAME).remove(
        [file_name]
    )

    return result


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    st.header("⚙️ AYUB AI Settings")

    st.success("AI Assistant Active")

    st.info("Supabase Library Connected")

    if st.button("Logout"):

        st.session_state.logged_in = False
        st.session_state.messages = []
        st.session_state.document_context = ""
        st.session_state.document_name = ""

        st.rerun()

    st.divider()

    if st.button("Clear Chat"):

        st.session_state.messages = []

        st.rerun()

    if st.button("Clear Loaded Document"):

        st.session_state.document_context = ""
        st.session_state.document_name = ""

        st.success("Document Context Cleared")


# ==========================================
# MAIN TABS
# ==========================================

tab1, tab2, tab3 = st.tabs([
    "💬 AI CHAT",
    "📤 UPLOAD DOCUMENT",
    "📚 MY LIBRARY"
])


# ==========================================
# AI CHAT
# ==========================================

with tab1:

    st.subheader("💬 Ask AYUB AI")

    if st.session_state.document_name:

        st.success(
            "Loaded Document: "
            + st.session_state.document_name
        )

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

    question = st.chat_input(
        "Ask anything..."
    )

    if question:

        st.session_state.messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):

            with st.spinner("AYUB AI is thinking..."):

                try:

                    client = get_ai_client()

                    history = st.session_state.messages[-8:]

                    conversation = "\n".join(
                        f'{m["role"]}: {m["content"]}'
                        for m in history
                    )

                    context = (
                        st.session_state.document_context[
                            :MAX_CONTEXT_CHARS
                        ]
                    )

                    prompt = f"""
You are AYUB AI, a helpful personal AI assistant.

Answer in the same language as the user.

Explain concepts clearly and accurately.

For Chemistry:
- Use correct scientific terminology.
- Give balanced chemical equations.
- Explain numerical problems step by step.
- Give examples suitable for Class 11 and Class 12.
- Help teachers prepare notes, questions and worksheets.

LOADED DOCUMENT:
{context}

CONVERSATION:
{conversation}

Now provide the next assistant response.
"""

                    response = client.models.generate_content(
                        model=MODEL,
                        contents=prompt
                    )

                    answer = (
                        response.text
                        or "Sorry, answer नहीं मिल पाया।"
                    )

                    st.markdown(answer)

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                except Exception as e:

                    st.error("AI Error")
                    st.code(str(e))


# ==========================================
# UPLOAD DOCUMENT
# ==========================================

with tab2:

    st.subheader("📤 Save Documents to AYUB AI Library")

    uploaded_file = st.file_uploader(
        "Select PDF, Word, Excel or TXT",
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

        # READ DOCUMENT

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

                    st.session_state.document_name = (
                        uploaded_file.name
                    )

                    st.success(
                        "Document AI में Load हो गया।"
                    )

        # SAVE DOCUMENT

        with col2:

            if st.button(
                "☁️ Save to My Library",
                type="primary"
            ):

                try:

                    with st.spinner(
                        "Saving document to Library..."
                    ):

                        saved_name = upload_to_library(
                            uploaded_file.name,
                            file_bytes
                        )

                    st.success(
                        "Document Successfully Saved!"
                    )

                    st.write("Saved File:", saved_name)

                    st.session_state.library_files = []

                except Exception as e:

                    st.error("Upload Failed")

                    st.code(str(e))

                    st.info(
                        "Bucket name, Storage permissions और "
                        "Supabase configuration जाँचें।"
                    )


# ==========================================
# MY LIBRARY
# ==========================================

with tab3:

    st.subheader("📚 AYUB AI Private Library")

    if st.button("🔄 Refresh Library"):

        st.session_state.library_files = []

    try:

        if not st.session_state.library_files:

            st.session_state.library_files = (
                get_library_files()
            )

        files = st.session_state.library_files

        if not files:

            st.info(
                "आपकी Library अभी खाली है।"
            )

        else:

            file_names = [
                item["name"]
                for item in files
                if item.get("name")
            ]

            if file_names:

                selected_file = st.selectbox(
                    "Select Your Document",
                    file_names
                )

                col1, col2 = st.columns(2)

                with col1:

                    if st.button(
                        "📖 Open with AI",
                        type="primary"
                    ):

                        with st.spinner(
                            "Opening Document..."
                        ):

                            try:

                                data = download_from_library(
                                    selected_file
                                )

                                content = read_document(
                                    selected_file,
                                    data
                                )

                                if content.startswith(
                                    "Document Reading Error"
                                ):

                                    st.error(content)

                                else:

                                    st.session_state.document_context = (
                                        content
                                    )

                                    st.session_state.document_name = (
                                        selected_file
                                    )

                                    st.success(
                                        "Document AI में Load हो गया। "
                                        "अब AI Chat में सवाल पूछें।"
                                    )

                            except Exception as e:

                                st.error("Download Error")
                                st.code(str(e))

                with col2:

                    if st.button("🗑️ Delete Document"):

                        try:

                            delete_from_library(selected_file)

                            st.success(
                                "Document Deleted Successfully."
                            )

                            st.session_state.library_files = []

                            if (
                                st.session_state.document_name
                                == selected_file
                            ):

                                st.session_state.document_context = ""
                                st.session_state.document_name = ""

                            st.rerun()

                        except Exception as e:

                            st.error("Delete Error")
                            st.code(str(e))

                st.divider()

                st.write("### Saved Documents")

                for item in files:

                    if item.get("name"):

                        st.write(
                            "📄 " + item["name"]
                        )

    except Exception as e:

        st.error("Library Error")
        st.code(str(e))


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "🤖 AYUB AI | Your Personal AI Assistant"
)
def upload_to_library(file_name, file_bytes):
    safe_name = os.path.basename(file_name)

    unique_name = (
        str(int(time.time()))
        + "_"
        + uuid.uuid4().hex[:8]
        + "_"
        + safe_name
    )

    mime_type, _ = mimetypes.guess_type(safe_name)

    if not mime_type:
        mime_type = "application/octet-stream"

    result = supabase.storage.from_(BUCKET_NAME).upload(
        path=unique_name,
        file=file_bytes,
        file_options={
            "content-type": mime_type,
            "cache-control": "3600",
            "upsert": "false"
        }
    )

    return unique_name
