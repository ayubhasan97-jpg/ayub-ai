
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


# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")


# ---------------- CONFIGURATION ----------------

BUCKET_NAME = "ayub-ai-library"
MODEL = "gemini-2.5-flash"


# ---------------- SESSION STATE ----------------

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "messages" not in st.session_state:
    st.session_state.messages = []

if "document_context" not in st.session_state:
    st.session_state.document_context = ""


# ---------------- SECRETS ----------------

def get_secret(name):
    try:
        return st.secrets[name]
    except Exception:
        return None


# ---------------- LOGIN ----------------

APP_PASSWORD = get_secret("APP_PASSWORD")

if not APP_PASSWORD:
    st.error("APP_PASSWORD Streamlit Secrets में नहीं मिली।")
    st.stop()

if not st.session_state.logged_in:

    st.subheader("🔐 AYUB AI Login")

    entered_password = st.text_input(
        "Enter Password",
        type="password"
    )

    if st.button("Login", type="primary"):
        if entered_password == APP_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("गलत Password।")

    st.stop()


# ---------------- SUPABASE CONNECTION ----------------

@st.cache_resource
def get_supabase_client():
    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_KEY")

    if not url or not key:
        raise ValueError(
            "SUPABASE_URL या SUPABASE_KEY Streamlit Secrets में नहीं मिली।"
        )

    return create_client(url, key)


try:
    supabase = get_supabase_client()
except Exception as e:
    st.error("Supabase Connection Error")
    st.caption(str(e))
    st.stop()


# ---------------- GEMINI CONNECTION ----------------

def get_ai_client():
    api_key = get_secret("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY नहीं मिली।")

    return genai.Client(api_key=api_key)


# ---------------- DOCUMENT READER ----------------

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
                paragraph.text for paragraph in doc.paragraphs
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

            return "यह File Format Supported नहीं है।"

    except Exception as e:

        return "Document पढ़ने में समस्या: " + str(e)


# ---------------- UPLOAD TO SUPABASE ----------------

def upload_to_library(file_name, file_bytes):

    safe_name = os.path.basename(file_name)
    unique_name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}_{safe_name}"

    mime_type, _ = mimetypes.guess_type(safe_name)

    if not mime_type:
        mime_type = "application/octet-stream"

    result = supabase.storage.from_(BUCKET_NAME).upload(
        path=unique_name,
        file=file_bytes,
        file_options={
            "content-type": mime_type,
            "upsert": "false"
        }
    )

    return unique_name


# ---------------- LIST LIBRARY FILES ----------------

def get_library_files():

    result = supabase.storage.from_(BUCKET_NAME).list()

    return result or []


# ---------------- DOWNLOAD FROM LIBRARY ----------------

def download_from_library(file_name):

    result = supabase.storage.from_(BUCKET_NAME).download(file_name)

    return bytes(result)


# ---------------- SIDEBAR ----------------

with st.sidebar:

    st.header("⚙️ Settings")

    st.success("Supabase Connected")

    if st.button("Logout"):

        st.session_state.logged_in = False
        st.session_state.messages = []
        st.session_state.document_context = ""

        st.rerun()

    st.divider()

    st.write("📚 AYUB AI Private Library")

    st.caption("Your documents are stored in Supabase.")

    if st.button("Clear Chat"):

        st.session_state.messages = []
        st.rerun()


# ---------------- MAIN TABS ----------------

tab_chat, tab_upload, tab_library = st.tabs([
    "💬 AI Chat",
    "📤 Upload Documents",
    "📚 My Library"
])


# ---------------- AI CHAT ----------------

with tab_chat:

    st.subheader("Ask AYUB AI")

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input(
        "अपना सवाल यहाँ लिखें..."
    )

    if question:

        st.session_state.messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):

            with st.spinner("AYUB AI सोच रहा है..."):

                try:

                    client = get_ai_client()

                    history = st.session_state.messages[-8:]

                    conversation = "\n".join(
                        f'{m["role"]}: {m["content"]}'
                        for m in history
                    )

                    document_context = (
                        st.session_state.document_context[:25000]
                    )

                    prompt = f"""
You are AYUB AI, a helpful personal AI assistant.

Answer in the same language as the user.

Explain clearly and accurately.

For Chemistry questions:
- Use correct scientific terminology.
- Give balanced chemical equations.
- Explain numericals step by step.
- Use examples suitable for Class 11 and 12 students.

DOCUMENT CONTEXT:
{document_context}

CONVERSATION:
{conversation}

Now give the next assistant response.
"""

                    response = client.models.generate_content(
                        model=MODEL,
                        contents=prompt
                    )

                    answer = response.text or "उत्तर नहीं मिल पाया।"

                    st.markdown(answer)

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                except Exception as e:

                    st.error("AI Error")
                    st.caption(str(e))


# ---------------- UPLOAD DOCUMENTS ----------------

with tab_upload:

    st.subheader("📤 Upload Documents")

    st.write(
        "PDF, Word, Excel और TXT Files अपनी Private Library में Save करें।"
    )

    uploaded_file = st.file_uploader(
        "अपनी File चुनें",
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

                if content and not content.startswith(
                    "Document पढ़ने में समस्या"
                ):

                    st.session_state.document_context = content

                    st.success(
                        "Document पढ़ लिया गया। अब Chat में सवाल पूछें।"
                    )

                else:

                    st.error(content)

        with col2:

            if st.button("☁️ Save to My Library"):

                try:

                    saved_path = upload_to_library(
                        uploaded_file.name,
                        file_bytes
                    )

                    st.success(
                        "File आपकी AYUB AI Library में Save हो गई।"
                    )

                    st.write("Saved File:", saved_path)

                except Exception as e:

                    st.error("Upload Error")
                    st.caption(str(e))


# ---------------- MY LIBRARY ----------------

with tab_library:

    st.subheader("📚 My Private Library")

    if st.button("🔄 Refresh Library"):

        st.rerun()

    try:

        files = get_library_files()

        if not files:

            st.info("आपकी Library अभी खाली है।")

        else:

            file_names = [
                item["name"]
                for item in files
                if item.get("name")
            ]

            if file_names:

                selected_file = st.selectbox(
                    "अपनी Library से Document चुनें",
                    file_names
                )

                if st.button("📖 Open Document with AI"):

                    with st.spinner("Document खोला जा रहा है..."):

                        try:

                            file_bytes = download_from_library(
                                selected_file
                            )

                            content = read_document(
                                selected_file,
                                file_bytes
                            )

                            if content and not content.startswith(
                                "Document पढ़ने में समस्या"
                            ):

                                st.session_state.document_context = content

                                st.success(
                                    "Document AI में Load हो गया। "
                                    "अब AI Chat में सवाल पूछें।"
                                )

                            else:

                                st.error(content)

                        except Exception as e:

                            st.error("Download Error")
                            st.caption(str(e))

                st.divider()

                st.write("### आपके Saved Documents")

                for name in file_names:
                    st.write("📄 " + name)

    except Exception as e:

        st.error("Library Load Error")
        st.caption(str(e))


# ---------------- FOOTER ----------------

st.divider()

st.caption(
    "AYUB AI | Personal AI Assistant"
)
