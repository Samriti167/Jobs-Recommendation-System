import io
import math
import random
import textwrap
import urllib.parse
import requests
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from ai_engine import ask_gemini, extract_text_from_pdf, clean_text, calculate_similarity, extract_skills
from backend import init_db, publish_recruiter_job, get_recruiter_jobs, get_all_jobs

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


def generate_jd(title, company, location, skills, experience, mode):
    prompt = f"""
    Act as an expert HR Recruiter. Write a professional, compelling, and formatting-rich 450-500 word job description.
    
    Job Title: {title}
    Company: {company}
    Location: {location}
    Required Skills: {skills}
    Experience Level: {experience}
    Work Mode: {mode}
    
    STRICT RULES:
    - Output ONLY the formatted Markdown job description. Do not include any conversational intro or outro.
    - Format using these exact headings:
    ### About {company}
    ### About the Role
    ### Key Responsibilities
    (Use bullet points starting with '-')
    ### Required Qualifications & Skills
    (Use bullet points starting with '-')
    ### What We Offer
    (Use bullet points starting with '-')
    """
    return ask_gemini(prompt)


def generate_promo_posts(jd_text, company, title, platform, tone, apply_cta):
    platform_rules = {
        "LinkedIn": (
            "Write a high-engagement LinkedIn hiring post (180-250 words). "
            "Use a strong scroll-stopping hook on line 1, clean spacing, 4-5 bullet points highlighting the role/tech stack, "
            "a clear call-to-action, and 5-7 relevant tech/hiring hashtags at the end."
        ),
        "X (Twitter)": (
            "Write a crisp 2-tweet hiring thread separated by '---'. "
            "Tweet 1 (under 270 chars): High-energy hiring hook + role + core stack + location/remote. "
            "Tweet 2 (under 270 chars): Key perks/impact + clear CTA + 3 targeted hashtags."
        ),
        "WhatsApp / Telegram": (
            "Write a clean, scannable community/college placement broadcast message (120-160 words). "
            "Use bold *text* markers for Role, Company, Location, Key Skills, and Apply Link so it formats cleanly in WhatsApp/Telegram."
        )
    }

    prompt = f"""
    Act as an expert Employer Branding & Talent Marketing Specialist.
    Create a ready-to-publish hiring post based on the job details below.
    
    Target Platform: {platform}
    Tone: {tone}
    Company: {company}
    Job Title: {title}
    Application Call-To-Action / Link: {apply_cta if apply_cta else "Apply via our careers portal / DM for details"}
    
    Platform Guidelines:
    {platform_rules[platform]}
    
    Job Description Reference:
    {jd_text}
    
    STRICT RULES:
    - Output ONLY the ready-to-post social media copy.
    - Do NOT include any conversational intro, explanation, or closing remarks.
    """
    return ask_gemini(prompt)


def _load_poster_font(size, bold=False):
    """Loads clean TrueType fonts on Windows/Linux/Mac with graceful fallback."""
    font_candidates = (
        ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
        if bold else
        ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    )
    for fname in font_candidates:
        try:
            return ImageFont.truetype(fname, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip("#")
    return tuple(int(hex_str[i:i + 2], 16) for i in (0, 2, 4))


def _generate_procedural_tech_bg(W, H, palette):
    """Fallback high-tech gradient + neural node-network diagram canvas."""
    c1 = _hex_to_rgb(palette["bg_top"])
    c2 = _hex_to_rgb(palette["bg_bottom"])
    accent = _hex_to_rgb(palette["accent"])

    # Smooth vertical/diagonal gradient
    base = Image.new("RGB", (W, H), c1)
    draw = ImageDraw.Draw(base)
    for y in range(H):
        ratio = y / float(H)
        r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
        g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
        b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # Subtle architectural dot matrix
    dot_color = (
        min(255, c1[0] + 28),
        min(255, c1[1] + 32),
        min(255, c1[2] + 40),
    )
    for gx in range(40, W, 48):
        for gy in range(40, H, 48):
            draw.ellipse([gx - 1, gy - 1, gx + 1, gy + 1], fill=dot_color)

    # Right-side isometric/neural network diagram
    rng = random.Random(42)
    nodes = []
    for _ in range(18):
        nx = rng.randint(580, 1020)
        ny = rng.randint(90, 920)
        nodes.append((nx, ny))

    line_col = (
        int(accent[0] * 0.45 + c2[0] * 0.55),
        int(accent[1] * 0.45 + c2[1] * 0.55),
        int(accent[2] * 0.45 + c2[2] * 0.55),
    )
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            dist = math.hypot(nodes[i][0] - nodes[j][0], nodes[i][1] - nodes[j][1])
            if dist < 240:
                draw.line([nodes[i], nodes[j]], fill=line_col, width=2)

    for (nx, ny) in nodes:
        draw.ellipse([nx - 10, ny - 10, nx + 10, ny + 10], fill=c2, outline=accent, width=2)
        draw.ellipse([nx - 4, ny - 4, nx + 4, ny + 4], fill=accent)

    return base


def _fetch_ai_poster_background(title, theme_style, W=1080, H=1080):
    """Fetches a rich 3D abstract tech artwork background with zero text."""
    prompt = (
        f"Abstract futuristic 3D isometric technology workspace and glowing neural network nodes illustration "
        f"for {title} career recruitment banner, {theme_style}, sleek dark minimalist left side for typography, "
        f"3D geometric glass shapes and glowing light trails on the right side, ultra clean studio lighting, "
        f"digital art, 8k resolution, strictly no text, no letters, no words, no numbers, no watermarks"
    )
    encoded_prompt = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={W}&height={H}&nologo=true&seed={random.randint(1, 9999)}"
    try:
        resp = requests.get(url, timeout=14)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image"):
            img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            return img.resize((W, H), Image.Resampling.LANCZOS)
    except Exception:
        pass
    return None


def create_hiring_poster(title, company, location, skills_text, apply_cta, theme="Corporate Royal Blue", use_ai_art=True):
    """Generates an agency-grade 1080x1080 PNG Hiring Poster with AI artwork, glassmorphism, and QR code."""
    themes = {
        "Corporate Royal Blue": {
            "bg_top": "#090D16",
            "bg_bottom": "#0F172A",
            "accent": "#38BDF8",
            "badge_bg": "#0284C7",
            "badge_fg": "#FFFFFF",
            "title_fg": "#FFFFFF",
            "sub_fg": "#CBD5E1",
            "pill_bg": (15, 23, 42, 210),
            "pill_border": "#38BDF8",
            "pill_fg": "#E0F2FE",
            "cta_bg": "#38BDF8",
            "cta_fg": "#090D16",
            "ai_style": "deep navy and glowing cyan electric blue accents",
        },
        "Midnight Dark Tech": {
            "bg_top": "#09090B",
            "bg_bottom": "#181028",
            "accent": "#C084FC",
            "badge_bg": "#9333EA",
            "badge_fg": "#FFFFFF",
            "title_fg": "#FAFAFA",
            "sub_fg": "#D4D4D8",
            "pill_bg": (24, 16, 40, 215),
            "pill_border": "#C084FC",
            "pill_fg": "#F3E8FF",
            "cta_bg": "#C084FC",
            "cta_fg": "#09090B",
            "ai_style": "obsidian black with neon violet and magenta cyber glow",
        },
        "Emerald Startup": {
            "bg_top": "#041F1A",
            "bg_bottom": "#064E3B",
            "accent": "#34D399",
            "badge_bg": "#10B981",
            "badge_fg": "#022C22",
            "title_fg": "#FFFFFF",
            "sub_fg": "#D1FAE5",
            "pill_bg": (2, 44, 34, 215),
            "pill_border": "#34D399",
            "pill_fg": "#ECFDF5",
            "cta_bg": "#34D399",
            "cta_fg": "#022C22",
            "ai_style": "deep forest dark green with glowing emerald mint accents",
        },
    }
    palette = themes.get(theme, themes["Corporate Royal Blue"])
    W, H = 1080, 1080

    # 1. Generate AI artwork background or fall back to procedural tech diagram
    bg_img = _fetch_ai_poster_background(title, palette["ai_style"], W, H) if use_ai_art else None
    if bg_img is None:
        bg_img = _generate_procedural_tech_bg(W, H, palette)

    # 2. Apply directional dark gradient scrim on the left so typography pops effortlessly
    base_rgba = bg_img.convert("RGBA")
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    scrim_draw = ImageDraw.Draw(scrim)
    dark_base = _hex_to_rgb(palette["bg_top"])
    for x in range(W):
        # Heavy dark scrim on left (alpha ~235), fading gently on right (alpha ~105) to reveal 3D illustration
        ratio = x / float(W)
        alpha = int(238 * (1 - ratio * 0.55))
        scrim_draw.line([(x, 0), (x, H)], fill=(dark_base[0], dark_base[1], dark_base[2], alpha))
    base_rgba = Image.alpha_composite(base_rgba, scrim)

    # 3. Frosted Glassmorphic Card Frame
    margin = 56
    glass_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glass_draw = ImageDraw.Draw(glass_layer)
    glass_draw.rounded_rectangle(
        [margin, margin, W - margin, H - margin],
        radius=34,
        fill=(dark_base[0], dark_base[1], dark_base[2], 145),
        outline=palette["accent"],
        width=3,
    )
    # Top glowing bar
    glass_draw.rounded_rectangle([margin + 44, margin + 40, margin + 170, margin + 52], radius=6, fill=palette["accent"])
    base_rgba = Image.alpha_composite(base_rgba, glass_layer)

    draw = ImageDraw.Draw(base_rgba)

    # Fonts
    font_company = _load_poster_font(34, bold=True)
    font_badge = _load_poster_font(28, bold=True)
    font_title = _load_poster_font(64, bold=True)
    font_meta = _load_poster_font(29, bold=False)
    font_section = _load_poster_font(24, bold=True)
    font_pill = _load_poster_font(25, bold=True)
    font_cta = _load_poster_font(26, bold=True)
    font_qr_lbl = _load_poster_font(18, bold=True)

    x_left = margin + 44
    y_cursor = margin + 78

    # Company Name
    draw.text((x_left, y_cursor), company.upper(), fill=palette["accent"], font=font_company)
    y_cursor += 60

    # "WE ARE HIRING!" Pill Badge
    badge_text = "WE ARE HIRING!"
    badge_bbox = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = (badge_bbox[2] - badge_bbox[0]) + 42
    bh = (badge_bbox[3] - badge_bbox[1]) + 22
    draw.rounded_rectangle([x_left, y_cursor, x_left + bw, y_cursor + bh], radius=12, fill=palette["badge_bg"])
    draw.text((x_left + 21, y_cursor + 9), badge_text, fill=palette["badge_fg"], font=font_badge)
    y_cursor += bh + 38

    # Job Title (wrapped cleanly up to 3 lines)
    wrapped_title = textwrap.wrap(title.strip(), width=21)[:3]
    for line in wrapped_title:
        draw.text((x_left, y_cursor), line, fill=palette["title_fg"], font=font_title)
        y_cursor += 76

    y_cursor += 12

    # Location / Work Mode
    loc_display = f"Location: {location.strip() if location.strip() else 'Remote / Flexible'}"
    draw.text((x_left, y_cursor), loc_display, fill=palette["sub_fg"], font=font_meta)
    y_cursor += 60

    # Divider line
    draw.line([(x_left, y_cursor), (W - margin - 44, y_cursor)], fill=palette["accent"], width=2)
    y_cursor += 30

    # Key Skills Pills
    draw.text((x_left, y_cursor), "CORE TECH STACK & SKILLS", fill=palette["sub_fg"], font=font_section)
    y_cursor += 44

    raw_skills = [s.strip() for s in skills_text.split(",") if s.strip()]
    if not raw_skills:
        raw_skills = [s.title() for s in extract_skills(title + " " + skills_text)[:6]]
    if not raw_skills:
        raw_skills = ["Innovation", "Problem Solving", "Team Collaboration"]

    px, py = x_left, y_cursor
    # Leave room on bottom-right for QR code
    max_x = W - margin - 210
    for skill in raw_skills[:8]:
        sb = draw.textbbox((0, 0), skill, font=font_pill)
        pw = (sb[2] - sb[0]) + 34
        ph = (sb[3] - sb[1]) + 20
        if px + pw > max_x:
            px = x_left
            py += ph + 14
        if py + ph > H - margin - 140:
            break
        draw.rounded_rectangle(
            [px, py, px + pw, py + ph],
            radius=12,
            fill=palette["pill_bg"],
            outline=palette["pill_border"],
            width=2,
        )
        draw.text((px + 17, py + 8), skill, fill=palette["pill_fg"], font=font_pill)
        px += pw + 14

    # 4. Scannable QR Code in Bottom-Right Corner
    qr_target = apply_cta.strip() if (apply_cta and apply_cta.strip().startswith(("http://", "https://"))) else "https://jobmatcher.portal/careers"
    qr_size = 138
    qr_x = W - margin - 44 - qr_size
    qr_y = H - margin - 145 - qr_size

    if HAS_QRCODE:
        qr = qrcode.QRCode(version=1, box_size=4, border=1)
        qr.add_data(qr_target)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="#090D16", back_color="#FFFFFF").convert("RGBA")
        qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)

        # White rounded backing card for QR code
        draw.rounded_rectangle(
            [qr_x - 10, qr_y - 10, qr_x + qr_size + 10, qr_y + qr_size + 34],
            radius=14,
            fill="#FFFFFF",
            outline=palette["accent"],
            width=2,
        )
        base_rgba.paste(qr_img, (qr_x, qr_y))
        draw.text((qr_x + 8, qr_y + qr_size + 5), "SCAN TO APPLY", fill="#090D16", font=font_qr_lbl)

    # 5. Bottom CTA Banner
    cta_y1 = H - margin - 108
    cta_y2 = H - margin - 32
    draw.rounded_rectangle([x_left, cta_y1, W - margin - 44, cta_y2], radius=16, fill=palette["cta_bg"])
    cta_label = apply_cta.strip() if apply_cta and apply_cta.strip() else "Apply Now via Our Careers Portal"
    if len(cta_label) > 48:
        cta_label = cta_label[:45] + "..."
    cta_text = f"APPLY NOW: {cta_label}"
    draw.text((x_left + 24, cta_y1 + 21), cta_text, fill=palette["cta_fg"], font=font_cta)

    final_rgb = base_rgba.convert("RGB")
    buf = io.BytesIO()
    final_rgb.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def apply_recruiter_css():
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
        }
        div[data-testid="stButton"] > button {
            border-radius: 6px !important; 
            font-weight: 600 !important;
        }
    </style>
    """, unsafe_allow_html=True)


def main():
    apply_recruiter_css()
    init_db()

    st.title("🏢 Recruiter B2B Talent Studio")
    st.markdown("<p style='color: #6B7280; font-size: 1.05rem; margin-top: -10px;'>Draft AI-powered JDs, publish directly to the live candidate feed, rank applicants via semantic ATS, and generate social campaigns + hiring posters.</p>", unsafe_allow_html=True)
    
    st.sidebar.title(f"Welcome, {st.session_state.get('first_name', 'Recruiter')}!")
    st.sidebar.info("Account Type: Recruiter")

    recruiter_jobs_df = get_recruiter_jobs()
    all_jobs_df = get_all_jobs()
    st.sidebar.metric("Your Published Roles", len(recruiter_jobs_df))
    st.sidebar.metric("Total Active Roles in DB", len(all_jobs_df))

    if not recruiter_jobs_df.empty:
        with st.sidebar.expander("📋 Published Recruiter Roles", expanded=False):
            for _, r_job in recruiter_jobs_df.iterrows():
                st.markdown(f"**{r_job['title']}**\n*{r_job['company']} • {r_job['location']}*")
                st.divider()

    tab1, tab2, tab3 = st.tabs(["📝 AI JD Builder & Publisher", "📊 ATS Candidate Ranking", "📣 Social Promo Studio"])
    
    # ==========================================
    # TAB 1: AI JD BUILDER & LIVE DB PUBLISHER
    # ==========================================
    with tab1:
        st.header("AI Job Description Generator")
        st.write("Generate a structured job description and publish it directly to the live Job Seeker portal.")
        
        with st.form("jd_builder_form"):
            col1, col2 = st.columns(2)
            with col1:
                job_title = st.text_input("Job Title*", placeholder="e.g., Senior FastAPI Developer")
                company_name = st.text_input("Company Name*", placeholder="e.g., TechNova India")
                job_location = st.text_input("Location*", value="Bengaluru / Remote", placeholder="e.g., Jalandhar, Punjab / Remote")
            with col2:
                skills = st.text_input("Mandatory Skills*", placeholder="e.g., Python, PostgreSQL, Redis, Docker")
                experience = st.selectbox("Experience Level", ["Entry Level (0-1 yrs)", "Mid Level (2-4 yrs)", "Senior (5+ yrs)"])
                work_mode = st.selectbox("Work Mode", ["Remote", "Hybrid", "On-Site"])
            
            apply_url = st.text_input("Application Link or Recruiter Email (Optional)", placeholder="e.g., https://careers.technova.in/apply or hr@technova.in")
            submit_jd = st.form_submit_button("✨ Generate Job Description", type="primary", use_container_width=True)
            
        if submit_jd:
            if not job_title or not company_name or not skills:
                st.warning("Please fill out Job Title, Company Name, and Mandatory Skills.")
            else:
                with st.spinner("Gemini is drafting the job description..."):
                    jd_content = generate_jd(job_title, company_name, job_location, skills, experience, work_mode)
                    if jd_content.startswith("Error"):
                        st.error(jd_content)
                    else:
                        st.session_state['active_jd'] = {
                            "title": job_title,
                            "company": company_name,
                            "location": f"{job_location} ({work_mode})",
                            "skills": skills,
                            "apply_url": apply_url,
                            "content": jd_content
                        }
                        st.toast("Job Description generated!", icon="✅")

        if 'active_jd' in st.session_state and st.session_state['active_jd']:
            active = st.session_state['active_jd']
            st.markdown("---")
            st.subheader(f"Preview: {active['title']} at {active['company']}")
            
            with st.container(border=True):
                st.markdown(active['content'])
            
            act_col1, act_col2 = st.columns(2)
            with act_col1:
                if st.button("🚀 Publish Job to Live Candidate Portal", type="primary", use_container_width=True):
                    success, result_msg = publish_recruiter_job(
                        title=active['title'],
                        company=active['company'],
                        location=active['location'],
                        description=active['content'],
                        apply_link=active['apply_url']
                    )
                    if success:
                        st.success(f"Published! Candidates can now match with this role in real time. (Link: {result_msg})")
                        st.balloons()
                    else:
                        st.warning(result_msg)
            with act_col2:
                st.download_button(
                    label="📥 Download JD as Markdown",
                    data=active['content'],
                    file_name=f"{active['title'].replace(' ', '_')}_JD.md",
                    mime="text/markdown",
                    use_container_width=True
                )

    # ==========================================
    # TAB 2: ATS BATCH CANDIDATE RANKING
    # ==========================================
    with tab2:
        st.header("📊 Reverse ATS Candidate Ranking")
        st.write("Select a job role and upload multiple candidate PDF resumes. Our semantic neural engine will rank every applicant by match strength and extract skill overlaps.")

        jd_source = st.radio(
            "Select Target Job Description Source",
            ["Select from Database Jobs", "Paste Custom Job Description"],
            horizontal=True
        )

        target_job_title = ""
        target_jd_text = ""

        if jd_source == "Select from Database Jobs":
            jobs_df = get_all_jobs()
            if jobs_df.empty:
                st.warning("No jobs found in the database. Publish a job in Tab 1 or paste a custom JD.")
            else:
                jobs_df['display_label'] = jobs_df['title'] + " — " + jobs_df['company'] + " [" + jobs_df['source'] + "]"
                selected_label = st.selectbox("Choose Target Role", jobs_df['display_label'].tolist())
                selected_row = jobs_df[jobs_df['display_label'] == selected_label].iloc[0]
                target_job_title = f"{selected_row['title']} ({selected_row['company']})"
                target_jd_text = f"{selected_row['title']} {selected_row['description']}"
                with st.expander("View Selected Job Description", expanded=False):
                    st.markdown(selected_row['description'])
        else:
            target_job_title = st.text_input("Role Title", placeholder="e.g., Machine Learning Engineer")
            target_jd_text = st.text_area("Paste Job Description*", height=160, placeholder="Paste the full job requirements and responsibilities here...")

        uploaded_resumes = st.file_uploader(
            "Upload Candidate Resumes (PDF — Select Multiple)",
            type=["pdf"],
            accept_multiple_files=True
        )

        if st.button("⚡ Rank Candidates with Semantic ATS", type="primary", use_container_width=True):
            if not target_jd_text.strip():
                st.error("Please select or paste a target Job Description first.")
            elif not uploaded_resumes:
                st.error("Please upload at least one candidate PDF resume.")
            else:
                with st.spinner(f"Analyzing and ranking {len(uploaded_resumes)} candidate resumes..."):
                    cleaned_jd = clean_text(target_jd_text)
                    jd_skills = set(extract_skills(target_jd_text))

                    candidate_records = []
                    cleaned_resumes = []

                    for pdf_file in uploaded_resumes:
                        raw_text = extract_text_from_pdf(pdf_file)
                        c_text = clean_text(raw_text)
                        cand_skills = set(extract_skills(raw_text))

                        matched_skills = sorted(list(jd_skills.intersection(cand_skills)))
                        missing_skills = sorted(list(jd_skills.difference(cand_skills)))

                        candidate_records.append({
                            "Candidate File": pdf_file.name,
                            "raw_text": raw_text,
                            "matched_skills": matched_skills,
                            "missing_skills": missing_skills,
                            "all_detected_skills": sorted(list(cand_skills))
                        })
                        cleaned_resumes.append(c_text)

                    scores = calculate_similarity(cleaned_jd, cleaned_resumes)

                    for i, score in enumerate(scores):
                        pct = int(max(0.0, min(1.0, float(score))) * 100)
                        candidate_records[i]["Match Score (%)"] = pct
                        candidate_records[i]["Matched Skills"] = ", ".join(candidate_records[i]["matched_skills"]) if candidate_records[i]["matched_skills"] else "General Semantic Match"
                        candidate_records[i]["Missing Core Skills"] = ", ".join(candidate_records[i]["missing_skills"]) if candidate_records[i]["missing_skills"] else "None Detected"

                    ranked_candidates = sorted(candidate_records, key=lambda x: x["Match Score (%)"], reverse=True)
                    st.session_state['ats_ranked_results'] = ranked_candidates
                    st.session_state['ats_target_title'] = target_job_title or "Target Role"
                    st.session_state['ats_target_jd'] = target_jd_text
                    for k in list(st.session_state.keys()):
                        if k.startswith("cand_ai_verdict_"):
                            del st.session_state[k]

        if 'ats_ranked_results' in st.session_state and st.session_state['ats_ranked_results']:
            ranked = st.session_state['ats_ranked_results']
            st.markdown("---")
            st.subheader(f"🏆 Candidate Leaderboard — {st.session_state.get('ats_target_title', '')}")

            summary_df = pd.DataFrame([
                {
                    "Rank": idx + 1,
                    "Candidate File": c["Candidate File"],
                    "Match Score (%)": c["Match Score (%)"],
                    "Matched Skills": c["Matched Skills"],
                    "Missing Core Skills": c["Missing Core Skills"]
                }
                for idx, c in enumerate(ranked)
            ])

            st.dataframe(summary_df, use_container_width=True, hide_index=True)

            csv_data = summary_df.to_csv(index=False).encode('utf-8')
            st.download_button(
                label="📥 Export Ranked Shortlist (CSV)",
                data=csv_data,
                file_name="ATS_Candidate_Shortlist.csv",
                mime="text/csv"
            )

            st.markdown("### 🔍 Detailed Candidate Breakdown")
            for idx, cand in enumerate(ranked):
                score_pct = cand["Match Score (%)"]
                badge = "🟢 Strong Fit" if score_pct >= 75 else ("🟡 Moderate Fit" if score_pct >= 55 else "🔴 Low Fit")

                with st.container(border=True):
                    c1, c2 = st.columns([3, 1])
                    with c1:
                        st.markdown(f"#### #{idx + 1} — {cand['Candidate File']} &nbsp; ({badge})")
                        st.markdown(f"**✅ Matched Skills:** {cand['Matched Skills']}")
                        st.markdown(f"**⚠️ Missing Core Skills:** {cand['Missing Core Skills']}")
                    with c2:
                        color = "#10B981" if score_pct >= 75 else ("#F59E0B" if score_pct >= 55 else "#EF4444")
                        fig = go.Figure(go.Indicator(
                            mode="gauge+number",
                            value=score_pct,
                            number={'suffix': "%", 'font': {'color': color, 'size': 28, 'family': "Inter"}},
                            domain={'x': [0, 1], 'y': [0, 1]},
                            gauge={
                                'axis': {'range': [None, 100], 'visible': False},
                                'bar': {'color': color, 'thickness': 0.8},
                                'bgcolor': "#F3F4F6",
                                'borderwidth': 0,
                            }
                        ))
                        fig.update_layout(height=105, margin=dict(l=5, r=5, t=5, b=5), paper_bgcolor="rgba(0,0,0,0)")
                        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False}, key=f"ats_gauge_{idx}")

                    if st.button(f"🧠 Generate AI Recruiter Verdict for #{idx + 1}", key=f"verdict_btn_{idx}"):
                        with st.spinner("Gemini is evaluating candidate fit & interview focus areas..."):
                            verdict_prompt = (
                                "Act as a senior technical hiring manager. Evaluate this candidate's resume against the job description.\n"
                                "Provide a crisp, structured 3-part evaluation using Markdown bullets:\n"
                                "- **Hiring Verdict:** (Strong Hire / Interview / Hold) with 1-sentence justification.\n"
                                "- **Top Strengths:** 2 concrete strengths from their resume relevant to this role.\n"
                                "- **Suggested Interview Questions:** 2 targeted technical questions to probe their gaps.\n"
                                "Keep it concise and direct. No intro or outro.\n\n"
                                f"Job Description:\n{st.session_state.get('ats_target_jd', '')[:2500]}\n\n"
                                f"Candidate Resume:\n{cand['raw_text'][:3000]}"
                            )
                            st.session_state[f"cand_ai_verdict_{idx}"] = ask_gemini(verdict_prompt)

                    if f"cand_ai_verdict_{idx}" in st.session_state:
                        st.info(st.session_state[f"cand_ai_verdict_{idx}"])

    # ==========================================
    # TAB 3: GENERATIVE SOCIAL MEDIA PROMO STUDIO + HIRING POSTER
    # ==========================================
    with tab3:
        st.header("📣 Generative Social Media Promo Studio")
        st.write("Generate an agency-grade **1080×1080 PNG Hiring Poster** (with AI 3D tech artwork + QR code) and a platform-tailored **Social Media Caption**.")

        active_jd_data = st.session_state.get('active_jd', {})
        default_title = active_jd_data.get('title', '')
        default_company = active_jd_data.get('company', '')
        default_location = active_jd_data.get('location', 'Remote / India')
        default_skills = active_jd_data.get('skills', '')
        default_cta = active_jd_data.get('apply_url', '')
        default_jd_text = active_jd_data.get('content', '')

        if default_jd_text:
            st.success(f"Loaded active JD from Tab 1: **{default_title}** at **{default_company}** (you can customize fields below).")

        with st.form("promo_studio_form"):
            p_col1, p_col2 = st.columns(2)
            with p_col1:
                promo_title = st.text_input("Job Title*", value=default_title, placeholder="e.g., AI / ML Engineer")
                promo_company = st.text_input("Company Name*", value=default_company, placeholder="e.g., TechNova India")
                promo_location = st.text_input("Location / Work Mode", value=default_location, placeholder="e.g., Bengaluru (Hybrid)")
                promo_skills = st.text_input("Highlighted Skills for Poster", value=default_skills, placeholder="e.g., Python, PyTorch, FastAPI, Docker")
            with p_col2:
                promo_platform = st.selectbox("Caption Platform", ["LinkedIn", "X (Twitter)", "WhatsApp / Telegram"])
                promo_tone = st.selectbox("Caption Brand Tone", ["Modern & Engaging", "Formal Corporate", "Fast-Paced Startup", "Developer / Tech-Heavy"])
                poster_theme = st.selectbox("Poster Visual Theme", ["Corporate Royal Blue", "Midnight Dark Tech", "Emerald Startup"])
                promo_cta = st.text_input("Apply Link / Email CTA", value=default_cta, placeholder="e.g., https://careers.technova.in or hr@technova.in")

            use_ai_artwork = st.checkbox("✨ Enhance Poster Background with AI 3D Tech Artwork (auto-falls back to vector network diagram if offline)", value=True)

            promo_jd = st.text_area(
                "Job Description Source*",
                value=default_jd_text,
                height=150,
                placeholder="Paste your job description here (or generate one in Tab 1 to auto-fill)..."
            )

            generate_promo_btn = st.form_submit_button("🎨 Generate Hiring Poster & Social Copy", type="primary", use_container_width=True)

        if generate_promo_btn:
            if not promo_title or not promo_company or not promo_jd.strip():
                st.warning("Please provide Job Title, Company Name, and Job Description.")
            else:
                with st.spinner(f"Rendering 1080×1080 Hiring Poster & writing {promo_platform} copy..."):
                    poster_bytes = create_hiring_poster(
                        title=promo_title,
                        company=promo_company,
                        location=promo_location,
                        skills_text=promo_skills,
                        apply_cta=promo_cta,
                        theme=poster_theme,
                        use_ai_art=use_ai_artwork
                    )
                    post_output = generate_promo_posts(
                        jd_text=promo_jd,
                        company=promo_company,
                        title=promo_title,
                        platform=promo_platform,
                        tone=promo_tone,
                        apply_cta=promo_cta
                    )
                    if post_output.startswith("Error"):
                        st.error(post_output)
                    else:
                        st.session_state['generated_poster_bytes'] = poster_bytes
                        st.session_state['generated_poster_name'] = f"{promo_company}_{promo_title}_Hiring_Poster.png".replace(" ", "_")
                        st.session_state['generated_promo_post'] = post_output
                        st.session_state['generated_promo_platform'] = promo_platform

        if 'generated_promo_post' in st.session_state and st.session_state['generated_promo_post']:
            plat = st.session_state.get('generated_promo_platform', 'Social')
            st.markdown("---")
            out_col1, out_col2 = st.columns([1, 1.1], gap="large")

            with out_col1:
                st.subheader("🖼️ Hiring Poster (1080×1080)")
                if 'generated_poster_bytes' in st.session_state:
                    st.image(st.session_state['generated_poster_bytes'], use_container_width=True)
                    st.download_button(
                        label="📥 Download Hiring Poster (PNG)",
                        data=st.session_state['generated_poster_bytes'],
                        file_name=st.session_state.get('generated_poster_name', 'Hiring_Poster.png'),
                        mime="image/png",
                        type="primary",
                        use_container_width=True
                    )

            with out_col2:
                st.subheader(f"✍️ {plat} Post Caption")
                with st.container(border=True):
                    st.markdown(st.session_state['generated_promo_post'])

                st.markdown("**One-Click Copy Box:**")
                st.code(st.session_state['generated_promo_post'], language="markdown")

    st.sidebar.divider()
    if st.sidebar.button("🚪 Logout", use_container_width=True):
        st.session_state['logged_in'] = False
        st.session_state['role'] = None
        st.session_state['user_email'] = None
        st.rerun()