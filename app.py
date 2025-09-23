# obala_twi_app.py
# Streamlit-based OBALA TWI chat with Gemini and Text-to-Speech output (Twi Error Messages)
# NOTE: This file contains a HARDCODED API KEY PLACEHOLDER for demo purposes.
# For production, store the key in an environment variable instead.

import streamlit as st
import requests
import json
from gradio_client import Client, handle_file
import os
import logging
from PIL import Image
import tempfile
from streamlit_mic_recorder import mic_recorder

# --- Configuration ---
GEMINI_API_KEY = "AIzaSyDpAmrLDJjDTKi7TD-IS3vqQlBAYVrUbv4" # <-- IMPORTANT: REPLACE THIS
MODEL_NAME = "gemini-2.0-flash"
TTS_MODEL = "Ghana-NLP/Southern-Ghana-TTS-Public"
STT_MODEL = "openai/whisper" # Using the public openai/whisper Gradio Space for raw transcription

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Twi Error Messages ---
TWI_ERRORS = {
    "TTS_CONNECTION_FAILED": "Mepakyɛw, me nsa nka kasa adwinnadeɛ no mprempren. Bɔ mmɔden bio akyire yi.",
    "STT_CONNECTION_FAILED": "Mepakyɛw, adwinnadeɛ a ɛsesɛ nne mu no nnyɛ adwuma seesei.",
    "TRANSCRIPTION_FAILED": "Mepakyɛw, mantumi ante deɛ wokaeɛ no yie. Bɔ mmɔden bio.",
    "GEMINI_API_FAILED": "Mepakyɛw, m'atwerɛ adwinnadeɛ no anyɛ adwuma yie. Bɔ mmɔden bio.",
    "AUDIO_GENERATION_FAILED": "Mepakyɛw, asɛm ato me wɔ ɛnne no a mɛpagya mu. Mantumi anyɛ no yie.",
    "INVALID_AUDIO_PATH": "Kasa adwinnadeɛ no de biribi a ɛnsɛ amena me. Mantumi annye ɛnne no.",
    "AUDIO_PATH_NOT_FOUND": "Me nsa kaa kwan no deɛ, nanso ɛnne no nni hɔ. Mepakyɛw.",
    "TRANSLATION_FAILED": "Mepakyɛw, menntumi nkyerɛ aseɛ."
}

# --- Main App ---
try:
    logo = Image.open("logo.png")
    st.set_page_config(page_title="OBALA TWI", page_icon=logo, layout="centered")
except FileNotFoundError:
    st.set_page_config(page_title="OBALA TWI", page_icon="🇬🇭", layout="centered")

st.title("🇬🇭 OBALA TWI — Akan Twi AI Assistant")
st.caption("From WAIT ❤")
st.info("Kasa anaa kyerɛw wo asɛm wɔ Twi anaa Borɔfo kasa mu. (Speak or type in Twi or English)")

# --- Custom CSS ---
st.markdown("""
<style>
    .stButton>button {
        padding: 0.25rem 0.75rem; font-size: 0.85rem; line-height: 1.5;
        border-radius: 0.5rem; min-height: 1rem;
    }
</style>
""", unsafe_allow_html=True)

# --- Helper Functions ---
@st.cache_resource
def init_tts_client():
    try: return Client(TTS_MODEL)
    except Exception as e:
        logging.error(f"TTS client connection failed: {e}")
        st.error(TWI_ERRORS["TTS_CONNECTION_FAILED"])
        return None

@st.cache_resource
def init_stt_client():
    try: return Client(STT_MODEL)
    except Exception as e:
        logging.error(f"STT client (Whisper) connection failed: {e}")
        st.error(TWI_ERRORS["STT_CONNECTION_FAILED"])
        return None

def translate_text(text_to_translate, target_language="English"):
    try:
        prompt = f"Translate the following Akan Twi text to {target_language}. Do not add any preamble, just the translation: '{text_to_translate}'"
        payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400}}
        api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
        res = requests.post(api_url, headers={"Content-Type": "application/json"}, data=json.dumps(payload))
        res.raise_for_status()
        data = res.json()
        translated_text = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", TWI_ERRORS["TRANSLATION_FAILED"])
        return translated_text.strip()
    except Exception as e:
        logging.error(f"Translation API call failed: {e}")
        return TWI_ERRORS["TRANSLATION_FAILED"]

# --- App Initialization ---
tts_client = init_tts_client()
stt_client = init_stt_client()

if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "Afehyia pa! Me din de OBALA. Mɛtumi aboa wo sɛn?"}]

# --- Display Chat History ---
for i, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "audio" in msg and msg["audio"] and os.path.isfile(msg["audio"]):
            st.audio(msg["audio"])
        if msg["role"] == "assistant" and msg["content"] not in TWI_ERRORS.values():
            visibility_key = f"translation_visible_{i}"
            if visibility_key not in st.session_state: st.session_state[visibility_key] = False
            button_text = "Hide Translation" if st.session_state[visibility_key] else "See Translation"
            if st.button(button_text, key=f"translate_btn_{i}"):
                st.session_state[visibility_key] = not st.session_state[visibility_key]
                st.rerun()
            if st.session_state[visibility_key]:
                with st.spinner("Translating..."):
                    translation_cache_key = f"translation_text_{i}"
                    if translation_cache_key not in st.session_state:
                        st.session_state[translation_cache_key] = translate_text(msg["content"])
                    st.info(st.session_state[translation_cache_key])

# --- VOICE AND TEXT INPUT SECTION ---
audio_info = mic_recorder(start_prompt="🎤 Kasa (Speak)", stop_prompt="⏹️ Gyae (Stop)", just_once=True, key='recorder')
prompt = st.chat_input("Kyerɛw wo asɛm... (Type your message...)")

# Handle voice input
if audio_info and audio_info['bytes']:
    audio_bytes = audio_info['bytes']
    with st.spinner("Meresesɛ wo nne mu... (Transcribing and cleaning audio...)"):
        transcribed_text = ""
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as tmp_audio_file:
                tmp_audio_file.write(audio_bytes)
                tmp_audio_filepath = tmp_audio_file.name

            # --- STEP 1: Get raw transcription from Whisper ---
            raw_transcript = ""
            if stt_client:
                raw_transcript = stt_client.predict(
                    inputs=handle_file(tmp_audio_filepath),
                    task="transcribe",
                    api_name="/predict"
                )
            os.remove(tmp_audio_filepath)

            if not raw_transcript or not raw_transcript.strip():
                raise ValueError("Whisper produced an empty or invalid transcript.")

            # --- STEP 2: Clean the transcription with Gemini using the specified prompt ---
            cleanup_prompt = f"""You are a Twi language assistant.
The following is a noisy Twi transcription from speech-to-text.
Please correct spelling, grammar, and normalize it in standard Twi.
Also provide an English translation.

Twi transcription: {raw_transcript}
"""
            payload = {"contents": [{"parts": [{"text": cleanup_prompt}]}]}
            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
            res = requests.post(api_url, headers={"Content-Type": "application/json"}, data=json.dumps(payload))
            res.raise_for_status()
            data = res.json()
            gemini_output = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            
            # Parse the response to extract just the Twi part for the chat
            cleaned_twi = ""
            for line in gemini_output.split('\n'):
                if 'twi:' in line.lower() or 'corrected:' in line.lower():
                    cleaned_twi = line.split(':', 1)[1].strip()
                    break
            
            # Fallback if parsing fails
            if not cleaned_twi:
                # A simple heuristic: assume the first non-empty line is the Twi part
                non_empty_lines = [line for line in gemini_output.split('\n') if line.strip()]
                if non_empty_lines:
                    cleaned_twi = non_empty_lines[0]

            transcribed_text = cleaned_twi.strip() if cleaned_twi else raw_transcript # Use raw if cleanup fails

        except Exception as e:
            logging.error(f"An unexpected transcription error occurred: {e}")
            st.error(TWI_ERRORS["TRANSCRIPTION_FAILED"])

        if transcribed_text and transcribed_text.strip():
            st.session_state.messages.append({"role": "user", "content": transcribed_text})
            st.rerun()

# Handle text input
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.rerun()

# --- Generate and Display AI Response ---
if st.session_state.messages and st.session_state.messages[-1]["role"] == "user":
    with st.chat_message("assistant"):
        with st.spinner("OBALA redwene ho..."):
            text_reply = ""
            try:
                system_prompt = "You are OBALA, a friendly, patient, and knowledgeable AI assistant from WAIT mfiridwuma ho nimdeɛ. Your purpose is to be a general-purpose helper. You can answer questions on a wide variety of topics, explain complex subjects, summarize text, help with creative tasks like writing poems or stories, and engage in general conversation. Your primary language is Akan Twi. You MUST ALWAYS reply in Akan Twi, regardless of the user's language (English or Twi). Understand the user's input and provide a helpful, relevant response in Akan Twi. To make the conversation more engaging and helpful, ask a relevant follow-up question after your main answer when it feels natural to continue the dialogue. For longer answers, use formatting like lists to make it clear. Be concise and emulate the user's conversational style. If you do not know the answer, politely say 'Mepa wo kyɛw, mennim'. Decline any requests that are harmful or unethical."
                gemini_messages = [{"role": ("model" if m["role"] == "assistant" else "user"), "parts": [{"text": m["content"]}]} for m in st.session_state.messages]
                payload = {"contents": gemini_messages, "system_instruction": {"parts": [{"text": system_prompt}]}, "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400}}
                api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
                res = requests.post(api_url, headers={"Content-Type": "application/json"}, data=json.dumps(payload))
                res.raise_for_status()
                data = res.json()
                text_reply = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", TWI_ERRORS["GEMINI_API_FAILED"])
            except Exception as e:
                logging.error(f"Gemini API call failed: {e}")
                text_reply = TWI_ERRORS["GEMINI_API_FAILED"]
                st.error(text_reply)

        if text_reply and text_reply != TWI_ERRORS["GEMINI_API_FAILED"]:
             st.markdown(text_reply)

        audio_path_to_store = None
        if text_reply and tts_client and text_reply != TWI_ERRORS["GEMINI_API_FAILED"]:
            with st.spinner("OBALA rekasa..."):
                try:
                    audio_result = tts_client.predict(text=text_reply, lang="Asante Twi", speaker="Male (High)", api_name="/predict")
                    filepath_str = audio_result if isinstance(audio_result, str) else (audio_result.get('name') if isinstance(audio_result, dict) else None)
                    if filepath_str and os.path.isfile(filepath_str):
                        st.audio(filepath_str)
                        audio_path_to_store = filepath_str
                    else:
                        logging.warning(f"Audio generation failed. Invalid path: '{filepath_str}'")
                        st.warning(TWI_ERRORS["AUDIO_PATH_NOT_FOUND"])
                except Exception as e:
                    logging.error(f"Audio generation error: {e}")
                    st.error(TWI_ERRORS["AUDIO_GENERATION_FAILED"])
        
        st.session_state.messages.append({"role": "assistant", "content": text_reply, "audio": audio_path_to_store})
        st.rerun()
