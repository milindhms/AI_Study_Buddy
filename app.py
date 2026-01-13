import streamlit as st
from huggingface_hub import InferenceClient
from pypdf import PdfReader
from pptx import Presentation
import json

# --- Configuration ---
HF_TOKEN = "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"
MODEL_ID = "Qwen/Qwen2.5-72B-Instruct"

# Initialize the Client
client = InferenceClient(token=HF_TOKEN)

# --- Helper Functions ---

def extract_text_from_file(uploaded_file):
    """
    Detects file type and extracts text accordingly.
    Supports: PDF, PPTX, TXT
    """
    text = ""
    try:
        file_type = uploaded_file.name.split('.')[-1].lower()
        
        if file_type == 'pdf':
            reader = PdfReader(uploaded_file)
            for page in reader.pages:
                text += page.extract_text() or ""
                
        elif file_type == 'pptx':
            prs = Presentation(uploaded_file)
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        text += shape.text + "\n"
                        
        elif file_type == 'txt':
            text = uploaded_file.read().decode("utf-8")
            
    except Exception as e:
        st.error(f"Error reading {uploaded_file.name}: {e}")
        return ""
        
    return text

def get_summary(text, level="concise", specific_topic=None):
    # Truncate to avoid API limits (increased slightly for multiple files)
    truncated_text = text[:15000] 
    
    if level == "detailed":
        base_instruction = "You are an expert professor. Provide a comprehensive, in-depth explanation."
        style_instruction = "Expand on key concepts, explain the 'why' and 'how', and provide examples."
        max_tokens = 1500
    else:
        base_instruction = "You are an expert AI Study Buddy."
        style_instruction = "Summarize in simple terms with bullet points. Keep it clear and easy to read."
        max_tokens = 1000

    if specific_topic and specific_topic.strip():
        user_prompt = (
            f"Focus exclusively on the topic: '{specific_topic}'. "
            f"Using the text provided below, explain this topic clearly. {style_instruction}\n\n"
            f"TEXT:\n{truncated_text}"
        )
    else:
        user_prompt = (
            f"Please summarize the following text. {style_instruction}\n\n"
            f"TEXT:\n{truncated_text}"
        )

    messages = [
        {"role": "system", "content": base_instruction},
        {"role": "user", "content": user_prompt}
    ]
    
    try:
        response = client.chat.completions.create(
            model=MODEL_ID, messages=messages, max_tokens=max_tokens, temperature=0.6
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"Error: {e}"

def generate_quiz(text, specific_topic=None):
    truncated_text = text[:15000]
    
    topic_instruction = ""
    if specific_topic and specific_topic.strip():
        topic_instruction = f"Focus the questions specifically on '{specific_topic}'."
    
    prompt = (
        f"Based on the following text, generate 5 multiple-choice questions. {topic_instruction} "
        "Focus on different details if asked multiple times. "
        "Return result ONLY as raw JSON array. "
        "Keys: 'question', 'options' (list of 4), 'answer', 'explanation'. "
        f"TEXT:\n{truncated_text}"
    )
    
    messages = [
        {"role": "system", "content": "You are a teacher. Output valid JSON only. No markdown."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        response = client.chat.completions.create(
            model=MODEL_ID, messages=messages, max_tokens=1500, temperature=0.8
        )
        content = response.choices[0].message.content
        if "```json" in content:
            content = content.replace("```json", "").replace("```", "")
        elif "```" in content:
            content = content.replace("```", "")
        return json.loads(content.strip())
    except Exception as e:
        st.error(f"Error parsing quiz: {e}")
        return []

# --- Streamlit UI ---
st.set_page_config(page_title="AI Study Buddy", page_icon="🎓")

st.title("🎓 AI-Powered Study Buddy")
st.markdown("Upload your notes (PDF, PPTX, TXT) and I'll help you study!")

# Initialize session state
if "summary" not in st.session_state:
    st.session_state["summary"] = None
if "quiz" not in st.session_state:
    st.session_state["quiz"] = None
if "file_text" not in st.session_state:
    st.session_state["file_text"] = ""
if "processed_files" not in st.session_state:
    st.session_state["processed_files"] = []
if "quiz_key" not in st.session_state:
    st.session_state["quiz_key"] = 0 

# File Uploader - Now supports multiple files
uploaded_files = st.file_uploader(
    "Upload your notes", 
    type=["pdf", "pptx", "txt"], 
    accept_multiple_files=True
)

if uploaded_files:
    # Check if new files have been uploaded by comparing names
    current_file_names = [f.name for f in uploaded_files]
    
    # If the files are different from what we last processed, re-read them
    if current_file_names != st.session_state["processed_files"]:
        combined_text = ""
        progress_bar = st.progress(0)
        
        for i, file in enumerate(uploaded_files):
            text = extract_text_from_file(file)
            if text:
                combined_text += f"\n\n--- Content from {file.name} ---\n\n" + text
            # Update progress bar
            progress_bar.progress((i + 1) / len(uploaded_files))
            
        st.session_state["file_text"] = combined_text
        st.session_state["processed_files"] = current_file_names
        progress_bar.empty() # Remove bar when done
        st.toast(f"✅ Successfully processed {len(uploaded_files)} files!")

    # --- Specific Topic Input ---
    st.markdown("### 🎯 Focus your study?")
    specific_topic = st.text_input(
        "Enter a specific topic (optional):", 
        placeholder="e.g., Photosynthesis, Newton's Laws..."
    )

    # Action Buttons
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("📝 Generate Summary"):
            if st.session_state["file_text"]:
                with st.spinner("Generating Summary..."):
                    st.session_state["summary"] = get_summary(
                        st.session_state["file_text"], 
                        level="concise", 
                        specific_topic=specific_topic
                    )
    
    with col2:
        if st.button("❓ Generate Quiz"):
            if st.session_state["file_text"]:
                with st.spinner("Creating Quiz..."):
                    st.session_state["quiz"] = generate_quiz(
                        st.session_state["file_text"],
                        specific_topic=specific_topic
                    )
                    st.session_state["quiz_key"] += 1 

    # --- Display Summary Section ---
    if st.session_state["summary"]:
        st.markdown("---")
        st.subheader("📝 Study Summary")
        st.write(st.session_state["summary"])
        
        st.markdown("#### Refine Summary")
        sub_col1, sub_col2 = st.columns(2)
        
        with sub_col1:
            if st.button("🔄 Summarize Again"):
                with st.spinner("Refreshing..."):
                    st.session_state["summary"] = get_summary(
                        st.session_state["file_text"], 
                        level="concise", 
                        specific_topic=specific_topic
                    )
                    st.rerun()

        with sub_col2:
            if st.button("📖 Elaborate More"):
                with st.spinner("Elaborating..."):
                    st.session_state["summary"] = get_summary(
                        st.session_state["file_text"], 
                        level="detailed", 
                        specific_topic=specific_topic
                    )
                    st.rerun()

    # --- Display Quiz Section ---
    if st.session_state["quiz"]:
        st.markdown("---")
        st.subheader("🧠 Knowledge Check")
        
        current_key = st.session_state["quiz_key"]
        
        for i, q in enumerate(st.session_state["quiz"]):
            st.markdown(f"**Q{i+1}: {q['question']}**")
            user_answer = st.radio(
                "Select an answer:", 
                q['options'], 
                key=f"q_{i}_{current_key}", 
                index=None
            )
            if user_answer:
                if user_answer == q['answer']:
                    st.success("Correct! ✅")
                else:
                    st.error(f"Incorrect. The correct answer was: {q['answer']}")
                with st.expander("Show Explanation"):
                    st.info(q['explanation'])
            st.write("") 

        if st.button("🔄 Generate 5 New Questions"):
             with st.spinner("Creating new questions..."):
                st.session_state["quiz"] = generate_quiz(
                    st.session_state["file_text"],
                    specific_topic=specific_topic
                )
                st.session_state["quiz_key"] += 1 
                st.rerun()

# Footer
st.markdown("---")
st.caption("Powered by Streamlit & Hugging Face (Qwen 2.5)")