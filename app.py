
import streamlit as st
import io
import os
import time

from google import genai
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload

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

SCOPES = [
    "https://www.googleapis.com/auth/drive.file"
]

MODEL = "gemini-2.5-flash"
LIBRARY_FOLDER_NAME = "AYUB AI LIBRARY"


# ---------------- SESSION STATE ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "document_context" not in st.session_state:
    st.session_state.document_context = ""

if "drive_credentials" not in st.session_state:
    st.session_state.drive_credentials = None

if "auth_url" not in st.session_state:
    st.session_state.auth_url = None


# ---------------- SECRETS ----------------

def get_secret(name, default=None):
    try:
        return st.secrets[name]
    except Exception:
        return default


# ---------------- GEMINI CLIENT ----------------

def get_ai_client():
    api_key = get_secret("GEMINI_API_KEY")

    if not api_key:
        st.error("GEMINI_API_KEY Streamlit Secrets में नहीं मिली।")
        st.stop()

    return genai.Client(api_key=api_key)


# ---------------- GOOGLE OAUTH ----------------

def make_flow(state=None):
    client_id = get_secret("GOOGLE_CLIENT_ID")
    client_secret = get_secret("GOOGLE_CLIENT_SECRET")
    redirect_uri = get_secret("GOOGLE_REDIRECT_URI")

    if not client_id or not client_secret or not redirect_uri:
        raise ValueError("Google OAuth Secrets अधूरे हैं।")

    config = {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri]
        }
    }

    flow = Flow.from_client_config(
        config,
        scopes=SCOPES,
        state=state
    )

    flow.redirect_uri = redirect_uri
    return flow


# ---------------- OAUTH CALLBACK ----------------

auth_code = st.query_params.get("code")
returned_state = st.query_params.get("state")

if auth_code:
    try:
        expected_state = st.session_state.get("oauth_state")

        if not expected_state or returned_state != expected_state:
            st.error(
                "Google login session match नहीं हुआ। "
                "कृपया दोबारा Connect Google Drive करें।"
            )
            st.stop()

        flow = make_flow(state=returned_state)
        flow.fetch_token(code=auth_code)

        st.session_state.drive_credentials = flow.credentials
        st.session_state.oauth_state = None
        st.session_state.auth_url = None

        refresh_token = flow.credentials.refresh_token

        st.query_params.clear()

        st.success("Google Drive Connected!")

        if refresh_token:
            st.warning(
                "अपना Refresh Token केवल Streamlit Secrets में "
                "सुरक्षित रखें। इसे किसी के साथ साझा न करें।"
            )
            st.code(refresh_token)
            st.info(
                "इसे GOOGLE_REFRESH_TOKEN नाम से Streamlit Secrets "
                "में जोड़ें। Token को Chat या GitHub में न डालें।"
            )
        else:
            st.info(
                "Refresh Token नहीं मिला। यदि स्थायी कनेक्शन चाहिए, "
                "तो दोबारा consent के साथ login करना पड़ सकता है।"
            )

        st.rerun()

    except Exception as e:
        st.error("Google login पूरा नहीं हो पाया।")
        st.caption(str(e))
        st.stop()


# ---------------- DRIVE CREDENTIALS ----------------

def get_drive_credentials():

    creds = st.session_state.drive_credentials

    if creds:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            st.session_state.drive_credentials = creds
        return creds

    refresh_token = get_secret("GOOGLE_REFRESH_TOKEN")

    if refresh_token:
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=get_secret("GOOGLE_CLIENT_ID"),
            client_secret=get_secret("GOOGLE_CLIENT_SECRET"),
            scopes=SCOPES
        )

        if not creds.valid:
            creds.refresh(Request())

        st.session_state.drive_credentials = creds
        return creds

    return None


def get_drive_service():
    creds = get_drive_credentials()

    if not creds:
        return None

    return build(
        "drive",
        "v3",
        credentials=creds,
        cache_discovery=False
    )


# ---------------- LIBRARY FOLDER ----------------

def get_library_folder(service):

    query = (
        "name = '" + LIBRARY_FOLDER_NAME + "' "
        "and mimeType = 'application/vnd.google-apps.folder' "
        "and trashed = false"
    )

    result = service.files().list(
        q=query,
        spaces="drive",
        fields="files(id, name)",
        pageSize=100
    ).execute()

    folders = result.get("files", [])

    if folders:
        return folders[0]["id"]

    metadata = {
        "name": LIBRARY_FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder"
    }

    folder = service.files().create(
        body=metadata,
        fields="id"
    ).execute()

    return folder["id"]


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
            return file_bytes.decode("utf-8", errors="replace")

        else:
            return "यह file format अभी supported नहीं है।"

    except Exception as e:
        return "Document पढ़ने में समस्या: " + str(e)


# ---------------- SAVE TO DRIVE ----------------

def save_to_drive(service, file_name, file_bytes):

    folder_id = get_library_folder(service)

    media = MediaIoBaseUpload(
        io.BytesIO(file_bytes),
        mimetype="application/octet-stream",
        resumable=True
    )

    metadata = {
        "name": file_name,
        "parents": [folder_id]
    }

    uploaded = service.files().create(
        body=metadata,
        media_body=media,
        fields="id, name"
    ).execute()

    return uploaded


# ---------------- LIST DRIVE FILES ----------------

def list_drive_files(service):

    folder_id = get_library_folder(service)

    result = service.files().list(
        q=f"'{folder_id}' in parents and trashed = false",
        fields="files(id, name, mimeType)",
        pageSize=100,
        orderBy="name"
    ).execute()

    return result.get("files", [])


# ---------------- DOWNLOAD FROM DRIVE ----------------

def download_drive_file(service, file_id):

    request = service.files().get_media(fileId=file_id)

    file_buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(file_buffer, request)

    done = False

    while not done:
        status, done = downloader.next_chunk()

    return file_buffer.getvalue()


# ---------------- PASSWORD LOGIN ----------------

password = get_secret("APP_PASSWORD")

if not password:
    st.error("APP_PASSWORD Streamlit Secrets में नहीं मिली।")
    st.stop()

if not st.session_state.get("logged_in"):

    entered_password = st.text_input(
        "Enter AYUB AI Password",
        type="password"
    )

    if st.button("Login", type="primary"):
        if entered_password == password:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Wrong password")

    st.stop()


# ---------------- SIDEBAR ----------------

with st.sidebar:

    st.header("⚙️ Settings")

    if st.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.subheader("☁️ Google Drive Library")

    service = get_drive_service()

    if service:
        st.success("Google Drive Connected")

        if st.button("Disconnect from this session"):
            st.session_state.drive_credentials = None
            st.rerun()

    else:
        st.warning("Google Drive Not Connected")

        if st.button("Connect Google Drive", type="primary"):
            try:
                flow = make_flow()

                auth_url, state = flow.authorization_url(
                    access_type="offline",
                    prompt="consent",
                    include_granted_scopes="true"
                )

                st.session_state.oauth_state = state
                st.session_state.auth_url = auth_url

            except Exception as e:
                st.error("Google login link नहीं बन पाया।")
                st.caption(str(e))

        if st.session_state.auth_url:
            st.link_button(
                "Continue with Google",
                st.session_state.auth_url,
                type="primary"
            )

    st.divider()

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

    question = st.chat_input("अपना सवाल यहाँ लिखें...")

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
                        st.session_state.document_context[:20000]
                    )

                    prompt = f"""
You are AYUB AI, a helpful personal AI assistant.

Answer in the same language as the user.
Explain clearly and accurately.
For chemistry questions, use correct scientific terms,
equations, examples and step-by-step explanations.

USER DOCUMENT CONTEXT:
{document_context}

CONVERSATION:
{conversation}

Give the next assistant response.
"""

                    response = client.models.generate_content(
                        model=MODEL,
                        contents=prompt
                    )

                    answer = response.text or "मुझे उत्तर नहीं मिल पाया।"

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

    st.subheader("Upload and Save Documents")

    uploaded_file = st.file_uploader(
        "PDF, Word, Excel या TXT चुनें",
        type=["pdf", "docx", "xlsx", "txt"]
    )

    if uploaded_file:

        file_bytes = uploaded_file.getvalue()

        st.write("File:", uploaded_file.name)
        st.write("Size:", round(len(file_bytes) / 1024, 2), "KB")

        col1, col2 = st.columns(2)

        with col1:

            if st.button("📖 Read with AI"):

                text_content = read_document(
                    uploaded_file.name,
                    file_bytes
                )

                if text_content and not text_content.startswith(
                    "Document पढ़ने में समस्या"
                ):
                    st.session_state.document_context = text_content
                    st.success("Document पढ़ लिया गया। अब Chat में सवाल पूछें।")
                else:
                    st.error(text_content)

        with col2:

            if st.button("☁️ Save to Google Drive"):

                try:
                    service = get_drive_service()

                    if not service:
                        st.error("पहले Google Drive Connect करें।")
                    else:
                        result = save_to_drive(
                            service,
                            uploaded_file.name,
                            file_bytes
                        )

                        st.success(
                            "Drive में Save हो गया: " + result["name"]
                        )

                except Exception as e:
                    st.error("Upload Error")
                    st.caption(str(e))


# ---------------- MY LIBRARY ----------------

with tab_library:

    st.subheader("📚 AYUB AI LIBRARY")

    service = get_drive_service()

    if not service:

        st.info("Library देखने के लिए पहले Google Drive Connect करें।")

    else:

        if st.button("🔄 Refresh Library"):

            try:
                files = list_drive_files(service)
                st.session_state.library_files = files
            except Exception as e:
                st.error("Library Load Error")
                st.caption(str(e))

        if "library_files" not in st.session_state:
            try:
                st.session_state.library_files = list_drive_files(service)
            except Exception as e:
                st.error("Library Load Error")
                st.caption(str(e))

        files = st.session_state.get("library_files", [])

        if not files:
            st.info("आपकी Library अभी खाली है।")

        else:

            file_options = {
                f["name"]: f["id"]
                for f in files
            }

            selected_name = st.selectbox(
                "अपनी Library से Document चुनें",
                list(file_options.keys())
            )

            if st.button("📖 Open Document with AI"):

                try:
                    file_id = file_options[selected_name]

                    data = download_drive_file(
                        service,
                        file_id
                    )

                    content = read_document(
                        selected_name,
                        data
                    )

                    if content and not content.startswith(
                        "Document पढ़ने में समस्या"
                    ):
                        st.session_state.document_context = content
                        st.success(
                            "Document AI में Load हो गया। "
                            "अब AI Chat में इससे सवाल पूछें।"
                        )
                    else:
                        st.error(content)

                except Exception as e:
                    st.error("Document Open Error")
                    st.caption(str(e))

            st.write("### आपके Documents")

            for file in files:
                st.write("📄 " + file["name"])


# ---------------- FOOTER ----------------

st.divider()
st.caption("AYUB AI | Personal AI Assistant")
