"""
Auto Job Application Agent
===========================
Uses the Remotive job feed + Claude API + browser-use to automatically
find jobs, write personalized cover letters, and submit applications.

Requirements:
    pip install anthropic browser-use python-dotenv

Setup:
    1. Create a .env file with your ANTHROPIC_API_KEY
    2. Update YOUR_PROFILE below with your details
    3. Run: python job_agent.py
"""

import os
import json
import asyncio
import argparse
import socket
import webbrowser
import re
from datetime import datetime
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
import anthropic

load_dotenv()

# Optional resume file path (can be set via env RESUME_FILE or CLI `--resume`)
RESUME_FILE = os.getenv("RESUME_FILE") or None

# ─────────────────────────────────────────────
# YOUR PROFILE — Update this section
# ─────────────────────────────────────────────
YOUR_PROFILE = {
    "name": "Vinay Attunuri",
    "email": "attunurivinay@gmail.com",
    "phone": "(512) 956-8188",
    "location": "Austin, TX",
    "linkedin": "https://www.linkedin.com/in/vinay-kanth-reddy-attunuri-8684a948/",  # Update with your actual LinkedIn URL
    "resume_summary": """
        Senior Java Full Stack Developer with 11+ years of experience building high-impact
        enterprise applications in healthcare and insurance at Centene Corporation.

        EXPERTISE:
        - Languages: Java (8/11/17), JavaScript (ES6+), TypeScript, SQL, PL/SQL
        - Backend: Spring Boot, Spring MVC, Spring Security, Hibernate, JPA, Struts
        - Microservices: REST APIs, GraphQL, Apache Kafka, Apache Camel, Event-Driven Architecture
        - Frontend: React.js, Redux, Node.js, HTML5, CSS3
        - AWS/Cloud: Lambda, EC2, S3, DynamoDB, SQS, SNS, API Gateway, CloudWatch, IAM
        - GenAI/LLMs: LangChain, LangGraph, AI Agents, MCP, RAG, Prompt Engineering
        - Databases: Oracle, MySQL, SQL Server, DynamoDB
        - CI/CD: Jenkins, Maven, Git, JUnit, Mockito, Docker
        - Auth & Security: Ping Identity, JWT, OAuth2, Spring Security

        KEY ACHIEVEMENTS:
        - Architected 15+ cloud-native microservices on AWS, reducing latency by 35%
        - Pioneered LangChain/LangGraph AI agent workflows, cutting manual review by 30%
        - Implemented Model Context Protocol (MCP) in production at Centene
        - Built systems serving 500K+ daily users with 99.9% reliability
        - Zero critical security incidents over 2 years
        - Integrated Apache Kafka processing 1M+ events/day

        EDUCATION:
        - MS in Computer Information Systems, California University of Management and Science, 2017
        - BE in Electronics & Communication, JNTU Hyderabad, 2012
    """,
    "preferred_titles": [
        "Senior Java Full Stack Developer",
        "Java Full Stack Developer",
        "Senior Software Engineer",
        "Lead Software Engineer",
        "GenAI Engineer",
        "AI Engineer",
        "Backend Engineer Java",
        "Full Stack Engineer"
    ],
    "preferred_location": "Austin, TX",  # or "remote"
    "years_experience": 11,
}

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
MAX_JOBS_PER_RUN = 1          # How many jobs to apply per run
APPLY_AUTOMATICALLY = True    # Set True to auto-submit, False to review first
OPEN_BROWSER_ON_MATCH = True  # Open the job application URL in browser when a good fit is found
LOG_FILE = "applications.json" # Tracks all applications sent
DEFAULT_API_TIMEOUT = 30      # Timeout for API calls in seconds

# ─────────────────────────────────────────────
# CLAUDE CLIENT
# ─────────────────────────────────────────────
client = anthropic.Anthropic(
    api_key=os.getenv("ANTHROPIC_API_KEY"),
    timeout=DEFAULT_API_TIMEOUT
)

# ─────────────────────────────────────────────
# LOGGER
# ─────────────────────────────────────────────
def load_log():
    """Load existing application log."""
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    return []

def save_log(log):
    """Save application log."""
    with open(LOG_FILE, "w") as f:
        json.dump(log, f, indent=2)


def extract_json_array(text):
    """Extract the first JSON array from text, handling markdown code blocks."""
    # Remove markdown code block markers
    text = text.replace("```json", "").replace("```", "").strip()
    
    # Find JSON array
    start = text.find("[")
    end = text.rfind("]") + 1
    if start == -1 or end <= start:
        return []
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return []


def extract_json_object(text):
    """Extract the first JSON object from text, handling markdown code blocks."""
    # Remove markdown code block markers
    text = text.replace("```json", "").replace("```", "").strip()
    
    # Find JSON object
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end <= start:
        return {}
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return {}


def load_resume_text(path: str) -> str:
    """Load resume text from a file path. Returns empty string on failure."""
    if not path:
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def extract_search_terms_from_resume(resume_text: str) -> dict:
    """Use the LLM to extract preferred job titles, keywords, and a concise resume summary.

    Returns a dict with keys: `preferred_titles` (list), `keywords` (list), `resume_summary` (str).
    """
    if not resume_text:
        return {}

    try:
        response = client.beta.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1200,
            timeout=DEFAULT_API_TIMEOUT,
            output_config={
                "format": {
                    "type": "json_schema",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "preferred_titles": {"type": "array", "items": {"type": "string"}},
                            "keywords": {"type": "array", "items": {"type": "string"}},
                            "resume_summary": {"type": "string"}
                        },
                        "required": ["preferred_titles", "keywords", "resume_summary"],
                        "additionalProperties": False
                    }
                }
            },
            system="Extract concise preferred job titles, important keywords, and a one-paragraph resume summary.",
            messages=[{
                "role": "user",
                "content": f"""
Here is a resume. Extract the top 6 job titles that this candidate should search for (as short titles),
the top 12 skill/keyword tokens useful for job searches, and a concise one-paragraph resume summary (3-4 sentences).

Return ONLY valid JSON matching the schema.

RESUME:
{resume}
""".format(resume=(resume_text[:14000]))
            }]
        )

        text = ""
        for block in response.content:
            if block.type == "text":
                text += block.text

        result = extract_json_object(text)
        return result or {}
    except Exception:
        return {}


def already_applied(job_id, log):
    """Check if we already applied to this job."""
    return any(entry["job_id"] == job_id for entry in log)


def is_url_reachable(url: str) -> bool:
    """Check whether the URL host resolves via DNS."""
    if not url:
        return False
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        if not hostname:
            return False
        socket.gethostbyname(hostname)
        return True
    except Exception:
        return False


def is_url_valid(url: str) -> bool:
    """Verify the URL resolves and returns a likely real page."""
    if not is_url_reachable(url):
        return False

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        resp = requests.head(url, headers=headers, allow_redirects=True, timeout=8)
        if resp.status_code >= 400 or resp.headers.get("content-length") in ("0", None):
            resp = requests.get(url, headers=headers, allow_redirects=True, timeout=8)

        if resp.status_code >= 400:
            return False

        final_url = resp.url.lower()
        bad_paths = ["/lander", "/parked", "/domain", "/for-sale"]
        if any(path in final_url for path in bad_paths):
            return False

        body = resp.text.lower()
        blocked_phrases = [
            "godaddy",
            "is parked",
            "parked domain",
            "buy this domain",
            "domain for sale",
            "get this domain",
            "page not found",
            "404 not found",
            "window.location.href=\"/lander\"",
            "window.location.href='/lander'",
            "window.location.replace('/lander')",
            "window.location.replace(\"/lander\")"
        ]
        if any(phrase in body for phrase in blocked_phrases):
            return False

        if len(body.strip()) < 200:
            return False

        return True
    except Exception:
        return False


def normalize_text_for_matching(text: str) -> str:
    """Normalize text for company / URL matching."""
    return re.sub(r"[^a-z0-9]", " ", text.lower()).strip()


def is_apply_url_plausible(job: dict) -> bool:
    """Reject apply URLs that do not plausibly match the company or a trusted job site."""
    company = (job.get("company") or "").strip()
    apply_url = (job.get("apply_url") or "").strip()
    if not company or not apply_url:
        return False

    parsed = urlparse(apply_url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    haystack = normalize_text_for_matching(host + " " + path)

    ignore_tokens = {
        "solutions", "systems", "technologies", "financial", "services",
        "company", "corporation", "corp", "inc", "llc", "group",
        "career", "careers", "jobs", "job", "apply"
    }

    company_tokens = [
        token for token in normalize_text_for_matching(company).split()
        if len(token) >= 4 and token not in ignore_tokens
    ]

    if any(token in haystack for token in company_tokens):
        return True

    trusted_hosts = [
        "indeed.com", "linkedin.com", "glassdoor.com", "ziprecruiter.com",
        "monster.com", "careerbuilder.com", "lever.co", "greenhouse.io",
        "workday.com", "bamboohr.com", "remotive.io", "remoteok.com",
        "dice.com", "angel.co", "jobs.apple.com", "jobs.dell.com",
        "jobs.oracle.com", "jobs.indeed.com"
    ]
    if any(trusted in host for trusted in trusted_hosts):
        return True

    return False


def is_job_location_match(job_data: dict, location: str) -> bool:
    """Match on-site Austin or USA-friendly remote positions."""
    location_value = (job_data.get("candidate_required_location") or job_data.get("location") or "").lower().strip()
    desired_location = location.lower().strip()
    if not location_value:
        return False

    location_tokens = set(re.split(r"[^a-z0-9]+", location_value))

    # On-site Austin / Texas positions
    if location_tokens & {"austin", "tx", "texas"}:
        return True

    # USA-based remote positions are acceptable.
    if location_tokens & {"usa", "us", "usa timezones", "americas", "america"}:
        return True
    if "united states" in location_value or "north america" in location_value:
        return True

    # Broad remote locations that include USA implicitly
    if any(token in location_value for token in ["remote", "worldwide", "anywhere", "global", "all locations"]):
        return True

    # Match exact location text for on-site cases
    if desired_location in location_value:
        return True

    return False


def is_remotive_job_relevant(job_data: dict) -> bool:
    """Filter Remotive jobs to engineering roles relevant to a Java Full Stack developer."""
    title = (job_data.get("title") or "").lower()
    category = (job_data.get("category") or "").lower()
    tags = " ".join(job_data.get("tags", [])).lower()

    disallowed = [
        "marketing", "sales", "business transformation", "office assistant",
        "writer", "copywriter", "customer", "support", "retention",
        "recruiter", "human resources", "operations", "administrative",
        "accountant", "accounting", "finance", "legal", "content reviewer",
        "head of engineering", "director of", "vp ", "vice president", "chief "
    ]
    if any(token in title for token in disallowed) or any(token in category for token in disallowed):
        return False

    if "ruby" in title or "rails" in title or "ios" in title or "mobile" in title:
        return False

    strict_required = [
        "java", "spring", "spring boot", "jvm", "kotlin", "scala"
    ]
    broad_title = ["full stack", "full-stack", "software engineer", "software developer", "developer", "engineer", "backend"]
    broad_software_categories = ["software development", "devops", "engineering"]

    if any(token in title for token in strict_required) or any(token in tags for token in strict_required) or any(token in category for token in strict_required):
        return True

    if any(token in title for token in broad_title):
        if any(token in tags for token in strict_required):
            return True
        if any(cat in category for cat in broad_software_categories) and any(token in tags for token in ["java", "spring", "backend", "fullstack", "full-stack"]):
            return True
        if any(token in title for token in ["backend", "fullstack", "full stack"]) and any(token in tags for token in ["java", "spring", "spring boot", "backend"]):
            return True

    return False


def is_remoteok_job_relevant(job_data: dict, job_title: str) -> bool:
    """Filter RemoteOK jobs for engineering roles relevant to a Java/Backend profile."""
    title = (job_data.get("position") or job_data.get("title") or "").lower()
    tags = " ".join(job_data.get("tags", [])).lower()
    description = (job_data.get("description") or "").lower()
    text = f"{title} {tags} {description}"

    disallowed = [
        "marketing", "sales", "business transformation", "office assistant",
        "writer", "copywriter", "customer", "support", "retention",
        "recruiter", "human resources", "operations", "administrative",
        "accountant", "accounting", "finance", "legal", "content reviewer",
        "head of engineering", "director of", "vp ", "vice president", "chief ",
        "video", "editor", "therapist", "nurse", "teacher", "coach", "writer",
        "designer", "creative", "brand", "social media", "content"
    ]
    if any(token in text for token in disallowed):
        return False

    if any(token in title for token in ["ruby", "rails", "ios", "mobile"]) or any(token in tags for token in ["ruby", "rails", "ios", "mobile"]):
        return False

    strict_required = ["java", "spring", "spring boot", "jvm", "kotlin", "scala"]
    if any(token in text for token in strict_required):
        return True

    broad_required = ["engineer", "developer", "software", "backend", "full stack", "full-stack", "devops", "platform", "cloud", "sre"]
    if not any(token in title or token in tags for token in broad_required):
        return False

    broad_matches = [
        "engineer", "developer", "software", "backend", "full stack", "full-stack",
        "devops", "platform", "cloud", "sre"
    ]
    if any(token in title for token in broad_matches) or any(token in tags for token in broad_matches):
        return True

    # If title/tags are weak, only accept if the description also has strong engineering terms.
    if any(token in description for token in broad_matches):
        return True

    return False


def fetch_remotive_jobs(job_title: str, location: str, max_results: int = 10) -> list:
    """Fetch actual job postings from the Remotive API as a grounded source."""
    try:
        response = requests.get(
            "https://remotive.com/api/remote-jobs",
            params={"search": job_title},
            timeout=20
        )
        response.raise_for_status()
        data = response.json()
        jobs = []

        for item in data.get("jobs", []):
            if len(jobs) >= max_results:
                break

            if not is_job_location_match(item, location):
                continue

            if not is_remotive_job_relevant(item):
                continue

            jobs.append({
                "job_id": str(item.get("id", "")),
                "title": item.get("title", ""),
                "company": item.get("company_name", ""),
                "location": item.get("candidate_required_location", ""),
                "salary": item.get("salary", ""),
                "apply_url": item.get("url", ""),
                "full_description": item.get("description", ""),
                "description_snippet": (item.get("description", "")[:250] or item.get("job_type", "")),
                "source": "remotive"
            })

        return jobs
    except Exception:
        return []


def fetch_remoteok_jobs(job_title: str, location: str, max_results: int = 10) -> list:
    """Fetch grounded RemoteOK jobs when Remotive does not return enough USA/Austin results."""
    try:
        response = requests.get(
            "https://remoteok.com/api",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=20
        )
        response.raise_for_status()
        data = response.json()
        jobs = []

        for item in data[1:]:
            if len(jobs) >= max_results:
                break

            if not is_job_location_match(item, location):
                continue

            if not is_remoteok_job_relevant(item, job_title):
                continue

            title = item.get("position") or item.get("title") or ""
            apply_url = item.get("url") or ("https://remoteok.com/remote-jobs/" + item.get("slug", ""))
            jobs.append({
                "job_id": f"remoteok-{item.get('id', '')}",
                "title": title,
                "company": item.get("company", ""),
                "location": item.get("location", ""),
                "salary": item.get("salary", ""),
                "apply_url": apply_url,
                "full_description": item.get("description", ""),
                "description_snippet": (item.get("description", "")[:250] or title),
                "source": "remoteok"
            })

        return jobs
    except Exception:
        return []


def open_job_in_browser(url: str) -> bool:
    """Open the given URL in the default web browser if it is valid."""
    if not url:
        return False

    if not is_url_valid(url):
        print(f"   ⚠️  URL appears invalid or unreachable: {url}")
        return False

    try:
        webbrowser.open_new_tab(url)
        return True
    except Exception as e:
        print(f"   ⚠️  Could not open browser: {type(e).__name__}: {e}")
        return False

# ─────────────────────────────────────────────
# STEP 1: SEARCH FOR JOBS
# ─────────────────────────────────────────────
def search_jobs(job_title: str, location: str, seen_job_ids: set | None = None) -> list:
    """
    Search for jobs using grounded feeds first.
    Returns a list of unique, new job listings.
    """
    print(f"\n🔍 Searching for '{job_title}' jobs in '{location}'...")

    remotive_jobs = fetch_remotive_jobs(job_title, location, max_results=10)
    remoteok_jobs = fetch_remoteok_jobs(job_title, location, max_results=10)

    unique_jobs = []
    seen_in_search = set()

    def add_unique(job_list):
        for job in job_list:
            job_id = job.get("job_id")
            if not job_id or job_id in seen_in_search:
                continue
            if seen_job_ids and job_id in seen_job_ids:
                continue
            seen_in_search.add(job_id)
            unique_jobs.append(job)

    add_unique(remotive_jobs)
    add_unique(remoteok_jobs)

    if remotive_jobs:
        filtered = [job for job in remotive_jobs if not seen_job_ids or job.get("job_id") not in seen_job_ids]
        print(f"   ✅ Found {len(filtered)} real jobs from Remotive")
    if remoteok_jobs:
        filtered = [job for job in remoteok_jobs if not seen_job_ids or job.get("job_id") not in seen_job_ids]
        print(f"   ✅ Found {len(filtered)} real jobs from RemoteOK")

    if unique_jobs:
        return unique_jobs

    print("   ⚠️  No grounded jobs found from Remotive or RemoteOK. Not falling back to Claude search to avoid hallucinated URLs.")
    return []

# ─────────────────────────────────────────────
# STEP 2: GET FULL JOB DETAILS
# ─────────────────────────────────────────────
def get_job_details(job_id: str) -> dict:
    """Get full job description for a specific job."""

    try:
        response = client.beta.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4000,
            timeout=DEFAULT_API_TIMEOUT,
            output_config={
                "format": {
                    "type": "json_schema",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "company": {"type": "string"},
                            "location": {"type": "string"},
                            "salary": {"type": "string"},
                            "full_description": {"type": "string"},
                            "requirements": {"type": "string"},
                            "apply_url": {"type": "string"}
                        },
                        "required": ["title", "company", "location", "full_description", "apply_url"],
                        "additionalProperties": False
                    }
                }
            },
            system="""Return full job details as JSON matching the schema.
            Do not add any text outside of the JSON object.""",
            messages=[{
                "role": "user",
                "content": f"Get full details for job ID: {job_id}. Return as JSON."
            }]
        )

        full_text = ""
        for block in response.content:
            if block.type == "text":
                full_text += block.text

        details = extract_json_object(full_text)
        if details:
            return details

        print("   ⚠️  Could not parse job details response")
        if full_text.strip():
            print(f"   🔎 Response preview: {full_text[:400].strip()}...")
    except Exception as e:
        print(f"   ⚠️  Job details request failed: {type(e).__name__}: {e}")

    return {}

# ─────────────────────────────────────────────
# STEP 3: GENERATE COVER LETTER (with caching)
# ─────────────────────────────────────────────
def generate_cover_letter(job: dict) -> str:
    """
    Generate a personalized cover letter using Claude.
    Uses prompt caching on the resume (saves ~70% cost).
    """
    print(f"   ✍️  Writing cover letter for {job.get('title')} at {job.get('company')}...")

    try:
        response = client.beta.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            timeout=DEFAULT_API_TIMEOUT,
            system=[
                {
                    # This block is CACHED — only billed once, saves 70% on repeats
                    "type": "text",
                    "text": f"""You are an expert cover letter writer.
                    
CANDIDATE PROFILE (use this to write personalized cover letters):
Name: {YOUR_PROFILE['name']}
Location: {YOUR_PROFILE['location']}
Email: {YOUR_PROFILE['email']}
LinkedIn: {YOUR_PROFILE['linkedin']}

RESUME SUMMARY:
{YOUR_PROFILE['resume_summary']}

INSTRUCTIONS:
- Write a concise, professional cover letter (3 paragraphs max)
- Match the candidate's skills to the specific job requirements
- Sound human, enthusiastic, and specific — not generic
- Do NOT use phrases like "I am writing to apply" or "Dear Hiring Manager"
- Start with a strong opening hook
- Keep it under 300 words""",
                    "cache_control": {"type": "ephemeral"}  # ← This enables prompt caching
                }
            ],
            messages=[{
                "role": "user",
                "content": f"""Write a cover letter for this job:

Job Title: {job.get('title', 'N/A')}
Company: {job.get('company', 'N/A')}
Location: {job.get('location', 'N/A')}
Job Description: {job.get('full_description', job.get('description_snippet', 'N/A'))[:2000]}

Write the cover letter now:"""
            }]
        )

        cover_letter = ""
        for block in response.content:
            if block.type == "text":
                cover_letter += block.text

        return cover_letter.strip()
    except Exception as e:
        print(f"   ⚠️  Cover letter generation failed: {type(e).__name__}: {e}")
        return ""

# ─────────────────────────────────────────────
# STEP 4: CHECK JOB FIT
# ─────────────────────────────────────────────
def check_job_fit(job: dict) -> tuple[bool, str]:
    """
    Ask Claude to score how well this job matches your profile.
    Skips jobs that are a poor match to save time and money.
    """
    try:
        response = client.beta.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=200,
            timeout=DEFAULT_API_TIMEOUT,
            system="You are a job matching expert. Be concise.",
            messages=[{
                "role": "user",
                "content": f"""Rate this job fit for the candidate (1-10) and say APPLY or SKIP.

Candidate skills: {YOUR_PROFILE['resume_summary']}
Job: {job.get('title')} at {job.get('company')}
Description: {job.get('description_snippet', '')[:500]}

Respond only with valid JSON containing keys score, decision, and reason."""
            }]
        )

        text = ""
        for block in response.content:
            if block.type == "text":
                text += block.text

        result = extract_json_object(text)
        if result:
            should_apply = result.get("decision") == "APPLY" and result.get("score", 0) >= 6
            reason = result.get("reason", "")
            return should_apply, reason

        print("   ⚠️  Could not parse fit scoring response")
        if text.strip():
            print(f"   🔎 Response preview: {text[:400].strip()}...")
    except Exception as e:
        print(f"   ⚠️  Job fit scoring failed: {type(e).__name__}: {e}")

    return True, "Could not score, applying anyway"

# ─────────────────────────────────────────────
# STEP 5: SUBMIT APPLICATION via browser-use
# ─────────────────────────────────────────────
async def submit_application(job: dict, cover_letter: str) -> str:
    """
    Open the apply URL in the browser for manual completion.
    Returns 'manual' when the browser was opened, or 'failed' if it could not.
    """
    apply_url = job.get("apply_url")
    if not apply_url:
        print("   ⚠️  No apply URL available.")
        return "failed"

    if open_job_in_browser(apply_url):
        print(f"   🌐 Opened job application URL in browser for manual completion: {apply_url}")
        return "manual"

    print(f"   🔗 Apply manually: {apply_url}")
    return "failed"

# ─────────────────────────────────────────────
# MAIN AGENT LOOP
# ─────────────────────────────────────────────
async def run_agent():
    """Main agent loop — searches, scores, writes, and submits."""

    print("=" * 60)
    print("🤖 AUTO JOB APPLICATION AGENT")
    print(f"   Candidate: {YOUR_PROFILE['name']}")
    print(f"   Targets: {', '.join(YOUR_PROFILE['preferred_titles'])}")
    print(f"   Location: {YOUR_PROFILE['preferred_location']}")
    print(f"   Max applications this run: {MAX_JOBS_PER_RUN}")
    print("=" * 60)

    # If a resume file was provided, parse it and tailor preferred titles/summary
    if RESUME_FILE:
        resume_text = load_resume_text(RESUME_FILE)
        if resume_text:
            parsed = extract_search_terms_from_resume(resume_text)
            if parsed:
                if parsed.get("preferred_titles"):
                    YOUR_PROFILE["preferred_titles"] = parsed.get("preferred_titles")[:12]
                if parsed.get("resume_summary"):
                    YOUR_PROFILE["resume_summary"] = parsed.get("resume_summary")
                print(f"   🎯 Tailoring searches using resume from: {RESUME_FILE}")
                print(f"   🔎 New target titles: {', '.join(YOUR_PROFILE['preferred_titles'][:6])}")

    log = load_log()
    applied_count = 0
    skipped_count = 0
    seen_job_ids = set()

    for job_title in YOUR_PROFILE["preferred_titles"]:
        if applied_count >= MAX_JOBS_PER_RUN:
            break

        # Step 1: Search
        jobs = search_jobs(job_title, YOUR_PROFILE["preferred_location"], seen_job_ids)

        for job in jobs:
            if applied_count >= MAX_JOBS_PER_RUN:
                break

            job_id = job.get("job_id", "")
            if not job_id:
                print(f"   ⚠️  Missing job ID for result, skipping.")
                skipped_count += 1
                continue

            if job_id in seen_job_ids:
                continue
            seen_job_ids.add(job_id)

            job_title_found = job.get("title", "Unknown")
            company = job.get("company", "Unknown")

            if not job_id:
                print(f"   ⚠️  Missing job ID for {job_title_found} at {company}, skipping.")
                skipped_count += 1
                continue

            # Skip if already applied
            if already_applied(job_id, log):
                print(f"   ⏭️  Already applied to {job_title_found} at {company}")
                continue

            print(f"\n📋 Processing: {job_title_found} at {company}")

            # Step 2: Get full details
            if job.get("source") == "remotive":
                details = {
                    "title": job.get("title", ""),
                    "company": job.get("company", ""),
                    "location": job.get("location", ""),
                    "salary": job.get("salary", ""),
                    "full_description": job.get("full_description", ""),
                    "apply_url": job.get("apply_url", "")
                }
            else:
                details = get_job_details(job_id)
                if not details:
                    print(f"   ⚠️  Could not retrieve full details for {job_title_found}, skipping.")
                    skipped_count += 1
                    continue

            original_apply_url = job.get("apply_url")
            job.update(details)  # Merge details into job dict
            if job.get("source") == "remotive" and original_apply_url:
                job["apply_url"] = original_apply_url

            apply_url = job.get("apply_url")
            if not apply_url or not is_url_valid(apply_url):
                print(f"   ⚠️  Skipping because apply URL is invalid or unreachable: {apply_url}")
                skipped_count += 1
                continue

            # Step 3: Check fit
            should_apply, reason = check_job_fit(job)
            if not should_apply:
                print(f"   ❌ Skipping — {reason}")
                skipped_count += 1
                continue

            print(f"   ✅ Good fit — {reason}")

            if OPEN_BROWSER_ON_MATCH:
                apply_url = job.get("apply_url") or job.get("url")
                if apply_url:
                    opened = open_job_in_browser(apply_url)
                    if opened:
                        print(f"   🌐 Opened job posting in browser: {apply_url}")
                    else:
                        print(f"   🔗 Unable to open browser. Review this URL manually: {apply_url}")
                else:
                    print("   ⚠️  No apply URL available to open.")

            # Step 4: Generate cover letter
            cover_letter = generate_cover_letter(job)

            # Step 5: Submit (or just log if APPLY_AUTOMATICALLY=False)
            if APPLY_AUTOMATICALLY:
                status = await submit_application(job, cover_letter)
            else:
                # Review mode — save for manual review
                status = "pending_review"
                print(f"   📝 Cover letter saved for review (APPLY_AUTOMATICALLY=False)")

            # Log it
            entry = {
                "job_id": job_id,
                "title": job_title_found,
                "company": company,
                "location": job.get("location", ""),
                "apply_url": job.get("apply_url", ""),
                "status": status,
                "cover_letter": cover_letter,
                "applied_at": datetime.now().isoformat()
            }
            log.append(entry)
            save_log(log)

            if status == "applied":
                print(f"   🎉 Applied successfully!")
                applied_count += 1
            elif status == "manual":
                print(f"   📝 Opened in browser for manual application")
                applied_count += 1
            elif status == "pending_review":
                print(f"   📋 Saved to {LOG_FILE} for review")
                applied_count += 1

    # Summary
    print("\n" + "=" * 60)
    print("📊 RUN SUMMARY")
    print(f"   ✅ Processed: {applied_count} jobs")
    print(f"   ❌ Skipped:   {skipped_count} jobs (poor fit)")
    print(f"   📁 Log file:  {LOG_FILE}")
    print("=" * 60)

# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto Job Application Agent")
    parser.add_argument("--resume", "-r", help="Path to resume file to tailor searches", default=None)
    args = parser.parse_args()
    if args.resume:
        RESUME_FILE = args.resume
    asyncio.run(run_agent())
