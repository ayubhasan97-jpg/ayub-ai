import streamlit as st
from google import genai

st.set_page_config(
    page_title="AYUB AI",
    page_icon="🤖"
)

# Login system
st.title("🤖 AYUB AI")
st.caption("Your Personal AI Assistant")

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.subheader("🔐 Personal Login")

    password = st.text_input(
        "Enter your password",
        type="password"
    )

    if st.button("Login"):
        if password == st.secrets["APP_PASSWORD"]:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Incorrect password")

    st.stop()

# AI connection
client = genai.Client(
    api_key=st.secrets["GEMINI_API_KEY"]
)

st.success("Welcome to AYUB AI!")

if st.button("Logout"):
    st.session_state.authenticated = False
    st.session_state.messages = []
    st.rerun()

SYSTEM_PROMPT = """
You are AYUB AI, a personal AI assistant.
Your owner's name is Ayub Hasan.
You communicate in Hindi and English.
You help with Chemistry, education,
documents and personal productivity.
"""

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask AYUB AI anything...")

if prompt:
    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            history = SYSTEM_PROMPT + "\n"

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
            st.error(f"AI Error: {e}")
