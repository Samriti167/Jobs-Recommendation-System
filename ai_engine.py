import os
import re
import PyPDF2
import streamlit as st
from dotenv import load_dotenv
import google.generativeai as genai
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

load_dotenv()

# Reads from .env locally, or falls back to Streamlit Cloud Secrets
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY")

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

@st.cache_resource
def load_model():
    return SentenceTransformer('all-MiniLM-L6-v2')

def ask_gemini(prompt):
    """Centralized Gemini API helper used across Job Seeker and Recruiter dashboards."""
    if not GEMINI_API_KEY:
        return "Error: GEMINI_API_KEY is missing in your .env or Streamlit Secrets."
    try:
        model = genai.GenerativeModel('gemini-3.5-flash-lite')
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error connecting to Gemini AI: {e}"

def clean_text(text):
    """Cleans text by removing special characters and extra spaces."""
    text = text.lower()
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^\w\s]', '', text)
    return text

def extract_text_from_pdf(uploaded_file):
    """Extracts raw text from a PDF file."""
    reader = PyPDF2.PdfReader(uploaded_file)
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    return text

def calculate_similarity(resume_text, job_descriptions):
    """Calculates cosine similarity between resume and a list of jobs."""
    model = load_model()
    resume_embedding = model.encode(resume_text)
    job_embeddings = model.encode(job_descriptions)
    scores = cosine_similarity([resume_embedding], job_embeddings)[0]
    return scores

skills_list = [
    "python", "java", "c++", "machine learning", "deep learning",
    "data science", "sql", "tensorflow", "pytorch", "nlp",
    "pandas", "numpy", "scikit-learn", "docker", "kubernetes",
    "aws", "git", "flask", "django", "react", "javascript"
]

def extract_skills(text):
    text = text.lower()
    return [skill for skill in skills_list if skill in text]