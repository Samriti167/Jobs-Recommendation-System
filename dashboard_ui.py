import streamlit as st
import pandas as pd
import sqlite3
import re
from fpdf import FPDF
import plotly.graph_objects as go
from streamlit_lottie import st_lottie
import requests
from bs4 import BeautifulSoup

# Import your local modules
from backend import init_db, fetch_rss_jobs, DB_NAME, save_jobs_for_users, get_saved_jobs, remove_saved_job
from ai_engine import extract_text_from_pdf, clean_text, calculate_similarity, ask_gemini

def load_lottieurl(url: str):
    """Helper function to load Lottie animations from a URL."""
    try:
        r = requests.get(url)
        if r.status_code != 200:
            return None
        return r.json()
    except:
        return None

def format_raw_job_description(raw_html):
    """Smart parser that extracts inline & block job sections into clean headings and bullet points."""
    if not isinstance(raw_html, str):
        return ""
        
    soup = BeautifulSoup(raw_html, "html.parser")
    
    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        heading_text = heading.get_text(" ", strip=True)
        if heading_text:
            heading.replace_with(f"\n###HEADING### {heading_text}\n")

    for tag in soup.find_all(["strong", "b"]):
        tag_text = tag.get_text(" ", strip=True)
        parent_text = tag.parent.get_text(" ", strip=True) if tag.parent else ""
        if tag_text and len(tag_text) < 70 and tag_text == parent_text:
            tag.replace_with(f"\n###HEADING### {tag_text}\n")
        elif tag_text:
            tag.replace_with(f"**{tag_text}**")

    for element in soup.find_all(["br", "p", "div"]):
        element.insert_after("\n")
    for element in soup.find_all("li"):
        element.insert_before("- ")
        element.insert_after("\n")
        
    text = soup.get_text()
    text = text.replace("•", "-").replace("·", "-").replace(" * ", "\n- ")

    inline_sections = [
        "Headquarters", "Location", "About Us", "About The Company", "About The Role",
        "Job Summary", "Role Overview", "Overview", "Description", "Job Description",
        "Key Responsibilities", "Responsibilities", "What You'll Do", "What You Will Do",
        "Required Qualifications", "Minimum Qualifications", "Preferred Qualifications",
        "Qualifications", "Requirements", "Required Skills", "Skills", "Tech Stack",
        "Who You Are", "What We're Looking For", "What We Offer", "Benefits", "Perks",
        "Compensation", "Good To Have", "Nice To Have", "Bonus", "How To Apply", "To Apply"
    ]
    inline_pattern = r'(?:^|\s{2,}|(?<=[.!?])\s+)(' + '|'.join(re.escape(s) for s in inline_sections) + r')\s*:\s*'
    text = re.sub(inline_pattern, lambda m: f"\n###HEADING### {m.group(1)}\n", text, flags=re.IGNORECASE)

    lines = [line.strip() for line in text.split('\n') if line.strip()]
    cleaned_lines = []
    current_section = ""
    bullet_sections = {
        "key responsibilities", "responsibilities", "what you'll do", "what you will do",
        "qualifications", "required qualifications", "minimum qualifications",
        "preferred qualifications", "requirements", "required skills", "skills",
        "benefits", "perks", "what we offer", "good to have", "nice to have"
    }

    for line in lines:
        if line.startswith("###HEADING###"):
            clean_heading = line.replace("###HEADING###", "").strip().rstrip(':').title()
            current_section = clean_heading.lower()
            cleaned_lines.append(f"\n---\n### 📌 {clean_heading}\n")
            continue

        stripped_plain = line.replace("*", "").strip()
        lower_line = stripped_plain.lower().rstrip(':')
        is_heading = False
        
        if len(stripped_plain) < 70 and stripped_plain.endswith(':'):
            is_heading = True
        elif any(lower_line == kw or lower_line.startswith(kw + " ") for kw in [s.lower() for s in inline_sections]) and len(stripped_plain) < 65:
            is_heading = True
        elif 3 < len(stripped_plain) < 50 and stripped_plain.isupper():
            is_heading = True

        if is_heading:
            clean_heading = stripped_plain.rstrip(':').title()
            current_section = clean_heading.lower()
            cleaned_lines.append(f"\n---\n### 📌 {clean_heading}\n")
        elif line.startswith("-"):
            cleaned_lines.append(f"{line}")
        elif current_section in bullet_sections and len(line) > 140:
            sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])', line)
            for s in sentences:
                s = s.strip()
                if s:
                    cleaned_lines.append(f"- {s}")
        else:
            cleaned_lines.append(f"{line}\n")
            
    final_text = "\n".join(cleaned_lines)
    final_text = re.sub(r'\n{3,}', '\n\n', final_text) 
    
    return final_text.strip()

# CSS INJECTION
def apply_dashboard_css():
    """Injects premium custom CSS and mobile-responsive media queries."""
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        .stApp, p, h1, h2, h3, h4, h5, h6, label, input, select, button {
            font-family: 'Inter', sans-serif !important;
        }
        
        .material-symbols-rounded, .material-icons {
            font-family: 'Material Symbols Rounded', 'Material Icons' !important;
        }

        .stApp { 
            background-color: #F9FAFB !important; 
            background-image: radial-gradient(#D1D5DB 1px, transparent 1px) !important;
            background-size: 24px 24px !important;
        }

        section[data-testid="stSidebar"] {
            background-color: #FFFFFF !important;
            border-right: 1px solid #E5E7EB !important;
            box-shadow: 4px 0 15px rgba(0,0,0,0.03) !important;
        }

        div[data-testid="stExpander"], div[data-testid="stForm"], div[data-testid="stTabs"] {
            background: rgba(255, 255, 255, 0.65) !important;
            backdrop-filter: blur(12px) !important;
            -webkit-backdrop-filter: blur(12px) !important;
            border: 1px solid rgba(255, 255, 255, 0.5) !important;
            border-radius: 12px !important;
            box-shadow: 0 8px 32px 0 rgba(31, 38, 135, 0.05) !important;
            transition: all 0.3s ease-in-out !important;
        }

        div[data-testid="stTextInput"] div[data-baseweb="input"], 
        div[data-testid="stTextArea"] div[data-baseweb="textarea"] {
            background-color: #F3F4F6 !important; 
            border: 1px solid #9CA3AF !important; 
            border-radius: 6px !important; 
            transition: all 0.3s ease-in-out !important; 
        }
        div[data-testid="stTextInput"] input, 
        div[data-testid="stTextArea"] textarea {
            color: #111827 !important;
        }

        div[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within,
        div[data-testid="stTextArea"] div[data-baseweb="textarea"]:focus-within {
            border: 1px solid #0066CC !important;
            box-shadow: 0 0 0 3px rgba(0, 102, 204, 0.15) !important; 
            background-color: #FFFFFF !important; 
        }

        div[data-testid="stButton"] > button {
            border-radius: 6px !important; 
            font-weight: 600 !important;
            transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1) !important; 
        }
        div[data-testid="stButton"] > button:hover {
            transform: translateY(-2px) !important; 
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1) !important;
        }

        @media (max-width: 768px) {
            .block-container {
                padding-top: 2rem !important;
                padding-left: 1rem !important;
                padding-right: 1rem !important;
            }
            h1 { font-size: 1.8rem !important; }
            h2 { font-size: 1.5rem !important; }
            div[data-testid="stMetricValue"] {
                font-size: 1.8rem !important;
            }
            div[style*="text-align: right;"] {
                text-align: left !important;
                margin-top: 10px !important;
            }
        }
    </style>
    """, unsafe_allow_html=True)

# --------------------------------
# FEATURE: CLASSIC ATS RESUME BUILDER
# --------------------------------
def render_resume_builder():
    """Renders a dynamic, AI-powered ATS resume builder."""
    st.markdown("---")
    st.header("📝 AI-Powered ATS Resume Builder")
    st.write("Fill out your details below. Use the ✨ **AI Enhance** button to instantly upgrade your bullet points!")

    if st.session_state.get('tailored_target_job'):
        st.success(f"✨ Pre-loaded with AI-tailored content for: **{st.session_state['tailored_target_job']}**")

    def enhance_exp_callback(idx):
        st.toast("✨ AI is rewriting your experience...", icon="🤖")
        current_text = st.session_state[f"exp_bullets_{idx}"]
        prompt = f"You are an expert tech recruiter. Rewrite these resume bullet points to be highly professional, impactful, and ATS-friendly. Start every line with a hyphen (-). Do not include any conversational text. Here are the points:\n{current_text}"
        st.session_state[f"exp_bullets_{idx}"] = ask_gemini(prompt)
        st.toast("✅ Enhancement complete!", icon="✅")

    def enhance_proj_callback(idx):
        st.toast("✨ AI is rewriting your project...", icon="🤖")
        current_text = st.session_state[f"proj_bullets_{idx}"]
        prompt = f"You are an expert tech recruiter. Rewrite these project bullet points to highlight technical skills and impact. Start every line with a hyphen (-). Do not include any conversational text. Here are the points:\n{current_text}"
        st.session_state[f"proj_bullets_{idx}"] = ask_gemini(prompt)
        st.toast("✅ Enhancement complete!", icon="✅")

    if 'exp_count' not in st.session_state: st.session_state['exp_count'] = 1
    if 'proj_count' not in st.session_state: st.session_state['proj_count'] = 1

    if 'exp_bullets_0' not in st.session_state:
        st.session_state['exp_bullets_0'] = "- Developed RESTful APIs using Python, improving data retrieval speeds by 15%.\n- Collaborated with frontend team to integrate backend services."
    if 'proj_bullets_0' not in st.session_state:
        st.session_state['proj_bullets_0'] = "- Built an interactive dashboard using Streamlit and Pandas.\n- Implemented a recommendation algorithm using Scikit-Learn."

    # --- 1. Personal Details ---
    st.subheader("1. Personal Details")
    col1, col2 = st.columns(2)
    first_name = col1.text_input("First Name *", value=st.session_state.get('first_name', ''), placeholder="Alex")
    last_name = col2.text_input("Last Name *", value=st.session_state.get('last_name', ''))
    
    col3, col4 = st.columns(2)
    email = col3.text_input("Email Address *", value=st.session_state.get('user_email', ''), placeholder="ALEX@email.com")
    phone = col4.text_input("Phone Number", placeholder="(555) 012-3456")
    
    col5, col6 = st.columns(2)
    location = col5.text_input("City, State", placeholder="New York , NY")
    linkedin = col6.text_input("LinkedIn / Portfolio URL", placeholder="linkedin.com/in/ALEX")

    # --- 2. Professional Summary ---
    st.subheader("2. Professional Summary")
    default_summary = st.session_state.get('tailored_summary', '')
    summary = st.text_area(
        "Short summary of your background",
        value=default_summary,
        placeholder="Detail-oriented Software Engineer with a strong foundation in backend development and data analysis. Passionate about building scalable applications and leveraging machine learning."
    )

    # --- 3. Education ---
    st.subheader("3. Education")
    col_ed1, col_ed2 = st.columns(2)
    degree = col_ed1.text_input("Degree / Program", placeholder="B.Tech in Computer Science")
    school = col_ed2.text_input("University / Institution", placeholder="DAV Institute of Engineering & Technology")
    grad_date = st.text_input("Graduation Date (e.g., Expected May 2026)", placeholder="Expected 2027")

    # --- 4. Work Experience ---
    st.subheader("4. Work Experience")
    experiences = []
    
    for i in range(st.session_state['exp_count']):
        st.markdown(f"**💼 Role {i+1}**")
        col_e1, col_e2 = st.columns(2)
        job_title = col_e1.text_input("Job Title", key=f"job_title_{i}", placeholder="Software Engineering Intern" if i==0 else "")
        company = col_e2.text_input("Company Name", key=f"company_{i}", placeholder="TechNova Solutions" if i==0 else "")
        job_dates = st.text_input("Dates (e.g., Jun 2025 - Aug 2025)", key=f"job_dates_{i}", placeholder="Jun 2025 - Aug 2025" if i==0 else "")
        
        st.write("Job Description (Bullet Points)")
        c_text, c_btn = st.columns([4, 1])
        with c_text:
            bullets = st.text_area("Bullets", key=f"exp_bullets_{i}", label_visibility="collapsed", height=120)
        with c_btn:
            st.button("✨ Enhance via AI", key=f"ai_exp_{i}", on_click=enhance_exp_callback, args=(i,))
                    
        experiences.append({"title": job_title, "company": company, "dates": job_dates, "bullets": bullets})
        st.markdown("---")

    if st.button("➕ Add Another Job"):
        st.session_state['exp_count'] += 1
        st.session_state[f"exp_bullets_{st.session_state['exp_count']-1}"] = "- Add your responsibilities here..."
        st.rerun()

    # --- 5. Projects ---
    st.subheader("5. Key Projects")
    projects = []
    
    for i in range(st.session_state['proj_count']):
        st.markdown(f"**🚀 Project {i+1}**")
        col_p1, col_p2 = st.columns(2)
        proj_name = col_p1.text_input("Project Name", key=f"proj_name_{i}", placeholder="E-Commerce Analytics Dashboard" if i==0 else "")
        proj_role = col_p2.text_input("Your Role", key=f"proj_role_{i}", placeholder="Lead Developer" if i==0 else "")
        proj_dates = st.text_input("Dates", key=f"proj_dates_{i}", placeholder="Jan 2025 - May 2025" if i==0 else "")
        
        st.write("Project Description (Bullet Points)")
        c_text_p, c_btn_p = st.columns([4, 1])
        with c_text_p:
            p_bullets = st.text_area("Project Bullets", key=f"proj_bullets_{i}", label_visibility="collapsed", height=100)
        with c_btn_p:
            st.button("✨ Enhance via AI", key=f"ai_proj_{i}", on_click=enhance_proj_callback, args=(i,))
                    
        projects.append({"name": proj_name, "role": proj_role, "dates": proj_dates, "bullets": p_bullets})
        st.markdown("---")

    if st.button("➕ Add Another Project"):
        st.session_state['proj_count'] += 1
        st.session_state[f"proj_bullets_{st.session_state['proj_count']-1}"] = "- Describe what you built..."
        st.rerun()

    # --- 6. Skills ---
    st.subheader("6. Core Skills")
    default_skills = st.session_state.get('tailored_skills', '')
    skills = st.text_input(
        "Technical Skills (Comma separated)",
        value=default_skills,
        placeholder="Python, SQL, Machine Learning, Data Analytics, Networking, Streamlit, Pandas"
    )

    st.markdown("---")
    
    # --- Generate PDF Logic ---
    if st.button("⬇️ Generate Professional PDF", type="primary", use_container_width=True):
        if not first_name or not email:
            st.error("⚠️ Please enter at least your First Name and Email.")
        else:
            with st.spinner("Compiling ATS-Compliant PDF..."):
                pdf = FPDF()
                pdf.add_page()
                pdf.set_auto_page_break(auto=True, margin=15)
                
                def clean_text_pdf(text):
                    text = text.replace("•", "-").replace("⭐", "").replace("✨", "")
                    return text.encode('latin-1', 'replace').decode('latin-1')

                full_name = f"{first_name} {last_name}".strip()
                pdf.set_font("Times", "B", 24)
                pdf.cell(0, 10, clean_text_pdf(full_name), ln=True, align="C")
                
                contact_info = []
                if location: contact_info.append(location)
                if phone: contact_info.append(phone)
                if email: contact_info.append(email)
                if linkedin: contact_info.append(linkedin)
                
                pdf.set_font("Times", "", 10)
                pdf.cell(0, 5, clean_text_pdf(" | ".join(contact_info)), ln=True, align="C")
                pdf.ln(4)

                def draw_section_header(title):
                    pdf.set_font("Times", "B", 11)
                    pdf.cell(0, 6, clean_text_pdf(title), ln=True, align="L")
                    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
                    pdf.ln(2)

                if summary:
                    draw_section_header("PROFESSIONAL SUMMARY")
                    pdf.set_font("Times", "", 10)
                    pdf.multi_cell(0, 5, clean_text_pdf(summary))
                    pdf.ln(4)

                if degree or school:
                    draw_section_header("EDUCATION")
                    pdf.set_font("Times", "B", 10)
                    pdf.cell(0, 5, clean_text_pdf(school), ln=True)
                    pdf.set_font("Times", "", 10)
                    pdf.cell(0, 5, clean_text_pdf(f"{degree} | {grad_date}"), ln=True)
                    pdf.ln(4)

                draw_section_header("WORK EXPERIENCE")
                for exp in experiences:
                    if exp["title"] or exp["company"]:
                        pdf.set_font("Times", "B", 10)
                        pdf.cell(0, 5, clean_text_pdf(exp["title"]), ln=True)
                        pdf.set_font("Times", "I", 10)
                        pdf.cell(0, 5, clean_text_pdf(f"{exp['company']} | {exp['dates']}"), ln=True)
                        
                        pdf.set_font("Times", "", 10)
                        for line in exp["bullets"].split('\n'):
                            if line.strip():
                                bullet = line.strip() if line.strip().startswith("-") else f"- {line.strip()}"
                                pdf.set_x(15) 
                                pdf.multi_cell(0, 5, clean_text_pdf(bullet))
                        pdf.ln(2)
                pdf.ln(2)

                draw_section_header("PROJECTS")
                for proj in projects:
                    if proj["name"]:
                        pdf.set_font("Times", "B", 10)
                        pdf.cell(0, 5, clean_text_pdf(proj["name"]), ln=True)
                        pdf.set_font("Times", "I", 10)
                        pdf.cell(0, 5, clean_text_pdf(f"{proj['role']} | {proj['dates']}"), ln=True)
                        
                        pdf.set_font("Times", "", 10)
                        for line in proj["bullets"].split('\n'):
                            if line.strip():
                                bullet = line.strip() if line.strip().startswith("-") else f"- {line.strip()}"
                                pdf.set_x(15)
                                pdf.multi_cell(0, 5, clean_text_pdf(bullet))
                        pdf.ln(2)
                pdf.ln(2)

                if skills:
                    draw_section_header("TECHNICAL SKILLS")
                    pdf.set_font("Times", "", 10)
                    skills_list = [s.strip() for s in skills.split(',') if s.strip()]
                    pdf.multi_cell(0, 5, clean_text_pdf(", ".join(skills_list)))

                pdf_bytes = pdf.output()

            st.success("✨ Professional PDF Resume Generated Successfully!")
            st.session_state['resume_count'] = st.session_state.get('resume_count', 0) + 1
            st.download_button(
                label="📥 Click Here to Download PDF",
                data=bytes(pdf_bytes),
                file_name=f"{first_name}_{last_name}_Resume.pdf",
                mime="application/pdf"
            )

# ==========================================
# PAGE ROUTING FUNCTIONS
# ==========================================

def render_home():
    """Renders the landing dashboard with dynamic stats."""
    st.title("Career Command Center")
    st.markdown("<p style='color: #6B7280; font-size: 1.1rem; margin-top: -10px;'>Welcome to your personal workspace. Track your progress, build your resume, and let AI find your next big opportunity.</p>", unsafe_allow_html=True)
    st.markdown("---")
    
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM jobs")
        job_count = c.fetchone()[0]
        conn.close()
    except:
        job_count = 0
        
    highest_match = st.session_state.get('highest_match', 0)
    match_display = f"{highest_match}%" if highest_match > 0 else "N/A"
    match_delta = "Top Match" if highest_match >= 75 else ("Run a match!" if highest_match == 0 else "Needs Improvement")
    
    resume_count = st.session_state.get('resume_count', 0)
    
    col1, col2, col3 = st.columns(3)
    col1.metric(label="Active Jobs Scanned", value=f"{job_count:,}", delta="Live Database")
    col2.metric(label="Profile Match Strength", value=match_display, delta=match_delta)
    col3.metric(label="Resumes Generated", value=str(resume_count), delta="This Session")
    
    st.markdown("---")
    st.subheader("🚀 Quick Actions")
    c1, c2 = st.columns(2)
    with c1:
        st.info("💡 **Tip:** Use **✨ Tailor Resume** inside any matched job card to customize your summary and bullets before generating your PDF.")
    with c2:
        st.success("🎯 **Goal:** Try hitting a 90%+ match score on your next job application by following the AI learning roadmap!")

def render_job_match():
    """Renders the AI Job Matching engine with compact cards, persistent expander, and AI Resume Tailoring."""
    st.title("🔍 AI Job Match Engine")
    st.markdown("<p style='color: #6B7280; font-size: 1.1rem; margin-top: -10px;'>Upload your latest resume below. Our neural network will instantly analyze your skills and compare them against live job postings.</p>", unsafe_allow_html=True)
    st.markdown("---")
    
    if 'resume_processed' not in st.session_state:
        st.session_state['resume_processed'] = False
    if 'top_matches' not in st.session_state:
        st.session_state['top_matches'] = None
    if 'current_file_name' not in st.session_state:
        st.session_state['current_file_name'] = ""
    if 'resume_text' not in st.session_state:
        st.session_state['resume_text'] = ""
    if 'raw_resume_text' not in st.session_state:
        st.session_state['raw_resume_text'] = ""

    uploaded_file = st.file_uploader("Upload Resume (PDF)", type=["pdf"])

    if uploaded_file is not None:
        if st.session_state['current_file_name'] != uploaded_file.name:
            loading_placeholder = st.empty()
            with loading_placeholder.container():
                lottie_anim = load_lottieurl("https://assets2.lottiefiles.com/packages/lf20_bhebjzpu.json")
                if lottie_anim:
                    st_lottie(lottie_anim, height=250, key="loading_ai")
                st.markdown("<h4 style='text-align: center; color: #0066CC;'>Calculating Semantic Match Scores...</h4>", unsafe_allow_html=True)
                
                raw_resume_text = extract_text_from_pdf(uploaded_file)
                resume_text = clean_text(raw_resume_text)

                conn = sqlite3.connect(DB_NAME)
                df = pd.read_sql_query("SELECT title, company, location, description, link, source FROM jobs", conn)
                conn.close()

                df = df.drop_duplicates(subset="link")

                if df.empty:
                    loading_placeholder.empty()
                    st.warning("No jobs available in the database. Please fetch jobs first using the sidebar.")
                else:
                    job_descriptions = (df["title"] + " " + df["description"]).apply(clean_text).tolist()
                    scores = calculate_similarity(resume_text, job_descriptions)

                    df["match_score"] = scores
                    df = df.sort_values(by="match_score", ascending=False)
                    
                    if not df.empty:
                        top_raw_score = df["match_score"].iloc[0]
                        st.session_state['highest_match'] = int(max(0.0, min(1.0, float(top_raw_score))) * 100)
                    
                    top_jobs = df.head(5).drop_duplicates(subset=['link'])
                    st.session_state['top_matches'] = top_jobs
                    st.session_state['resume_text'] = resume_text
                    st.session_state['raw_resume_text'] = raw_resume_text
                    st.session_state['resume_processed'] = True
                    st.session_state['current_file_name'] = uploaded_file.name

                    for i in range(5):
                        st.session_state.pop(f"gap_result_{i}", None)
                        st.session_state.pop(f"road_result_{i}", None)
                        st.session_state.pop(f"tailor_result_{i}", None)
                        st.session_state.pop(f"card_view_{i}", None)
                        st.session_state[f"expander_open_{i}"] = False
                    
                loading_placeholder.empty()

    if st.session_state['resume_processed'] and st.session_state['top_matches'] is not None:
        st.markdown("---")
        st.subheader("🎯 Top Curated Matches")

        top_jobs = st.session_state['top_matches']
        resume_text = st.session_state['resume_text']
        raw_resume = st.session_state.get('raw_resume_text', resume_text)

        def clean_html(text):
            clean = re.compile('<.*?>')
            return re.sub(clean, '', text)

        def keep_card_open(card_idx):
            st.session_state[f"expander_open_{card_idx}"] = True

        for idx, row in top_jobs.reset_index().iterrows():
            with st.container(border=True):
                card_col1, card_col2 = st.columns([3, 1])
                
                with card_col1:
                    st.subheader(row["title"])
                    st.markdown(f"**🏢 {row['company']}** &nbsp; | &nbsp; **📍 {row['location']}** &nbsp; | &nbsp; 🌐 {row['source']}")
                
                with card_col2:
                    raw_score = row['match_score']
                    safe_score = max(0.0, min(1.0, float(raw_score)))
                    score_percentage = int(safe_score * 100)
                    
                    if score_percentage >= 80: color = "#10B981"
                    elif score_percentage >= 60: color = "#F59E0B"
                    else: color = "#EF4444"
                        
                    fig = go.Figure(go.Indicator(
                        mode = "gauge+number",
                        value = score_percentage,
                        number = {'suffix': "%", 'font': {'color': color, 'size': 32, 'family': "Inter"}},
                        domain = {'x': [0, 1], 'y': [0, 1]},
                        gauge = {
                            'axis': {'range': [None, 100], 'visible': False},
                            'bar': {'color': color, 'thickness': 0.8},
                            'bgcolor': "#F3F4F6",
                            'borderwidth': 0,
                        }
                    ))
                    fig.update_layout(height=120, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="rgba(0,0,0,0)")
                    st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key=f"gauge_chart_{idx}")

                is_expanded = st.session_state.get(f"expander_open_{idx}", False)
                with st.expander("📄 View Job Description & AI Insights", expanded=is_expanded):
                    ai_clean_description = clean_html(row["description"])
                    
                    view_options = ["📄 Job Description", "⚠️ AI Skill Gap", "🗺️ AI Roadmap", "✨ Tailor Resume"]
                    selected_view = st.radio(
                        "Section",
                        view_options,
                        horizontal=True,
                        key=f"card_view_{idx}",
                        on_change=keep_card_open,
                        args=(idx,),
                        label_visibility="collapsed"
                    )
                    st.markdown("---")
                    
                    if selected_view == "📄 Job Description":
                        beautiful_desc = format_raw_job_description(row["description"])
                        st.markdown(beautiful_desc)
                        st.markdown("<br>", unsafe_allow_html=True)
                        
                        col_btn1, col_btn2 = st.columns([2, 2])
                        with col_btn1:
                            st.markdown(f"<a href='{row['link']}' target='_blank'><button style='background-color: #0066CC; color: white; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer; font-weight: bold; width: 100%;'>🔗 Apply on Original Site</button></a>", unsafe_allow_html=True)
                        with col_btn2:
                            current_user = st.session_state.get('user_email', 'Guest')
                            if st.button("⭐ Save Job to Profile", key=f"save_btn_{idx}", use_container_width=True):
                                st.session_state[f"expander_open_{idx}"] = True
                                success = save_jobs_for_users(current_user, row['title'], row['company'], row['link'])
                                if success:
                                    st.toast("Job saved to your dashboard! 📁", icon="✅")
                                    st.rerun() 
                                else:
                                    st.toast("You already saved this job!", icon="⚠️")
                    
                    elif selected_view == "⚠️ AI Skill Gap":
                        st.info("💡 Want to know what you're missing? Ask AI to compare your resume to this specific job.")
                        if st.button("Generate Skill Gap Analysis ✨", key=f"gap_btn_{idx}"):
                            st.session_state[f"expander_open_{idx}"] = True
                            with st.spinner(f"AI is analyzing skill gaps for {row['company']}..."):
                                prompt = (
                                    "You are an expert career coach. Compare the candidate's resume to the job description below. "
                                    "List ONLY the specific skills, tools, or experience required by the job that are MISSING from the resume. "
                                    "Format each item on its own line starting with '- **Skill/Area:** brief explanation'. "
                                    "Do NOT include any greeting, intro, or closing question. "
                                    "If there are no missing skills, output only: 'Strong match! No major missing skills.'\n\n"
                                    f"Job Title: {row['title']}\n"
                                    f"Job Description: {ai_clean_description}\n"
                                    f"Resume: {resume_text}"
                                )
                                st.session_state[f"gap_result_{idx}"] = ask_gemini(prompt)
                            st.rerun()
                        
                        if f"gap_result_{idx}" in st.session_state:
                            st.markdown("""
                            <div style='background-color: #FEF2F2; padding: 10px 15px; border-radius: 8px; border-left: 5px solid #EF4444; margin-top: 10px; margin-bottom: 10px;'>
                                <strong style='color: #991B1B; font-size: 1rem;'>⚠️ Missing Skills & Requirements</strong>
                            </div>
                            """, unsafe_allow_html=True)
                            st.markdown(st.session_state[f"gap_result_{idx}"])

                    elif selected_view == "🗺️ AI Roadmap":
                        st.info("💡 Need a plan? Ask AI to build a custom study guide based on your skill gaps.")
                        if st.button("Generate Learning Roadmap ✨", key=f"road_btn_{idx}"):
                            st.session_state[f"expander_open_{idx}"] = True
                            existing_gap = st.session_state.get(f"gap_result_{idx}", "")
                            gap_context = f"\nIdentified Skill Gaps:\n{existing_gap}\n" if existing_gap else ""
                            with st.spinner("AI is building a learning roadmap..."):
                                roadmap_prompt = (
                                    "You are a senior technical mentor. Analyze the candidate's resume against the target job description "
                                    "and create a step-by-step learning roadmap ordered logically from foundational to advanced.\n"
                                    "STRICT FORMATTING RULES:\n"
                                    "- Output ONLY a clean Markdown numbered list where EACH step starts on a new line with a blank line between steps.\n"
                                    "- Format each step as: `1. **Topic / Skill Name:** Clear, actionable 1-2 sentence study and practice task.`\n"
                                    "- Do NOT combine steps into a single paragraph.\n"
                                    "- Do NOT include any greeting, introduction, sign-off, or follow-up questions.\n\n"
                                    f"Target Job Title: {row['title']}\n"
                                    f"Job Description: {ai_clean_description}\n"
                                    f"Candidate Resume: {resume_text}"
                                    f"{gap_context}"
                                )
                                st.session_state[f"road_result_{idx}"] = ask_gemini(roadmap_prompt)
                            st.rerun()
                        
                        if f"road_result_{idx}" in st.session_state:
                            st.markdown("""
                            <div style='background-color: #F0FDF4; padding: 10px 15px; border-radius: 8px; border-left: 5px solid #10B981; margin-top: 10px; margin-bottom: 10px;'>
                                <strong style='color: #065F46; font-size: 1rem;'>🗺️ Recommended Learning Roadmap</strong>
                            </div>
                            """, unsafe_allow_html=True)
                            st.markdown(st.session_state[f"road_result_{idx}"])

                    elif selected_view == "✨ Tailor Resume":
                        st.info("💡 Optimize your resume specifically for this role without fabricating experience, then load it into the PDF Builder.")
                        if st.button("Tailor My Resume for This Job ✨", key=f"tailor_btn_{idx}"):
                            st.session_state[f"expander_open_{idx}"] = True
                            with st.spinner(f"AI is tailoring your resume for {row['title']}..."):
                                tailor_prompt = (
                                    "Act as an expert ATS Resume Writer. Tailor the candidate's resume for the target job description below. "
                                    "Strictly base improvements on the candidate's actual background—do NOT invent fake degrees or fake companies.\n\n"
                                    "Output using these exact three sections:\n"
                                    "### Tailored Professional Summary\n"
                                    "(Write a crisp 2-3 sentence summary aligned with this role)\n\n"
                                    "### Optimized Experience & Project Bullets\n"
                                    "(Write 4-5 high-impact, action-verb bullet points starting with '-' that highlight relevant skills and keywords from the JD)\n\n"
                                    "### Recommended Skills Line\n"
                                    "(A single comma-separated list of the candidate's skills plus matching JD keywords)\n\n"
                                    "STRICT RULES: Output ONLY these three sections. No intro or outro.\n\n"
                                    f"Target Job Title: {row['title']}\n"
                                    f"Job Description:\n{ai_clean_description[:2500]}\n\n"
                                    f"Candidate Resume:\n{raw_resume[:3000]}"
                                )
                                st.session_state[f"tailor_result_{idx}"] = ask_gemini(tailor_prompt)
                            st.rerun()

                        if f"tailor_result_{idx}" in st.session_state:
                            tailored_md = st.session_state[f"tailor_result_{idx}"]
                            st.markdown("""
                            <div style='background-color: #EFF6FF; padding: 10px 15px; border-radius: 8px; border-left: 5px solid #0066CC; margin-top: 10px; margin-bottom: 10px;'>
                                <strong style='color: #1E40AF; font-size: 1rem;'>✨ ATS-Tailored Resume Content</strong>
                            </div>
                            """, unsafe_allow_html=True)
                            st.markdown(tailored_md)

                            if st.button("📥 Send Tailored Content to Resume Builder", key=f"send_builder_{idx}", type="primary", use_container_width=True):
                                # Parse sections cleanly to pre-fill the Resume Builder
                                sum_match = re.search(r"### Tailored Professional Summary\s*(.*?)\s*### Optimized Experience", tailored_md, re.DOTALL)
                                bul_match = re.search(r"### Optimized Experience & Project Bullets\s*(.*?)\s*### Recommended Skills Line", tailored_md, re.DOTALL)
                                skl_match = re.search(r"### Recommended Skills Line\s*(.*)", tailored_md, re.DOTALL)

                                if sum_match:
                                    st.session_state['tailored_summary'] = sum_match.group(1).strip()
                                if bul_match:
                                    st.session_state['proj_bullets_0'] = bul_match.group(1).strip()
                                if skl_match:
                                    st.session_state['tailored_skills'] = skl_match.group(1).strip().lstrip("-").strip()

                                st.session_state['tailored_target_job'] = f"{row['title']} ({row['company']})"
                                st.session_state['nav_page'] = "📝 Resume Builder"
                                st.rerun()

            st.markdown("<br>", unsafe_allow_html=True) 
    else:
        st.info("👆 Upload your resume to initiate the matching process.")

# ==========================================
# MAIN DASHBOARD CONTROLLER
# ==========================================
def main():
    apply_dashboard_css()
    init_db()

    current_user = st.session_state.get('user_email', 'Guest')
    
    st.sidebar.title(f"Welcome, {st.session_state.get('first_name', current_user)}!")
    st.sidebar.divider()
    
    nav_options = ["🏠 Dashboard Home", "🔍 AI Job Match", "📝 Resume Builder"]
    if 'nav_page' not in st.session_state:
        st.session_state['nav_page'] = nav_options[0]

    page = st.sidebar.radio("Workspace Navigation", nav_options, key="nav_page")
    
    st.sidebar.divider()
    st.sidebar.header("Data Controls")
    if st.sidebar.button("🔄 Fetch Latest Jobs", use_container_width=True):
        with st.spinner("Fetching jobs from APIs and RSS feeds..."):
            new_jobs = fetch_rss_jobs()
            st.sidebar.success(f"{new_jobs} jobs added!")
            
    # --- SAVED JOBS DASHBOARD (Sidebar) ---
    with st.sidebar.expander("📁 View My Saved Jobs", expanded=False):
        saved_jobs_df = get_saved_jobs(current_user)
        
        if saved_jobs_df.empty:
            st.info("You haven't saved any jobs yet. Start exploring!")
        else:
            for i, row in saved_jobs_df.iterrows():
                link = row['job_link']
                title = row.get('title', 'Saved Job') 
                company = row.get('company', 'View Details')
                
                st.markdown(f"**{title}**\n*{company}*")
                
                col_sb1, col_sb2 = st.columns(2)
                with col_sb1:
                    st.link_button("View", link, use_container_width=True)
                with col_sb2:
                    if st.button("❌ Unsave", key=f"unsave_sidebar_{i}", use_container_width=True):
                        remove_saved_job(current_user, link)
                        st.rerun() 
                st.divider()

    st.sidebar.divider()
    if st.sidebar.button("🚪 Logout", use_container_width=True):
        st.session_state['logged_in'] = False
        st.session_state['user_email'] = None
        st.session_state['role'] = None
        st.rerun()

    if page == "🏠 Dashboard Home":
        render_home()
    elif page == "🔍 AI Job Match":
        render_job_match()
    elif page == "📝 Resume Builder":
        render_resume_builder()