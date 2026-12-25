
import streamlit as st
import io
import time

from google import genai
from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook

from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from googleapiclient.http import MediaIoBaseDownload


# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal Digital Assistant")


# ---------------- SECRETS ----------------

try:
    APP_PASSWORD = st.secrets["APP_PASSWORD"]
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
    GOOGLE_CLIENT_ID = st.secrets["GOOGLE_CLIENT_ID"]
    GOOGLE_CLIENT_SECRET = st.secrets["GOOGLE_CLIENT_SECRET"]
    DRIVE_FOLDER_ID = st.secrets["DRIVE_FOLDER_ID"]
    GOOGLE_REDIRECT_URI = st.secrets["GOOGLE_REDIRECT_URI"]
except Exception:
    st.error("Streamlit Secrets में जरूरी settings पूरी नहीं हैं।")
    st.stop()

MODEL_NAME = "gemini-3.8-flash"

SCOPES = [
    "https://www.googleapis.com/auth/drive"
]

client = genai.Client(api_key=GEMINI_API_KEY)


# ---------------- LOGIN ----------------

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.subheader("🔐 Login to AYUB AI")
    password = st.text_input("Enter your password", type="password")

    if st.button("Login"):
        if password == APP_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Incorrect password!")

    st.stop()


# ---------------- SESSION DATA ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "document_context" not in st.session_state:
    st.session_state.document_context = ""

if "loaded_drive_file" not in st.session_state:
    st.session_state.loaded_drive_file = ""


# ---------------- GOOGLE OAUTH ----------------

def make_oauth_flow(state=None):
    config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GOOGLE_REDIRECT_URI]
        }
    }

    return Flow.from_client_config(
        config,
        scopes=SCOPES,
        state=state,
        redirect_uri=GOOGLE_REDIRECT_URI
    )


# Handle Google's OAuth callback
auth_code = st.query_params.get("code")
returned_state = st.query_params.get("state")

if auth_code:
    saved_state = st.session_state.get("oauth_state")

    if not saved_state or returned_state != saved_state:
        st.error("Google login session expired. Please connect again.")
        st.query_params.clear()
    else:
        try:
            flow = make_oauth_flow(state=saved_state)
            flow.fetch_token(code=auth_code)

            credentials = flow.credentials
            st.session_state.drive_credentials = credentials

            if credentials.refresh_token:
                st.session_state.new_refresh_token = credentials.refresh_token

            st.session_state.oauth_state = None
            st.query_params.clear()
            st.success("Google account connected!")
            st.rerun()

        except Exception as e:
            st.error("Google authorization failed.")
            st.caption(str(e))


# ---------------- DRIVE CONNECTION ----------------

def get_drive_service():

    # First use credentials from the current login session
    credentials = st.session_state.get("drive_credentials")

    # Otherwise use the saved refresh token from Secrets
    if not credentials:
        refresh_token = st.secrets.get("GOOGLE_REFRESH_TOKEN", "")

        if not refresh_token:
            return None

        credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            scopes=SCOPES
        )

        st.session_state.drive_credentials = credentials

    try:
        if not credentials.valid:
            if credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            else:
                return None

        return build(
            "drive",
            "v3",
            credentials=credentials,
            cache_discovery=False
        )

    except Exception as e:
        st.error("Google Drive connection error.")
        st.caption(str(e))
        return None


# ---------------- FILE READER ----------------

def extract_file_text(file_name, file_bytes, mime_type=""):

    name = file_name.lower()
    file_data = io.BytesIO(file_bytes)

    if name.endswith(".pdf") or mime_type == "application/pdf":
        reader = PdfReader(file_data)
        return "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    if name.endswith(".docx"):
        doc = Document(file_data)
        parts = [p.text for p in doc.paragraphs]

        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(
                    cell.text for cell in row.cells
                ))

        return "\n".join(parts)

    if name.endswith(".xlsx"):
        workbook = load_workbook(
            file_data,
            data_only=True,
            read_only=True
        )
        parts = []

        for sheet in workbook.worksheets:
            parts.append("Sheet: " + sheet.title)

            for row in sheet.iter_rows(values_only=True):
                values = [
                    str(v) if v is not None else ""
                    for v in row
                ]
                if any(values):
                    parts.append(" | ".join(values))

        return "\n".join(parts)

    if name.endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore")

    if mime_type == "application/vnd.google-apps.document":
        return file_bytes.decode("utf-8", errors="ignore")

    if mime_type == "application/vnd.google-apps.spreadsheet":
        return file_bytes.decode("utf-8", errors="ignore")

    return "इस फाइल का format अभी supported नहीं है।"


# ---------------- DRIVE FILE LIST ----------------

def list_drive_files(service):
    result = service.files().list(
        q=f"'{DRIVE_FOLDER_ID}' in parents and trashed=false",
        pageSize=100,
        orderBy="name",
        fields="files(id,name,mimeType,size,modifiedTime)"
    ).execute()

    return result.get("files", [])


# ---------------- DRIVE DOWNLOAD ----------------

def download_drive_file(service, file_id, mime_type):

    if mime_type == "application/vnd.google-apps.document":
        request = service.files().export_media(
            fileId=file_id,
            mimeType="text/plain"
        )

    elif mime_type == "application/vnd.google-apps.spreadsheet":
        request = service.files().export_media(
            fileId=file_id,
            mimeType="text/csv"
        )

    else:
        request = service.files().get_media(fileId=file_id)

    output = io.BytesIO()
    downloader = MediaIoBaseDownload(output, request)

    done = False
    while not done:
        _, done = downloader.next_chunk()

    return output.getvalue()


# ---------------- SIDEBAR ----------------

with st.sidebar:

    st.header("⚙️ AYUB AI Settings")

    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    if st.button("🚪 Logout"):
        st.session_state.logged_in = False
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.subheader("☁️ Google Drive Library")

    drive_service = get_drive_service()

    if drive_service is None:

        st.warning("Google Drive connected नहीं है।")

        if st.button("Connect Google Drive"):
            try:
                flow = make_oauth_flow()
                auth_url, state = flow.authorization_url(
                    access_type="offline",
                    include_granted_scopes="true",
                    prompt="consent"
                )

                st.session_state.oauth_state = state

                st.markdown(
                    f'<a href="{auth_url}" target="_self">'
                    'Google से Connect करने के लिए यहाँ क्लिक करें</a>',
                    unsafe_allow_html=True
                )

            except Exception as e:
                st.error("Google login link नहीं बन पाया।")
                st.caption(str(e))

    else:

        st.success("Google Drive connected!")

        # Upload files to Drive
        st.subheader("📤 Save Documents")

        uploaded_files = st.file_uploader(
            "PDF, DOCX, XLSX या TXT चुनें",
            type=["pdf", "docx", "xlsx", "txt"],
            accept_multiple_files=True,
            key="drive_upload"
        )

        if st.button("Save to Google Drive"):
            if not uploaded_files:
                st.warning("पहले कोई file चुनें।")
            else:
                for file in uploaded_files:
                    try:
                        metadata = {
                            "name": file.name,
                            "parents": [DRIVE_FOLDER_ID]
                        }

                        media = MediaIoBaseUpload(
                            io.BytesIO(file.getvalue()),
                            mimetype=file.type or "application/octet-stream",
                            resumable=True
                        )

                        drive_service.files().create(
                            body=metadata,
                            media_body=media,
                            fields="id,name"
                        ).execute()

                        st.success(file.name + " सेव हो गई।")

                    except Exception as e:
                        st.error(file.name + " सेव नहीं हुई।")
                        st.caption(str(e))

        st.divider()

        # Read existing Drive files
        st.subheader("📚 Read Drive Documents")

        try:
            drive_files = list_drive_files(drive_service)

            if drive_files:

                file_map = {
                    f["id"]: f
                    for f in drive_files
                }

                selected_id = st.selectbox(
                    "Drive से document चुनें",
                    options=list(file_map.keys()),
                    format_func=lambda x: file_map[x]["name"]
                )

                if st.button("Read Selected Document"):
                    selected_file = file_map[selected_id]

                    with st.spinner("Document पढ़ रहा हूँ..."):
                        content = download_drive_file(
                            drive_service,
                            selected_id,
                            selected_file.get("mimeType", "")
                        )

                        text_content = extract_file_text(
                            selected_file["name"],
                            content,
                            selected_file.get("mimeType", "")
                        )

                        st.session_state.document_context = (
                            "DOCUMENT: " + selected_file["name"]
                            + "\n" + text_content[:30000]
                        )

                        st.session_state.loaded_drive_file = (
                            selected_file["name"]
                        )

                    st.success("Document AI में लोड हो गया!")

            else:
                st.info("AYUB AI LIBRARY folder अभी खाली है।")

        except Exception as e:
            st.error("Drive files नहीं पढ़ पाए।")
            st.caption(str(e))

    if st.session_state.loaded_drive_file:
        st.caption(
            "AI में loaded: " + st.session_state.loaded_drive_file
        )

    st.divider()
    st.caption("AYUB AI | Personal Assistant")


# ---------------- CHAT ----------------

st.subheader("💬 Chat with AYUB AI")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# ---------------- GEMINI RESPONSE ----------------

def get_ai_response(prompt):

    history = st.session_state.messages[-8:]

    conversation = "\n".join(
        ("User: " if m["role"] == "user" else "Assistant: ")
        + m["content"]
        for m in history
    )

    document_text = st.session_state.document_context

    final_prompt = f"""
You are AYUB AI, a helpful personal assistant.

Answer clearly and accurately.
Use the same language as the user.
If a document is loaded, answer document questions using it.
Do not invent information that is not in the document.
If the answer is not present, say so.

LOADED DOCUMENT:
{document_text[:30000]}

RECENT CHAT:
{conversation}

NEW QUESTION:
{prompt}

ANSWER:
"""

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=final_prompt
            )

            if response and response.text:
                return response.text

            raise Exception("Empty response from Gemini.")

        except Exception as e:
            error_text = str(e).upper()

            temporary = any(
                code in error_text
                for code in [
                    "503", "UNAVAILABLE",
                    "429", "RESOURCE_EXHAUSTED",
                    "500"
                ]
            )

            if temporary and attempt == 0:
                time.sleep(2)
            else:
                raise


user_prompt = st.chat_input("Ask anything to AYUB AI...")

if user_prompt:

    st.session_state.messages.append({
        "role": "user",
        "content": user_prompt
    })

    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):

        with st.spinner("AYUB AI is thinking..."):

            try:
                answer = get_ai_response(user_prompt)
                st.markdown(answer)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer
                })

            except Exception as e:
                st.error("AI अभी जवाब नहीं दे पाया। थोड़ी देर बाद कोशिश करें।")
                st.caption(str(e))
