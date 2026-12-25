
import streamlit as st
import io
import time
import hmac
import hashlib
import secrets

from google import genai
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload

from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook


# =============== PAGE SETTINGS ===============

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal Digital Assistant")


# =============== SECRETS ===============

try:
    APP_PASSWORD = st.secrets["APP_PASSWORD"]
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
    GOOGLE_CLIENT_ID = st.secrets["GOOGLE_CLIENT_ID"]
    GOOGLE_CLIENT_SECRET = st.secrets["GOOGLE_CLIENT_SECRET"]
    DRIVE_FOLDER_ID = st.secrets["DRIVE_FOLDER_ID"]
    REDIRECT_URI = st.secrets["GOOGLE_REDIRECT_URI"]

except Exception as e:
    st.error("Streamlit Secrets में जरूरी सेटिंग्स पूरी नहीं हैं।")
    st.caption(str(e))
    st.stop()


# =============== GEMINI ===============

client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_NAME = "gemini-3.8-flash"

# =============== GOOGLE DRIVE ===============

SCOPES = [
    "https://www.googleapis.com/auth/drive"
]


def make_flow(state=None):

    config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI]
        }
    }

    flow = Flow.from_client_config(
        config,
        scopes=SCOPES,
        state=state
    )

    flow.redirect_uri = REDIRECT_URI
    return flow


# Signed OAuth state: callback can be verified
# without relying on temporary session state.

def create_oauth_state():

    payload = (
        str(int(time.time()))
        + ":"
        + secrets.token_urlsafe(24)
    )

    signature = hmac.new(
        str(APP_PASSWORD).encode(),
        payload.encode(),
        hashlib.sha256
    ).hexdigest()

    return payload + ":" + signature


def verify_oauth_state(state):

    try:
        timestamp, nonce, signature = state.split(":", 2)
        payload = timestamp + ":" + nonce

        expected = hmac.new(
            str(APP_PASSWORD).encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()

        age = int(time.time()) - int(timestamp)

        return (
            hmac.compare_digest(signature, expected)
            and 0 <= age <= 600
        )

    except Exception:
        return False


# =============== OAUTH CALLBACK ===============

auth_code = st.query_params.get("code")
returned_state = st.query_params.get("state")
oauth_error = st.query_params.get("error")

if oauth_error:
    st.error("Google authorization नहीं हो पाया।")
    st.caption(str(oauth_error))

elif auth_code:

    if not returned_state or not verify_oauth_state(returned_state):

        st.error("Google authorization link expire या invalid हो गया है।")
        st.info("कृपया Connect Google Drive दोबारा दबाएँ।")

    else:

        try:
            flow = make_flow(state=returned_state)
            flow.fetch_token(code=auth_code)

            credentials = flow.credentials

            st.session_state.drive_credentials = credentials

            if credentials.refresh_token:
                st.session_state.new_refresh_token = (
                    credentials.refresh_token
                )

            st.query_params.clear()
            st.success("Google Drive successfully connected!")
            st.rerun()

        except Exception as e:
            st.error("Google connection failed.")
            st.caption(str(e))


# =============== DRIVE SERVICE ===============

def get_drive_service():

    credentials = st.session_state.get("drive_credentials")

    if not credentials:

        refresh_token = st.secrets.get(
            "GOOGLE_REFRESH_TOKEN", ""
        )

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

            if credentials.refresh_token:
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
        st.error("Drive connection error.")
        st.caption(str(e))
        return None


# =============== FILE READER ===============

def extract_file_text(name, data, mime_type=""):

    file_data = io.BytesIO(data)
    lower_name = name.lower()

    if lower_name.endswith(".pdf") or mime_type == "application/pdf":

        reader = PdfReader(file_data)

        return "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    elif lower_name.endswith(".docx"):

        doc = Document(file_data)
        result = [p.text for p in doc.paragraphs]

        for table in doc.tables:
            for row in table.rows:
                result.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        return "\n".join(result)

    elif lower_name.endswith(".xlsx"):

        workbook = load_workbook(
            file_data,
            data_only=True,
            read_only=True
        )

        result = []

        for sheet in workbook.worksheets:

            result.append("Sheet: " + sheet.title)

            for row in sheet.iter_rows(values_only=True):

                values = [
                    str(v) if v is not None else ""
                    for v in row
                ]

                if any(values):
                    result.append(" | ".join(values))

        return "\n".join(result)

    elif lower_name.endswith(".txt"):
        return data.decode("utf-8", errors="ignore")

    elif mime_type in [
        "application/vnd.google-apps.document",
        "application/vnd.google-apps.spreadsheet"
    ]:
        return data.decode("utf-8", errors="ignore")

    return "Unsupported file format."


# =============== DRIVE FILE LIST ===============

def get_drive_files(service):

    result = service.files().list(
        q=f"'{DRIVE_FOLDER_ID}' in parents and trashed=false",
        pageSize=100,
        orderBy="name",
        fields="files(id,name,mimeType,size)"
    ).execute()

    return result.get("files", [])


# =============== DRIVE DOWNLOAD ===============

def download_file(service, file_id, mime_type):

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

        request = service.files().get_media(
            fileId=file_id
        )

    output = io.BytesIO()
    downloader = MediaIoBaseDownload(output, request)

    done = False

    while not done:
        _, done = downloader.next_chunk()

    return output.getvalue()


# =============== LOGIN ===============

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:

    st.subheader("🔐 Login to AYUB AI")

    password = st.text_input(
        "Enter your password",
        type="password"
    )

    if st.button("Login"):

        if password == APP_PASSWORD:
            st.session_state.logged_in = True
            st.rerun()

        else:
            st.error("Incorrect password!")

    st.stop()


# =============== CHAT MEMORY ===============

if "messages" not in st.session_state:
    st.session_state.messages = []

if "document_context" not in st.session_state:
    st.session_state.document_context = ""

if "loaded_file" not in st.session_state:
    st.session_state.loaded_file = ""


# =============== SIDEBAR ===============

with st.sidebar:

    st.header("⚙️ AYUB AI Settings")

    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    if st.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.subheader("☁️ Google Drive Library")

    drive = get_drive_service()

    if drive is None:

        st.warning("Google Drive not connected.")

        if st.button("Connect Google Drive"):

            try:

                flow = make_flow()
                oauth_state = create_oauth_state()

                auth_url, _ = flow.authorization_url(
                    access_type="offline",
                    prompt="consent",
                    include_granted_scopes="true",
                    state=oauth_state
                )

                st.markdown(
                    f'<a href="{auth_url}" target="_self">'
                    '<b>Continue with Google</b></a>',
                    unsafe_allow_html=True
                )

            except Exception as e:
                st.error("Google login link नहीं बन पाया।")
                st.caption(str(e))

    else:

        st.success("Google Drive connected!")

        # Show token only for first-time setup
        new_token = st.session_state.get("new_refresh_token")

        if new_token and not st.secrets.get(
            "GOOGLE_REFRESH_TOKEN", ""
        ):

            st.warning(
                "इस Token को अपने Streamlit Secrets में सुरक्षित सेव करें।"
            )

            st.code(
                'GOOGLE_REFRESH_TOKEN = "' + new_token + '"'
            )

        st.divider()

        # Upload documents
        st.subheader("📤 Save Documents")

        uploads = st.file_uploader(
            "Choose PDF, DOCX, XLSX or TXT",
            type=["pdf", "docx", "xlsx", "txt"],
            accept_multiple_files=True
        )

        if st.button("Save to Google Drive"):

            if not uploads:
                st.warning("पहले file चुनें।")

            else:

                for file in uploads:

                    try:

                        metadata = {
                            "name": file.name,
                            "parents": [DRIVE_FOLDER_ID]
                        }

                        media = MediaIoBaseUpload(
                            io.BytesIO(file.getvalue()),
                            mimetype=(
                                file.type
                                or "application/octet-stream"
                            ),
                            resumable=True
                        )

                        drive.files().create(
                            body=metadata,
                            media_body=media,
                            fields="id,name"
                        ).execute()

                        st.success(file.name + " सेव हो गई।")

                    except Exception as e:
                        st.error(file.name + " सेव नहीं हुई।")
                        st.caption(str(e))

        st.divider()

        # Read documents from Drive
        st.subheader("📚 Read Drive Documents")

        try:

            files = get_drive_files(drive)

            if files:

                file_map = {
                    item["id"]: item
                    for item in files
                }

                selected_id = st.selectbox(
                    "Select a document",
                    list(file_map.keys()),
                    format_func=lambda x: file_map[x]["name"]
                )

                if st.button("Read Selected Document"):

                    selected = file_map[selected_id]

                    with st.spinner("Reading document..."):

                        data = download_file(
                            drive,
                            selected_id,
                            selected.get("mimeType", "")
                        )

                        text_content = extract_file_text(
                            selected["name"],
                            data,
                            selected.get("mimeType", "")
                        )

                        st.session_state.document_context = (
                            "DOCUMENT: "
                            + selected["name"]
                            + "\n"
                            + text_content[:30000]
                        )

                        st.session_state.loaded_file = (
                            selected["name"]
                        )

                    st.success("Document AI में लोड हो गया!")

            else:
                st.info("आपका AYUB AI LIBRARY folder खाली है।")

        except Exception as e:
            st.error("Drive files नहीं पढ़ पाए।")
            st.caption(str(e))

    if st.session_state.loaded_file:
        st.caption("Loaded: " + st.session_state.loaded_file)

    st.divider()
    st.caption("AYUB AI | Personal Assistant")


# =============== CHAT DISPLAY ===============

st.subheader("💬 Chat with AYUB AI")

for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# =============== GEMINI RESPONSE ===============

def get_ai_response(prompt):

    history = st.session_state.messages[-8:]

    history_text = "\n".join(
        ("User: " if m["role"] == "user" else "Assistant: ")
        + m["content"]
        for m in history
    )

    final_prompt = f"""
You are AYUB AI, a helpful personal AI assistant.

Give clear, accurate and useful answers.
Reply in the language used by the user.
Use the loaded document to answer questions about it.
Do not invent facts from documents.

LOADED DOCUMENT:
{st.session_state.document_context[:30000]}

RECENT CONVERSATION:
{history_text}

NEW QUESTION:
{prompt}

ANSWER:
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=final_prompt
    )

    if not response or not response.text:
        raise Exception("Gemini returned an empty response.")

    return response.text


# =============== USER INPUT ===============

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

                st.error("AI अभी जवाब नहीं दे पाया।")
                st.caption(str(e))
