
import streamlit as st
import time
import io
from google import genai
from pypdf import PdfReader
from docx import Document
from openpyxl import load_workbook

# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="wide"
)

# ---------------- APP DESIGN ----------------

st.title("🤖 AYUB AI")
st.caption("Your Personal Digital Assistant")

# ---------------- LOGIN SYSTEM ----------------

def check_login():
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False

    if st.session_state.logged_in:
        return True

    st.subheader("🔐 Login to AYUB AI")

    password = st.text_input(
        "Enter your password",
        type="password"
    )

    if st.button("Login"):
        try:
            correct_password = st.secrets["APP_PASSWORD"]

            if password == correct_password:
                st.session_state.logged_in = True
                st.rerun()
            else:
                st.error("Incorrect password!")

        except Exception:
            st.error("APP_PASSWORD is not configured in Streamlit Secrets.")

    return False


if not check_login():
    st.stop()

# ---------------- GEMINI CONNECTION ----------------

try:
    api_key = st.secrets["GEMINI_API_KEY"]
    client = genai.Client(api_key=api_key)

except Exception:
    st.error("Gemini API key not found. Please check Streamlit Secrets.")
    st.stop()


MODEL_NAME = "gemini-3.8-flash"

# ---------------- SESSION MEMORY ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "document_context" not in st.session_state:
    st.session_state.document_context = ""

if "uploaded_names" not in st.session_state:
    st.session_state.uploaded_names = []


# ---------------- DOCUMENT READER ----------------

def read_pdf(file):
    reader = PdfReader(file)
    text = ""

    for page in reader.pages:
        text += page.extract_text() or ""
        text += "\n"

    return text


def read_word(file):
    document = Document(file)
    text = ""

    for paragraph in document.paragraphs:
        text += paragraph.text + "\n"

    for table in document.tables:
        for row in table.rows:
            text += " | ".join(
                cell.text for cell in row.cells
            ) + "\n"

    return text


def read_excel(file):
    workbook = load_workbook(
        file,
        data_only=True,
        read_only=True
    )

    text = ""

    for sheet in workbook.worksheets:
        text += f"\nSheet: {sheet.title}\n"

        for row in sheet.iter_rows(values_only=True):
            values = [
                str(value) if value is not None else ""
                for value in row
            ]

            if any(values):
                text += " | ".join(values) + "\n"

    return text


def extract_file_text(file):
    file_name = file.name.lower()

    if file_name.endswith(".pdf"):
        return read_pdf(file)

    elif file_name.endswith(".docx"):
        return read_word(file)

    elif file_name.endswith(".xlsx"):
        return read_excel(file)

    elif file_name.endswith(".txt"):
        return file.getvalue().decode(
            "utf-8",
            errors="ignore"
        )

    else:
        return "Unsupported file format."


# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.header("⚙️ AYUB AI Settings")

    st.write("Welcome to your personal AI assistant.")

    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    if st.button("🚪 Logout"):
        st.session_state.logged_in = False
        st.session_state.messages = []
        st.rerun()

    st.divider()

    st.subheader("📁 Upload Documents")

    uploaded_files = st.file_uploader(
        "Upload PDF, Word, Excel or TXT",
        type=["pdf", "docx", "xlsx", "txt"],
        accept_multiple_files=True
    )

    if st.button("Read Uploaded Files"):
        if not uploaded_files:
            st.warning("Please upload at least one file.")
        else:
            combined_text = ""
            file_names = []

            with st.spinner("Reading your documents..."):

                for file in uploaded_files:
                    try:
                        file_text = extract_file_text(file)

                        combined_text += (
                            f"\n\nDOCUMENT: {file.name}\n"
                            f"{file_text}\n"
                        )

                        file_names.append(file.name)

                    except Exception as e:
                        st.error(
                            f"Could not read {file.name}: {e}"
                        )

                # Keep document context within a practical limit
                st.session_state.document_context = (
                    combined_text[:30000]
                )

                st.session_state.uploaded_names = file_names

            st.success("Documents processed successfully!")

    if st.session_state.uploaded_names:
        st.write("**Loaded documents:**")

        for name in st.session_state.uploaded_names:
            st.write("📄 " + name)

    st.divider()
    st.caption("AYUB AI | Personal Assistant")


# ---------------- CHAT HISTORY DISPLAY ----------------

st.subheader("💬 Chat with AYUB AI")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# ---------------- GEMINI RESPONSE FUNCTION ----------------

def get_ai_response(prompt):

    conversation = []

    for message in st.session_state.messages:
        role = (
            "Assistant"
            if message["role"] == "assistant"
            else "User"
        )

        conversation.append(
            f"{role}: {message['content']}"
        )

    history_text = "\n\n".join(conversation)

    document_text = st.session_state.document_context

    final_prompt = f"""
You are AYUB AI, a helpful personal AI assistant.

Give clear, accurate and useful answers.
Reply in the language used by the user.
If the user asks about uploaded documents, use the document
content provided below. Do not invent information that is
not present in the documents.

UPLOADED DOCUMENTS:
{document_text}

PREVIOUS CONVERSATION:
{history_text}

NEW USER QUESTION:
{prompt}

YOUR ANSWER:
"""

    response = None

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=final_prompt
            )

            if response and response.text:
                return response.text

            raise Exception("Gemini returned an empty response.")

        except Exception as e:
            error_text = str(e).upper()

            temporary_error = (
                "503" in error_text
                or "UNAVAILABLE" in error_text
                or "429" in error_text
                or "RESOURCE_EXHAUSTED" in error_text
                or "500" in error_text
            )

            if temporary_error and attempt < 2:
                time.sleep(3 * (attempt + 1))
            else:
                raise e


# ---------------- USER CHAT INPUT ----------------

user_prompt = st.chat_input(
    "Ask anything to AYUB AI..."
)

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
                st.error(
                    "AI is temporarily unavailable. "
                    "Please try again after some time."
                )

                st.caption(f"Technical details: {str(e)}")
