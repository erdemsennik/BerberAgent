import streamlit as st
from agent import get_business_info, get_services, check_availability, book_appointment, SYSTEM_PROMPT, openai_chat
import json

st.set_page_config(page_title="Kuaför Resepsiyonist AI", layout="centered")
st.title("💈 Kuaför Resepsiyonist AI")

# Session state’de geçmiş yoksa oluştur
if "conversation" not in st.session_state:
    st.session_state.conversation = [{"role": "system", "content": SYSTEM_PROMPT}]

# Kullanıcı girişi
user_input = st.text_input("Siz:", "")

if st.button("Gönder") and user_input:
    st.session_state.conversation.append({"role": "user", "content": user_input})

    try:
        response = openai_chat(st.session_state.conversation)
        choice = response["choices"][0]["message"]

        # Function calling varsa
        if choice.get("function_call"):
            fname = choice["function_call"]["name"]
            args_str = choice["function_call"].get("arguments")
            try:
                args = json.loads(args_str) if args_str else {}
            except:
                args = {}

            # Tool çağrısı
            if fname == "get_business_info":
                result = get_business_info(**args)
            elif fname == "get_services":
                result = get_services()
            elif fname == "check_availability":
                result = check_availability(**args)
            elif fname == "book_appointment":
                result = book_appointment(**args)
            else:
                result = {"error": "Unknown function"}

            # Function sonucu conversation’a ekle
            st.session_state.conversation.append({
                "role": choice.get("role", "assistant"),
                "content": choice.get("content") or "",
                **({"name": choice["name"]} if "name" in choice else {})
            })

            st.session_state.conversation.append({
                "role": "function",
                "name": fname,
                "content": json.dumps(result)
            })

            # Follow-up assistant mesajı
            followup = openai_chat(st.session_state.conversation)
            assistant_msg = followup["choices"][0]["message"]["content"]
            st.session_state.conversation.append({"role": "assistant", "content": assistant_msg})

        else:
            # Normal assistant mesajı
            assistant_msg = choice.get("content", "")
            st.session_state.conversation.append({"role": "assistant", "content": assistant_msg})

    except Exception as e:
        st.error(f"Hata: {e}")

# Sohbet geçmişini ters sırada göster (en yeni üstte)
for msg in reversed(st.session_state.conversation):
    if msg["role"] == "user":
        st.markdown(f"**Siz:** {msg['content']}")
    elif msg["role"] == "assistant":
        st.markdown(f"**AI:** {msg['content']}")
    elif msg["role"] == "function":
        st.markdown(f"**[Function - {msg.get('name','?')}]** {msg['content']}")
