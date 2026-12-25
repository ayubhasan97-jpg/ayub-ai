import streamlit as st
from google import genai
from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook
from io import BytesIO

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")

# LOGIN
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.subheader("🔐 Personal Login")
    password = st.text_input("Enter password", type="password")

    if st.button("Login"):
        if password == st.secrets["APP_PASSWORD"]:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Incorrect password")

    st.stop()

# GEMINI CONNECTION
client = genai.Client(
    api_key=st.secrets["GEMINI_API_KEY"]
)

SYSTEM_PROMPT = """
You are AYUB AI.
Your owner's name is Ayub Hasan.
You are a helpful personal assistant.
You understand Hindi and English.
You help with Chemistry, education,
documents and personal productivity.
When documents are uploaded, answer
using their actual contents.
Never invent information from documents.
"""

if "messages" not in st.session_state:
    st.session_state.messages = []

# SIDEBAR
with st.sidebar:
    st.header("AYUB AI Menu")

    if st.button("Logout"):
        st.session_state.authenticated = False
        st.session_state.messages = []
        st.rerun()

    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

# DOCUMENT UPLOAD
st.subheader("📁 Upload Your Documents")

uploaded_files = st.file_uploader(
    "Upload PDF, Word or Excel files",
    type=["pdf", "docx", "xlsx"],
    accept_multiple_files=True
)

document_context = ""

if uploaded_files:
    for file in uploaded_files:
        try:
            if file.size > 10 * 1024 * 1024:
                st.warning(file.name + " is larger than 10 MB.")
                continue

            content = ""

            if file.name.endswith(".pdf"):
                pdf = PdfReader(BytesIO(file.getvalue()))

                for page in pdf.pages:
                    content += page.extract_text() or ""

            elif file.name.endswith(".docx"):
                doc = Document(BytesIO(file.getvalue()))
                content = "\n".join(
                    p.text for p in doc.paragraphs
                )

            elif file.name.endswith(".xlsx"):
                wb = load_workbook(
                    BytesIO(file.getvalue()),
                    read_only=True,
                    data_only=True
                )

                for sheet in wb.worksheets:
                    content += "\nSheet: " + sheet.title + "\n"

                    for row in sheet.iter_rows(values_only=True):
                        content += " | ".join(
                            str(v) if v is not None else ""
                            for v in row
                        ) + "\n"

                wb.close()

            document_context += (
                "\nDOCUMENT: " + file.name + "\n"
                + content[:12000] + "\n"
            )

            st.success("Read: " + file.name)

        except Exception as e:
            st.error("Could not read " + file.name + ": " + str(e))

    document_context = document_context[:30000]

    st.info("Uploaded documents are available for this session.")

# CHAT HISTORY
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# CHAT INPUT
prompt = st.chat_input("Ask AYUB AI anything...")

if prompt:
    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            history = SYSTEM_PROMPT

            if document_context:
                history += (
                    "\n\nUPLOADED DOCUMENT CONTENT:\n"
                    + document_context
                )

            for msg in st.session_state.messages[-12:]:
                history += (
                    "\n" + msg["role"] + ": "
                    + msg["content"]
                )

            
            )
import time

response = None

for attempt in range(3):
    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=history
        )
        break
    except Exception as e:
        if "503" in str(e) and attempt < 2:
            time.sleep(3 * (attempt + 1))
        else:
            raise


            answer = response.text
            st.markdown(answer)

            st.session_state.messages.append(
                {"role": "assistant", "content": answer}
            )

        except Exception as e:
            st.error("AI Error: " + str(e))
