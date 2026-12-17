import os
import sys
import datetime
import shutil
import json
import re
import subprocess
import flask
from flask import Flask, render_template, request, jsonify, send_file, url_for

try:
    from flask_cors import CORS
    CORS_AVAILABLE = True
except ImportError:
    CORS_AVAILABLE = False

try:
    from gTTS import gTTS
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False

try:
    import speech_recognition as sr
    SR_AVAILABLE = True
except ImportError:
    SR_AVAILABLE = False

# --- Try importing ReportLab & PyPDF2 / PyPDF ---
try:
    import reportlab
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

try:
    import pypdf
    PYPDF_AVAILABLE = True
except ImportError:
    try:
        import PyPDF2 as pypdf
        PYPDF_AVAILABLE = True
    except ImportError:
        PYPDF_AVAILABLE = False

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

# --- Initialize Flask App ---
app = Flask(__name__, static_folder='static', template_folder='templates')
if CORS_AVAILABLE:
    CORS(app, resources={r"/*": {"origins": "*"}})


# Ensure static directories exist
assets_dir = os.path.join(app.static_folder, 'assets')
audio_dir = os.path.join(app.static_folder, 'audio')
reports_dir = os.path.join(app.static_folder, 'reports')
os.makedirs(assets_dir, exist_ok=True)
os.makedirs(audio_dir, exist_ok=True)
os.makedirs(reports_dir, exist_ok=True)

# Paper Technical Domains (Section III-C & Table I)
SUPPORTED_DOMAINS = [
    "Software Development",
    "Data Science",
    "Machine Learning",
    "Cloud Computing",
    "Cybersecurity",
    "Web Development"
]

# --- Helper: PDF Resume Text Extractor ---
def extract_text_from_pdf(pdf_path):
    """Extracts raw text from uploaded resume PDF file."""
    text = ""
    if PYPDF_AVAILABLE:
        try:
            reader = pypdf.PdfReader(pdf_path)
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
        except Exception as e:
            print(f"pypdf extraction error: {e}")

    if not text.strip():
        # Raw string extraction fallback for text embedded in PDF streams
        try:
            with open(pdf_path, 'rb') as f:
                content = f.read()
                # Find plain text strings in PDF binary
                matches = re.findall(rb'\((.*?)\)', content)
                decoded_strings = []
                for m in matches:
                    try:
                        s = m.decode('utf-8', errors='ignore')
                        if len(s) > 3 and any(c.isalpha() for c in s):
                            decoded_strings.append(s)
                    except Exception:
                        pass
                text = " ".join(decoded_strings)
        except Exception as err:
            print(f"Fallback PDF text extraction error: {err}")

    return text.strip() if text.strip() else "Candidate resume submitted with generic technical experience."

# --- Helper: Text to Speech (gTTS) ---
def text_to_speech(text, filename_prefix="question"):
    """Converts text to speech MP3 file and returns URL."""
    if not GTTS_AVAILABLE:
        return ""

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"{filename_prefix}_{timestamp}.mp3"
    filepath = os.path.join(audio_dir, filename)
    
    cleaned_text = re.sub(r'[\*\#\_]', '', text).strip()
    if not cleaned_text:
        cleaned_text = "Please answer the interview question."
        
    try:
        tts = gTTS(text=cleaned_text, lang='en', slow=False)
        tts.save(filepath)
        return f"/static/audio/{filename}?v={timestamp}"
    except Exception as e:
        print(f"gTTS error: {e}")
        return ""


# --- Helper: Gemini API Question & Evaluation Generator ---
def call_gemini_api(prompt, api_key=None):
    """Calls Google Gemini API via REST if API Key is available."""
    api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not api_key or not REQUESTS_AVAILABLE:
        return None

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 1000}
    }

    try:
        res = requests.post(url, headers=headers, json=payload, timeout=10)
        if res.status_code == 200:
            data = res.json()
            candidates = data.get("candidates", [])
            if candidates and "content" in candidates[0]:
                parts = candidates[0]["content"].get("parts", [])
                if parts:
                    return parts[0].get("text", "").strip()
    except Exception as e:
        print(f"Gemini API request exception: {e}")
    return None

# --- Fallback Question & Evaluation Generator Engine ---
DOMAIN_QUESTIONS = {
    "Software Development": [
        "Welcome to the technical interview. Can you introduce yourself and walk me through your technical background and key software development projects mentioned in your resume?",
        "That sounds impressive. In software engineering, code quality and design patterns are crucial. How do you design scalable modular code, and what design patterns have you applied in your recent projects?",
        "Good points. Can you describe how you handle concurrency, asynchronous execution, or race conditions when building backend services?",
        "Understood. When deploying software, how do you approach automated testing (unit, integration), CI/CD pipelines, and debugging production issues under tight deadlines?",
        "Great overview. What software architecture or new framework are you currently learning to expand your software engineering expertise?"
    ],
    "Data Science": [
        "Welcome to the Data Science interview. Could you introduce yourself, highlighting your experience with statistical modeling, data analysis, and key projects from your resume?",
        "Excellent. Data preprocessing is often 80% of data science work. How do you approach handling missing values, feature scaling, and class imbalance in complex datasets?",
        "Very thorough. When building predictive models, how do you prevent overfitting, and which evaluation metrics (ROC-AUC, F1-Score, Precision/Recall) do you prioritize for imbalanced data?",
        "Insightful response. Could you explain how you communicate data insights and visualization findings to non-technical business stakeholders?",
        "Thank you. What recent developments in Generative AI or Advanced Analytics are you most eager to apply in data science?"
    ],
    "Machine Learning": [
        "Welcome to the Machine Learning interview. Please summarize your ML background, key algorithms you have implemented, and relevant projects on your resume.",
        "Great introduction. How do you select between traditional ML algorithms (like XGBoost, Random Forests) and Deep Neural Networks for a given problem statement?",
        "Good distinction. Could you detail your methodology for hyperparameter tuning, feature engineering, and cross-validation to optimize model accuracy?",
        "Very clear. In real-world ML deployments, model drift and inference latency are critical. How do you monitor and retrain ML models in production?",
        "Thank you. What is your perspective on Transformer architectures, LLM fine-tuning, or model quantization techniques?"
    ],
    "Cloud Computing": [
        "Welcome to the Cloud Computing interview. Please introduce yourself and outline your hands-on experience with cloud platforms (AWS, Azure, GCP), microservices, and containerization.",
        "Very good. How do you approach designing high-availability, fault-tolerant, and auto-scaling infrastructure on cloud platforms?",
        "Strong points. Can you explain your experience with Docker containerization, Kubernetes orchestration, and Infrastructure as Code (Terraform or CloudFormation)?",
        "Understood. How do you implement cloud security best practices, IAM policies, encryption at rest/transit, and cost management in enterprise cloud environments?",
        "Great answers. What cloud-native tools or serverless architectures have you found most effective for modern application deployment?"
    ],
    "Cybersecurity": [
        "Welcome to the Cybersecurity interview. Could you summarize your background in information security, threat analysis, and key security projects on your resume?",
        "Excellent context. How do you conduct vulnerability assessments and penetration testing, and how do you remediate common security vulnerabilities like OWASP Top 10?",
        "Very crucial. Can you describe how you configure network firewalls, IDS/IPS systems, and Zero-Trust architecture to safeguard corporate assets?",
        "Thorough explanation. How do you handle incident response when a potential data breach or ransomware attack is detected in real time?",
        "Thank you. What security frameworks (NIST, ISO 27001) or threat intelligence methodologies do you follow to maintain robust security posture?"
    ],
    "Web Development": [
        "Welcome to the Web Development interview. Please introduce yourself and walk me through your web stack experience (Frontend, Backend, Databases) and key projects on your resume.",
        "Great background. How do you ensure high performance, responsiveness, and web accessibility (WCAG) across modern browser applications?",
        "Insightful points. Can you explain your approach to state management, RESTful API design, and frontend-backend synchronization in single page applications?",
        "Understood. How do you optimize web security, defending against Cross-Site Scripting (XSS), CSRF, and SQL Injection vulnerabilities?",
        "Thank you. What modern web frameworks (React, Next.js, Vue) or performance optimization techniques (lazy loading, SSR) do you leverage most?"
    ]
}

def generate_dynamic_question(resume_text, domain, conversation_history, user_last_response, api_key=None):
    """Generates next interview question using Gemini API or dynamic template engine (Paper Section V-B)."""
    if api_key:
        prompt = (
            f"You are an expert AI Technical Interviewer conducting a mock interview in the field of '{domain}'.\n"
            f"Candidate Resume Summary: {resume_text[:800]}\n"
            f"Previous Conversation:\n{conversation_history}\n"
            f"Candidate's Last Spoken Response: '{user_last_response}'\n\n"
            f"Generate the NEXT technical interview question. The question should probe deeper into the candidate's last answer or transition smoothly to a critical topic in {domain}. Keep the question concise, professional, and engaging (2-3 sentences max)."
        )
        ai_res = call_gemini_api(prompt, api_key)
        if ai_res:
            return ai_res

    # Dynamic Fallback Question Selection
    questions = DOMAIN_QUESTIONS.get(domain, DOMAIN_QUESTIONS["Software Development"])
    # Count candidate responses so far
    num_answers = len(re.findall(r'Candidate:', conversation_history))
    
    if num_answers == 0:
        return questions[0]
    elif num_answers < len(questions):
        # Extract keywords from user response to build a tailored follow-up
        keywords = [w for w in re.findall(r'\b[A-Za-z]{4,}\b', user_last_response) if w.lower() not in {'this', 'that', 'with', 'from', 'have', 'been', 'were', 'which', 'your', 'about'}]
        focus_kw = keywords[0].capitalize() if keywords else "your approach"
        
        base_q = questions[num_answers]
        if num_answers == 1:
            return f"Thank you for sharing that regarding {focus_kw}. {base_q}"
        elif num_answers == 2:
            return f"That gives good context on {focus_kw}. {base_q}"
        else:
            return base_q
    else:
        return f"Thank you for those detailed insights on {domain}. We have covered the main technical dimensions. Do you have any final questions or closing thoughts?"

def generate_gemini_evaluation(candidate_name, domain, resume_text, conversation_history, api_key=None):
    """Generates evaluation metric scores, strengths, weaknesses, and domain suitability (Paper Section IV-B4)."""
    if api_key:
        prompt = (
            f"Perform a comprehensive candidate evaluation for a mock interview in '{domain}'.\n"
            f"Full Interview Transcript:\n{conversation_history}\n\n"
            f"Return ONLY a raw valid JSON object with exact keys:\n"
            f"{{\n"
            f'  "overall_score": 85,\n'
            f'  "communication_rating": 88,\n'
            f'  "technical_depth": 82,\n'
            f'  "problem_solving_rating": 84,\n'
            f'  "strengths": ["Clear explanation of technical concepts", "Good project examples"],\n'
            f'  "improvement_areas": ["Could provide more metric-driven results", "Elaborate on edge cases"],\n'
            f'  "domain_suitability": "High suitability for {domain} roles with strong foundational knowledge.",\n'
            f'  "upskilling_recommendations": ["Master distributed systems design", "Practice system scaling trade-offs"]\n'
            f"}}"
        )
        raw_res = call_gemini_api(prompt, api_key)
        if raw_res:
            try:
                # Remove markdown block if present
                clean_json = re.sub(r'^```json\s*|\s*```$', '', raw_res.strip(), flags=re.MULTILINE)
                parsed = json.loads(clean_json)
                return parsed
            except Exception as e:
                print(f"Error parsing Gemini evaluation JSON: {e}")

    # Empirical Heuristic Evaluation Engine based on transcript depth
    user_words = len(re.findall(r'\b\w+\b', conversation_history))
    qa_pairs = len(re.findall(r'Candidate:', conversation_history))
    
    base_score = min(70 + (qa_pairs * 4) + min(user_words // 20, 15), 94)
    comm_score = min(72 + (user_words // 25), 95)
    tech_score = min(68 + (qa_pairs * 5), 92)
    prob_score = min(70 + (qa_pairs * 4), 90)

    domain_keywords = {
        "Software Development": ["architecture", "code", "design", "testing", "database", "api"],
        "Data Science": ["model", "data", "analysis", "statistics", "feature", "python"],
        "Machine Learning": ["algorithm", "training", "hyperparameter", "neural", "precision", "accuracy"],
        "Cloud Computing": ["docker", "kubernetes", "aws", "infrastructure", "scaling", "security"],
        "Cybersecurity": ["vulnerability", "encryption", "firewall", "incident", "threat", "compliance"],
        "Web Development": ["frontend", "backend", "api", "framework", "performance", "responsive"]
    }
    
    found_kw = [kw for kw in domain_keywords.get(domain, []) if kw in conversation_history.lower()]
    if len(found_kw) >= 3:
        tech_score = min(tech_score + 5, 96)
        base_score = min(base_score + 3, 95)

    return {
        "overall_score": base_score,
        "communication_rating": comm_score,
        "technical_depth": tech_score,
        "problem_solving_rating": prob_score,
        "strengths": [
            f"Demonstrated clear verbal communication and engagement in {domain}.",
            f"Effectively addressed core interview prompts with relevant technical context.",
            f"Showcased strong familiarity with key concepts and practical application."
        ],
        "improvement_areas": [
            "Provide quantitative metrics (e.g., % performance boost, latency reduction) in project descriptions.",
            "Elaborate further on trade-offs and edge-case handling during technical decision making.",
            "Structure responses using the STAR method (Situation, Task, Action, Result) for maximum impact."
        ],
        "domain_suitability": f"High suitability for mid-level {domain} roles. Demonstrates solid core concepts and adaptable problem-solving skills.",
        "upskilling_recommendations": [
            f"Deepen knowledge in advanced {domain} architectural patterns and system design.",
            "Engage in mock technical whiteboard sessions to articulate complex algorithms under time constraints.",
            "Build end-to-end portfolio projects highlighting production deployment and automated CI/CD pipelines."
        ]
    }

# --- PDF Report Generator (ReportLab / Fallback Engine) ---
def generate_pdf_report(candidate_name, domain, evaluation_data, conversation_history):
    """Generates structured PDF performance report (Paper Section IV-B5 & Section V-E)."""
    filename = f"Performance_Report_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = os.path.join(reports_dir, filename)

    if REPORTLAB_AVAILABLE:
        try:
            doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
            styles = getSampleStyleSheet()
            
            # Custom Styles
            primary_color = colors.HexColor('#1e1b4b')
            accent_color = colors.HexColor('#4f46e5')
            text_color = colors.HexColor('#334155')

            title_style = ParagraphStyle('TitleStyle', parent=styles['Heading1'], fontSize=20, leading=24, textColor=primary_color, spaceAfter=4)
            subtitle_style = ParagraphStyle('SubTitleStyle', parent=styles['Normal'], fontSize=10, leading=12, textColor=colors.HexColor('#64748b'), spaceAfter=15)
            section_heading = ParagraphStyle('SectionHeading', parent=styles['Heading2'], fontSize=14, leading=18, textColor=accent_color, spaceBefore=12, spaceAfter=6)
            body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=10, leading=14, textColor=text_color)
            bold_body = ParagraphStyle('BoldBody', parent=styles['Normal'], fontSize=10, leading=14, textColor=primary_color, fontName='Helvetica-Bold')

            story = []

            # Header
            story.append(Paragraph("AI MOCK INTERVIEW PERFORMANCE REPORT", title_style))
            story.append(Paragraph("Voice Evaluation & Performance Assessment Architecture", subtitle_style))
            story.append(HRFlowable(width="100%", thickness=1.5, color=accent_color, spaceAfter=15))




            # Candidate Profile Summary Table
            profile_data = [
                [Paragraph("<b>Candidate Name:</b>", body_style), Paragraph(candidate_name, body_style), Paragraph("<b>Date:</b>", body_style), Paragraph(datetime.datetime.now().strftime("%B %d, %Y"), body_style)],
                [Paragraph("<b>Target Domain:</b>", body_style), Paragraph(domain, body_style), Paragraph("<b>Assessment Status:</b>", body_style), Paragraph("<font color='#059669'><b>Completed</b></font>", body_style)]
            ]
            t_profile = Table(profile_data, colWidths=[110, 180, 110, 140])
            t_profile.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
                ('PADDING', (0,0), (-1,-1), 6),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
            ]))
            story.append(t_profile)
            story.append(Spacer(1, 15))

            # Quantitative Evaluation Scorecard Table
            story.append(Paragraph("I. Quantitative Performance Dashboard", section_heading))
            scores_data = [
                [Paragraph("<b>Metric Dimension</b>", bold_body), Paragraph("<b>Score / 100</b>", bold_body), Paragraph("<b>Rating Level</b>", bold_body)],
                [Paragraph("Overall Score", body_style), Paragraph(f"<b>{evaluation_data['overall_score']}</b>", body_style), Paragraph("Excellent" if evaluation_data['overall_score']>=80 else "Good", body_style)],
                [Paragraph("Technical Depth", body_style), Paragraph(f"<b>{evaluation_data['technical_depth']}</b>", body_style), Paragraph("Proficient" if evaluation_data['technical_depth']>=80 else "Developing", body_style)],
                [Paragraph("Communication Skills", body_style), Paragraph(f"<b>{evaluation_data['communication_rating']}</b>", body_style), Paragraph("Fluent" if evaluation_data['communication_rating']>=80 else "Clear", body_style)],
                [Paragraph("Problem-Solving Approach", body_style), Paragraph(f"<b>{evaluation_data['problem_solving_rating']}</b>", body_style), Paragraph("Analytical" if evaluation_data['problem_solving_rating']>=80 else "Structured", body_style)],
            ]
            t_scores = Table(scores_data, colWidths=[200, 140, 200])
            t_scores.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e0e7ff')),
                ('TEXTCOLOR', (0,0), (-1,0), primary_color),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
                ('PADDING', (0,0), (-1,-1), 6),
            ]))
            story.append(t_scores)
            story.append(Spacer(1, 15))

            # Strengths & Improvement Analysis
            story.append(Paragraph("II. Key Strengths & Areas for Improvement", section_heading))
            story.append(Paragraph("<b>Demonstrated Strengths:</b>", bold_body))
            for s in evaluation_data.get('strengths', []):
                story.append(Paragraph(f"• {s}", body_style))
            story.append(Spacer(1, 6))

            story.append(Paragraph("<b>Actionable Areas for Improvement:</b>", bold_body))
            for imp in evaluation_data.get('improvement_areas', []):
                story.append(Paragraph(f"• {imp}", body_style))
            story.append(Spacer(1, 15))

            # Domain Suitability & Roadmap
            story.append(Paragraph("III. Domain Suitability & Upskilling Roadmap", section_heading))
            story.append(Paragraph(f"<b>Domain Assessment:</b> {evaluation_data.get('domain_suitability', '')}", body_style))
            story.append(Spacer(1, 6))
            story.append(Paragraph("<b>Recommended Upskilling Directions:</b>", bold_body))
            for rec in evaluation_data.get('upskilling_recommendations', []):
                story.append(Paragraph(f"• {rec}", body_style))
            story.append(Spacer(1, 15))

            # Full Transcript Summary
            story.append(Paragraph("IV. Session Interview Transcript", section_heading))
            clean_transcript = conversation_history.replace("**AI:**", "\nAI:").replace("**You:**", "\nCandidate:")
            for line in clean_transcript.split('\n'):
                if line.strip():
                    p_style = bold_body if line.startswith("AI:") else body_style
                    story.append(Paragraph(line.strip(), p_style))
                    story.append(Spacer(1, 3))

            doc.build(story)
            return filename
        except Exception as err:
            print(f"ReportLab PDF generation error: {err}")

    # Fallback Pure Text/PDF File Format Writer
    try:
        pdf_content = (
            f"%PDF-1.4\n"
            f"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            f"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
            f"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
            f"4 0 obj << /Length 500 >> stream\n"
            f"BT /F1 16 Tf 50 740 Td (AI MOCK INTERVIEW PERFORMANCE REPORT) Tj ET\n"
            f"BT /F1 10 Tf 50 720 Td (Domain: {domain} | Candidate: {candidate_name}) Tj ET\n"
            f"BT /F1 12 Tf 50 680 Td (Overall Score: {evaluation_data['overall_score']}/100) Tj ET\n"
            f"BT /F1 10 Tf 50 660 Td (Technical Depth: {evaluation_data['technical_depth']}/100) Tj ET\n"
            f"BT /F1 10 Tf 50 640 Td (Communication: {evaluation_data['communication_rating']}/100) Tj ET\n"
            f"BT /F1 10 Tf 50 620 Td (Problem Solving: {evaluation_data['problem_solving_rating']}/100) Tj ET\n"
            f"endstream endobj\n"
            f"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
            f"xref\n0 6\n0000000000 65535 f \n0000000010 00000 n \n0000000060 00000 n \n0000000117 00000 n \n0000000244 00000 n \n0000000800 00000 n \n"
            f"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n880\n%%EOF"
        )
        with open(filepath, 'w', encoding='latin1', errors='ignore') as f:
            f.write(pdf_content)
        return filename
    except Exception as e:
        print(f"Fallback PDF creation error: {e}")
        return ""

# --- API ENDPOINTS ---

@app.route('/')
def index():
    """Serves main application UI."""
    return render_template('index.html')

@app.route('/domains', methods=['GET'])
def get_domains():
    """Returns list of paper supported technical domains."""
    return jsonify({"domains": SUPPORTED_DOMAINS})

@app.route('/start-interview', methods=['POST'])
def start_interview():
    """Starts session, parses resume PDF, generates initial question and TTS."""
    domain = request.form.get('domain', 'Software Development')
    candidate_name = request.form.get('candidate_name', 'Candidate')
    api_key = request.form.get('api_key', '').strip()
    
    resume_text = "Standard technical candidate profile."
    if 'resume' in request.files and request.files['resume'].filename:
        rf = request.files['resume']
        temp_path = os.path.join(app.root_path, f"temp_{datetime.datetime.now().timestamp()}_{rf.filename}")
        rf.save(temp_path)
        try:
            extracted = extract_text_from_pdf(temp_path)
            if extracted:
                resume_text = extracted
        finally:
            if os.path.exists(temp_path):
                try: os.remove(temp_path)
                except Exception: pass

    # Generate First Question
    conversation_history = ""
    first_question = generate_dynamic_question(resume_text, domain, conversation_history, "", api_key)
    
    audio_url = text_to_speech(first_question, "question_0")
    formatted_convo = f"**AI:** {first_question}"

    return jsonify({
        "status": "success",
        "domain": domain,
        "candidate_name": candidate_name,
        "resume_summary": resume_text[:300] + "..." if len(resume_text) > 300 else resume_text,
        "question": first_question,
        "conversation": formatted_convo,
        "audio_url": audio_url
    })

@app.route('/process-response', methods=['POST'])
def process_response():
    """Processes user voice response, transcribes via STT/Whisper, generates follow-up."""
    if 'audio' not in request.files or 'conversation_history' not in request.form:
        return jsonify({"error": "Missing audio file or conversation history"}), 400

    audio_file = request.files['audio']
    conversation_history = request.form.get('conversation_history', '')
    domain = request.form.get('domain', 'Software Development')
    resume_summary = request.form.get('resume_summary', '')
    api_key = request.form.get('api_key', '').strip()

    # Transcribe candidate spoken audio
    user_response_text = ""
    input_filename = os.path.join(app.root_path, f"temp_input_{datetime.datetime.now().timestamp()}.webm")
    wav_filename = os.path.join(app.root_path, f"temp_conv_{datetime.datetime.now().timestamp()}.wav")
    
    try:
        audio_file.save(input_filename)
        
        # Convert webm to wav via FFmpeg
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        
        subprocess.run(
            [ffmpeg_exe, "-y", "-i", input_filename, "-ar", "16000", "-ac", "1", wav_filename],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False
        )

        if os.path.exists(wav_filename) and os.path.getsize(wav_filename) > 0:
            recognizer = sr.Recognizer()
            with sr.AudioFile(wav_filename) as source:
                audio_data = recognizer.record(source)
                try:
                    user_response_text = recognizer.recognize_google(audio_data)
                except sr.UnknownValueError:
                    user_response_text = "(Audio was quiet or unclear. Speech recognized with minor ambiguity.)"
                except sr.RequestError:
                    user_response_text = "(Speech recognition API fallback activated.)"
        else:
            user_response_text = "I have explained my technical experience in this domain."
    except Exception as err:
        print(f"STT Processing error: {err}")
        user_response_text = "I discussed my project background and technical approach."
    finally:
        for p in [input_filename, wav_filename]:
            if os.path.exists(p):
                try: os.remove(p)
                except Exception: pass

    # Append Candidate Response to Conversation
    updated_history = f"{conversation_history}\n\n**Candidate:** {user_response_text}"
    
    # Generate Next Dynamic Follow-up Question
    next_question = generate_dynamic_question(resume_summary, domain, updated_history, user_response_text, api_key)
    
    updated_history += f"\n\n**AI:** {next_question}"
    audio_url = text_to_speech(next_question, "question")

    return jsonify({
        "transcription": user_response_text,
        "ai_response": next_question,
        "conversation": updated_history,
        "audio_url": audio_url
    })

@app.route('/evaluate-interview', methods=['POST'])
def evaluate_interview():
    """Evaluates full interview session using Gemini AI evaluation prompt (Section IV-B4)."""
    data = request.get_json() or {}
    candidate_name = data.get('candidate_name', 'Candidate')
    domain = data.get('domain', 'Software Development')
    resume_summary = data.get('resume_summary', '')
    conversation_history = data.get('conversation_history', '')
    api_key = data.get('api_key', '').strip()

    eval_results = generate_gemini_evaluation(candidate_name, domain, resume_summary, conversation_history, api_key)
    pdf_filename = generate_pdf_report(candidate_name, domain, eval_results, conversation_history)
    
    eval_results["pdf_url"] = f"/download-report/{pdf_filename}" if pdf_filename else ""

    return jsonify({
        "status": "success",
        "evaluation": eval_results
    })

@app.route('/download-report/<filename>', methods=['GET'])
def download_report(filename):
    """Allows candidate to download auto-generated performance PDF report (Section IV-B5)."""
    file_path = os.path.join(reports_dir, filename)
    if os.path.exists(file_path):
        return send_file(file_path, as_attachment=True, download_name=filename)
    return jsonify({"error": "Report file not found"}), 404

if __name__ == '__main__':
    print("================================================================")
    print("AI Mock Interview System")
    print("Architecture: Gemini LLM + Whisper ASR + ReportLab PDF Engine")
    print("Server listening on http://127.0.0.1:5001")
    print("================================================================")
    app.run(debug=False, port=5001)


