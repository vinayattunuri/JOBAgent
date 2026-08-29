# 🤖 Auto Job Application Agent

Automatically finds jobs via the Remotive real-job feed, writes personalized cover letters,
and opens valid application URLs in your browser — running on your local machine for ~$4-8/month.

---

## 📁 Files
```
job_agent.py          ← Main agent script
requirements.txt      ← Python dependencies
.env                  ← Your API key (never share this)
applications.json     ← Auto-created log of all applications
README.md
```

---

## ⚙️ Setup (One Time)

### 1. Install Python
Download from https://python.org (3.10 or higher)

### 2. Install dependencies
Open terminal/command prompt in this folder and run:
```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Add your API key
Edit `.env` and paste your Anthropic API key:
```
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxx
```
Get your key at: https://console.anthropic.com

### 4. Update your profile
Open `job_agent.py` and fill in YOUR_PROFILE at the top:
```python
YOUR_PROFILE = {
    "name": "Your Full Name",
    "email": "your@email.com",
    "phone": "123-456-7890",
    ...
}
```

### 5. Test it (review mode)
First run with `APPLY_AUTOMATICALLY = False` (default) — this saves
cover letters to `applications.json` without submitting anything.
```bash
python job_agent.py
```
Review `applications.json` to see the jobs found and cover letters written.

### 6. Enable auto-submit
Once happy with results, set in `job_agent.py`:
```python
APPLY_AUTOMATICALLY = True
```

---

## ⏰ Schedule to Run Daily (Free)

### Windows — Task Scheduler
1. Open **Task Scheduler** (search in Start menu)
2. Click **Create Basic Task**
3. Name: `Job Agent`
4. Trigger: **Daily** at 9:00 AM
5. Action: **Start a program**
6. Program: `python`
7. Arguments: `C:\path\to\job_agent\job_agent.py`
8. Click Finish

### Mac / Linux — Cron Job
Open terminal and run:
```bash
crontab -e
```
Add this line (runs every day at 9am):
```
0 9 * * * cd /path/to/job_agent && python job_agent.py >> agent.log 2>&1
```

---

## 💰 Monthly Cost Breakdown

| Component         | Cost        |
|-------------------|-------------|
| Claude Sonnet API | ~$4–8/month |
| Remotive feed     | Free        |
| browser-use       | Free        |
| Your PC           | $0 hosting  |
| **Total**         | **$4–8/mo** |

---

## 📊 How to Read applications.json

Each entry looks like:
```json
{
  "job_id": "abc123",
  "title": "Data Analyst",
  "company": "Acme Corp",
  "location": "Austin, TX",
  "apply_url": "https://...",
  "status": "applied",
  "cover_letter": "...",
  "applied_at": "2026-05-10T09:00:00"
}
```

Status values:
- `pending_review` — saved but not submitted yet
- `applied` — successfully submitted
- `failed` — submission failed (apply manually via apply_url)

---

## 🔧 Tuning Tips

- **Too many skips?** Lower the fit score threshold in `check_job_fit()` from 6 to 5
- **Too slow?** Reduce `MAX_JOBS_PER_RUN` or remove job titles you don't want
- **Cost too high?** Make sure `cache_control` is set (it's on by default)
- **Browser issues?** Run `playwright install chromium` again

---

## 🆘 Troubleshooting

**"API key not found"** → Check your `.env` file has the correct key

**"browser-use not found"** → Run `pip install browser-use langchain-anthropic`

**"Playwright not found"** → Run `pip install playwright && playwright install chromium`

**Jobs not found** → Check your internet connection and that `ANTHROPIC_API_KEY` is valid
