
import streamlit as st
import httpx
import io
import os
import uuid
import mimetypes
from urllib.parse import quote
from google import genai
from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook

# =====================================
# PAGE SETTINGS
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
# SECRETS
# =====================================

def get_secret(name):
    try:
        value = st.secrets.get(name, "")
        if value:
            return str(value)
    except Exception:
        pass

    return os.getenv(name, "")


# =====================================
# PASSWORD LOGIN
# =====================================

password = get_secret("APP_PASSWORD")

if password:
    if not st.session_state.get("logged_in", False):
        st.subheader("🔐 AYUB AI Login")

        entered = st.text_input(
            "Enter Password",
            type="password"
        )

        if st.button("Login"):
            if entered == password:
                st.session_state.logged_in = True
                st.rerun()
            else:
                st.error("Incorrect Password")

        st.stop()

# =====================================
# SUPABASE CONFIGURATION
# =====================================

def get_supabase_config():

    url = get_secret("SUPABASE_URL").rstrip("/")
    key = get_secret("SUPABASE_KEY")

    if not url or not key:
        raise ValueError("Supabase Secrets missing.")

    if "/rest/v1" in url or "/storage/v1" in url:
        raise ValueError(
            "SUPABASE_URL must be the base Project URL only."
        )

    return url, key



def storage_request(method, endpoint, **kwargs):

    url, key = get_supabase_config()

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}"
    }

    if "headers" in kwargs:
        headers.update(kwargs.pop("headers"))

    full_url = url + "/storage/v1" + endpoint

    try:
        response = httpx.request(
            method,
            full_url,
            headers=headers,
            timeout=60,
            **kwargs
        )

        if response.status_code >= 400:
            raise RuntimeError(
                f"HTTP: {response.status_code}\n"
                f"URL: {response.request.url}\n"
                f"METHOD: {response.request.method}\n"
                f"CONTENT TYPE: {response.headers.get('content-type')}\n"
                f"RESPONSE: {response.text[:1000]}"
            )

        return response

    except httpx.RequestError as e:
        raise RuntimeError(
            f"Supabase Network Error: {str(e)}"
        )



# =====================================
# FILE NAME
# =====================================

def make_safe_name(file_name):

    name = os.path.basename(file_name)

    return (
        uuid.uuid4().hex[:10]
        + "_"
        + name.replace(" ", "_")
    )


# =====================================
# UPLOAD FILE
# =====================================

def upload_to_library(file_name, file_bytes):

    safe_name = make_safe_name(file_name)

    mime_type, _ = mimetypes.guess_type(file_name)

    if not mime_type:
        mime_type = "application/octet-stream"

    encoded_name = quote(safe_name, safe="/")

    response = storage_request(
        "POST",
        f"/object/{BUCKET_NAME}/{encoded_name}",
        content=file_bytes,
        headers={
            "Content-Type": mime_type,
            "x-upsert": "true",
            "cache-control": "3600"
        }
    )

    return safe_name


# =====================================
# LIST LIBRARY
# =====================================

def get_library_files():

    response = storage_request(
        "POST",
        f"/object/list/{BUCKET_NAME}",
        json={
            "prefix": "",
            "limit": 100,
            "offset": 0,
            "sortBy": {
                "column": "name",
                "order": "asc"
            }
        }
    )

    return response.json()


# =====================================
# DOWNLOAD FILE
# =====================================

def download_from_library(file_name):

    encoded_name = quote(file_name, safe="/")

    response = storage_request(
        "GET",
        f"/object/{BUCKET_NAME}/{encoded_name}"
    )

    return response.content


# =====================================
# DELETE FILE
# =====================================

def delete_from_library(file_name):

    response = storage_request(
        "DELETE",
        f"/object/{BUCKET_NAME}",
        json={
            "prefixes": [file_name]
        }
    )

    return response


# =====================================
# READ DOCUMENT
# =====================================

def read_document(file_name, file_bytes):

    ext = os.path.splitext(file_name)[1].lower()

    text = ""

    try:

        if ext == ".pdf":

            pdf = PdfReader(io.BytesIO(file_bytes))

            for page in pdf.pages:
                text += (page.extract_text() or "") + "\n"

        elif ext == ".docx":

            doc = Document(io.BytesIO(file_bytes))

            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"

            for table in doc.tables:
                for row in table.rows:
                    text += " | ".join(
                        cell.text for cell in row.cells
                    ) + "\n"

        elif ext == ".xlsx":

            workbook = load_workbook(
                io.BytesIO(file_bytes),
                data_only=True
            )

            for sheet in workbook.worksheets:

                text += f"\nSheet: {sheet.title}\n"

                for row in sheet.iter_rows(values_only=True):

                    text += " | ".join(
                        str(cell) if cell is not None else ""
                        for cell in row
                    ) + "\n"

        elif ext == ".txt":

            text = file_bytes.decode(
                "utf-8",
                errors="replace"
            )

        else:
            raise ValueError("Unsupported file format.")

        return text[:MAX_CONTEXT_CHARS]

    except Exception as e:
        raise RuntimeError(
            f"Document Reading Error: {str(e)}"
        )


# =====================================
# GEMINI AI
# =====================================

def ask_ai(prompt):

    key = get_secret("GEMINI_API_KEY")

    if not key:
        raise ValueError("GEMINI_API_KEY missing.")

    client = genai.Client(api_key=key)

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt
    )

    return response.text or "No response received."


# =====================================
# SESSION STATE
# =====================================

if "messages" not in st.session_state:
    st.session_state.messages = []

if "library_context" not in st.session_state:
    st.session_state.library_context = ""


# =====================================
# MAIN TABS
# =====================================

tab1, tab2, tab3 = st.tabs([
    "💬 AI CHAT",
    "📤 UPLOAD DOCUMENT",
    "📚 MY LIBRARY"
])


# =====================================
# TAB 1: AI CHAT
# =====================================

with tab1:

    st.subheader("Ask AYUB AI")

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

        history = ""

        for msg in st.session_state.messages[-10:-1]:
            history += (
                msg["role"] + ": "
                + msg["content"] + "\n"
            )

        prompt = f"""
You are AYUB AI, a helpful personal assistant.

Answer in the language used by the user.
Give clear and accurate answers.

DOCUMENT CONTEXT:
{st.session_state.library_context}

PREVIOUS CONVERSATION:
{history}

USER QUESTION:
{question}
"""

        with st.chat_message("assistant"):

            with st.spinner("AYUB AI is thinking..."):

                try:
                    answer = ask_ai(prompt)
                    st.markdown(answer)

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                except Exception as e:
                    st.error(f"AI Error: {str(e)}")


    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()


# =====================================
# TAB 2: UPLOAD DOCUMENT
# =====================================

with tab2:

    st.subheader("Upload to My Library")

    uploaded_file = st.file_uploader(
        "Select PDF, Word, Excel or TXT",
        type=["pdf", "docx", "xlsx", "txt"]
    )

    if uploaded_file:

        st.write("File:", uploaded_file.name)

        if st.button("Save to My Library"):

            try:

                file_bytes = uploaded_file.getvalue()

                with st.spinner("Uploading..."):

                    saved_name = upload_to_library(
                        uploaded_file.name,
                        file_bytes
                    )

                st.success("File saved successfully!")

                st.write("Saved name:", saved_name)

            except Exception as e:

                st.error("Upload Failed")
                st.exception(e)


# =====================================
# TAB 3: MY LIBRARY
# =====================================

with tab3:

    st.subheader("📚 My Document Library")

    if st.button("Refresh Library"):

        st.session_state.refresh_library = True

    try:

        files = get_library_files()

        if not files:

            st.info("Your library is empty.")

        else:

            file_names = [
                item["name"]
                for item in files
                if item.get("name")
            ]

            if not file_names:

                st.info("No documents found.")

            else:

                selected_file = st.selectbox(
                    "Select a document",
                    file_names
                )

                col1, col2 = st.columns(2)

                with col1:

                    if st.button("📖 Read & Ask AI"):

                        try:

                            with st.spinner("Reading document..."):

                                data = download_from_library(
                                    selected_file
                                )

                                document_text = read_document(
                                    selected_file,
                                    data
                                )

                                st.session_state.library_context = (
                                    document_text
                                )

                            st.success(
                                "Document loaded! Now ask questions in AI CHAT."
                            )

                        except Exception as e:

                            st.error("Document Reading Failed")
                            st.exception(e)

                with col2:

                    if st.button("🗑️ Delete Document"):

                        try:

                            delete_from_library(selected_file)

                            st.success("Document deleted.")

                            st.rerun()

                        except Exception as e:

                            st.error("Delete Failed")
                            st.exception(e)

                st.divider()

                st.write("**Documents in Library:**")

                for name in file_names:
                    st.write("📄", name)

    except Exception as e:

        st.error("Library List Error")
        st.exception(e)


# =====================================
# FOOTER
# =====================================

st.divider()

st.caption("🤖 AYUB AI | Personal AI Assistant")
