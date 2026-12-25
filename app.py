
import streamlit as st
from google import genai

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖",
    layout="centered"
)

st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")

# Connect Gemini
client = genai.Client(
    api_key=st.secrets["GEMINI_API_KEY"]
)

# Personal instructions
SYSTEM_PROMPT = """
You are AYUB AI, a helpful personal AI assistant.
Your owner's name is Ayub Hasan.
You can communicate in Hindi and English.
You are helpful in education, chemistry,
personal productivity, documents and daily tasks.
Give clear and accurate answers.
"""

if "messages" not in st.session_state:
    st.session_state.messages = []

# Show previous messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
prompt = st.chat_input("Ask AYUB AI anything...")

if prompt:
    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            history = SYSTEM_PROMPT + "\n\n"
            for msg in st.session_state.messages:
                history += (
                    msg["role"] + ": "
                    + msg["content"] + "\n"
                )

            response = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=history
            )

            answer = response.text
            st.markdown(answer)

            st.session_state.messages.append(
                {"role": "assistant", "content": answer}
            )

        except Exception as e:
            st.error(f"Error: {e}")
