import html
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests

TIMEOUT = 15
NOW = datetime.now(timezone.utc)
CUTOFF = NOW - timedelta(days=7)

PORTFOLIO_SKILLS = [
    "aws", "eks", "ecs", "lambda", "terraform", "ansible",
    "kubernetes", "k8s", "docker", "argocd", "helm", "istio",
    "github actions", "ci/cd", "cicd", "jenkins", "gitops",
    "prometheus", "grafana", "opentelemetry", "jaeger", "loki",
    "devsecops", "kyverno", "opa", "trivy", "vault", "falco",
    "linux", "bash", "python", "sre", "observability", "security",
]

ROLE_KEYWORDS = [
    "devops", "sre", "site reliability", "devsecops",
    "cloud engineer", "cloud intern", "platform engineer",
    "infrastructure", "kubernetes", "release engineer",
    "cloud security", "build and release",
]

EXCLUDE_SENIOR = [
    "senior", "sr.", "sr ", "staff", "principal", "lead",
    "manager", "director", "architect", "head of", "vp ",
    "vice president", "distinguished", "fellow", "iii", "iv",
    "l5", "l6", "l7", "5+ years", "6+ years", "7+ years", "8+ years",
]

LOCATION_KEYWORDS = [
    "india", "pune", "bengaluru", "bangalore", "hyderabad",
    "mumbai", "delhi", "ncr", "noida", "gurgaon", "gurugram",
    "chennai", "remote", "anywhere", "worldwide", "apac",
]

MNC_KEYWORDS = [
    "amazon", "aws", "google", "microsoft", "ibm", "red hat", "cisco",
    "oracle", "sap", "intel", "apple", "meta", "nvidia", "servicenow",
    "accenture", "tcs", "infosys", "wipro", "cognizant", "capgemini",
    "deloitte", "ey", "pwc", "kpmg", "jpmorgan", "goldman", "morgan stanley",
    "barclays", "deutsche", "ubs", "mastercard", "visa", "siemens", "bosch",
    "dell", "hp", "vmware", "broadcom", "salesforce", "adobe", "walmart",
]

MIDSIZE_KEYWORDS = [
    "postman", "browserstack", "razorpay", "atlassian", "zoho", "freshworks",
    "druva", "pubmatic", "veritas", "datadog", "crowdstrike", "cloudflare",
    "hashicorp", "rubrik", "cohesity", "confluent", "mongodb", "elastic",
    "moengage", "chargebee", "phonepe", "swiggy", "zomato", "cred", "meesho",
    "paytm", "flipkart", "groww", "zerodha", "nykaa", "bmc", "persistent",
]

GREENHOUSE_BOARDS = {
    "MNCs & Global Tech": [
        ("Cloudflare", "cloudflare"),
        ("Datadog", "datadog"),
        ("Stripe", "stripe"),
        ("GitLab", "gitlab"),
        ("Elastic", "elastic"),
        ("MongoDB", "mongodb"),
        ("Twilio", "twilio"),
        ("Confluent", "confluent"),
    ],
    "Mid-Size & Product / SaaS Companies": [
        ("Postman", "postman"),
        ("BrowserStack", "browserstack"),
        ("Razorpay", "razorpay"),
        ("Druva", "druva"),
        ("Rubrik", "rubrik"),
        ("Cohesity", "cohesity"),
        ("Harness", "harness"),
        ("Grafana Labs", "grafanalabs"),
        ("Snyk", "snyk"),
    ],
    "Startups & High-Growth Tech": [
        ("Supabase", "supabase"),
        ("Vercel", "vercel"),
        ("Linear", "linear"),
        ("Tailscale", "tailscale"),
        ("Render", "render"),
        ("Fly.io", "flyio"),
    ],
}


def is_relevant_role(title: str) -> bool:
    t = title.lower()
    if any(bad in t for bad in EXCLUDE_SENIOR):
        return False
    return any(k in t for k in ROLE_KEYWORDS)


def is_relevant_location(location: str) -> bool:
    loc = (location or "").lower()
    return any(k in loc for k in LOCATION_KEYWORDS)


def detect_job_type(title: str) -> str:
    t = title.lower()
    if "intern" in t or "trainee" in t or "apprentice" in t:
        return "Internship"
    return "Entry-Level / Junior"


def match_skills(text: str) -> str:
    low = text.lower()
    found = [s.upper() if len(s) <= 4 else s.title() for s in PORTFOLIO_SKILLS if s in low]
    return ", ".join(dict.fromkeys(found[:6])) or "DevOps / Cloud"


def classify_company(company_name: str) -> str:
    low = (company_name or "").lower()
    if any(k in low for k in MNC_KEYWORDS):
        return "MNCs & Global Tech"
    if any(k in low for k in MIDSIZE_KEYWORDS):
        return "Mid-Size & Product / SaaS Companies"
    return "Startups & High-Growth Tech"


def format_age(dt: datetime) -> str:
    days = max(0, (NOW - dt).days)
    if days == 0:
        return "Today"
    if days == 1:
        return "1 day ago"
    return f"{days} days ago"


def parse_iso_date(value: str):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def fetch_greenhouse() -> dict:
    results = {cat: [] for cat in GREENHOUSE_BOARDS}
    for category, companies in GREENHOUSE_BOARDS.items():
        for company_name, slug in companies:
            url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
            try:
                resp = requests.get(url, timeout=TIMEOUT)
                if resp.status_code != 200:
                    continue
                for job in resp.json().get("jobs", []):
                    title = job.get("title", "")
                    location = (job.get("location") or {}).get("name", "")
                    updated = parse_iso_date(job.get("updated_at", ""))
                    if not updated or updated < CUTOFF:
                        continue
                    if not is_relevant_role(title) or not is_relevant_location(location):
                        continue
                    results[category].append({
                        "title": title,
                        "company": company_name,
                        "type": detect_job_type(title),
                        "location": location or "India / Remote",
                        "age": format_age(updated),
                        "skills": match_skills(f"{title} {location}"),
                        "url": job.get("absolute_url", ""),
                    })
            except Exception:
                continue
    return results


def fetch_jsearch() -> dict:
    results = {
        "MNCs & Global Tech": [],
        "Mid-Size & Product / SaaS Companies": [],
        "Startups & High-Growth Tech": [],
    }
    api_key = os.environ.get("RAPIDAPI_KEY", "").strip()
    if not api_key:
        return results

    queries = [
        "DevOps Intern OR Fresher OR Junior in Pune, India",
        "SRE OR Site Reliability Engineer Intern OR Junior in India",
        "DevSecOps OR Cloud Engineer Intern OR Fresher in India",
    ]
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }

    for q in queries:
        try:
            resp = requests.get(
                "https://jsearch.p.rapidapi.com/search",
                headers=headers,
                params={"query": q, "page": "1", "num_pages": "1", "date_posted": "week"},
                timeout=TIMEOUT,
            )
            if resp.status_code != 200:
                continue
            for job in resp.json().get("data", []):
                title = job.get("job_title", "")
                if not is_relevant_role(title):
                    continue
                company = job.get("employer_name", "Unknown")
                city = job.get("job_city") or ""
                country = job.get("job_country") or "India"
                loc = f"{city}, {country}".strip(", ")
                if job.get("job_is_remote"):
                    loc = f"{loc} (Remote)" if loc else "Remote"
                posted = parse_iso_date(job.get("job_posted_at_datetime_utc", ""))
                age = format_age(posted) if posted else "< 7 days"
                desc = job.get("job_description", "")[:1500]
                category = classify_company(company)
                results[category].append({
                    "title": title,
                    "company": company,
                    "type": detect_job_type(title),
                    "location": loc,
                    "age": age,
                    "skills": match_skills(f"{title} {desc}"),
                    "url": job.get("job_apply_link") or job.get("job_google_link", ""),
                })
        except Exception:
            continue
    return results


def fetch_remotive() -> list:
    jobs = []
    try:
        resp = requests.get(
            "https://remotive.com/api/remote-jobs?category=devops-sysadmin&limit=50",
            timeout=TIMEOUT,
        )
        if resp.status_code != 200:
            return jobs
        for job in resp.json().get("jobs", []):
            title = job.get("title", "")
            location = job.get("candidate_required_location", "Remote")
            posted = parse_iso_date(job.get("publication_date", ""))
            if not posted or posted < CUTOFF:
                continue
            if not is_relevant_role(title) or not is_relevant_location(location):
                continue
            tags = " ".join(job.get("tags", []))
            jobs.append({
                "title": title,
                "company": job.get("company_name", "Unknown"),
                "type": detect_job_type(title),
                "location": location,
                "age": format_age(posted),
                "skills": match_skills(f"{title} {tags}"),
                "url": job.get("url", ""),
            })
    except Exception:
        pass
    return jobs


def fetch_arbeitnow() -> list:
    jobs = []
    try:
        resp = requests.get("https://www.arbeitnow.com/api/job-board-api", timeout=TIMEOUT)
        if resp.status_code != 200:
            return jobs
        for job in resp.json().get("data", []):
            title = job.get("title", "")
            location = job.get("location", "")
            if job.get("remote"):
                location = f"{location} (Remote)" if location else "Remote"
            created_ts = job.get("created_at")
            if not created_ts:
                continue
            posted = datetime.fromtimestamp(created_ts, tz=timezone.utc)
            if posted < CUTOFF:
                continue
            if not is_relevant_role(title) or not is_relevant_location(location):
                continue
            tags = " ".join(job.get("tags", []))
            jobs.append({
                "title": title,
                "company": job.get("company_name", "Unknown"),
                "type": detect_job_type(title),
                "location": location or "Remote",
                "age": format_age(posted),
                "skills": match_skills(f"{title} {tags}"),
                "url": job.get("url", ""),
            })
    except Exception:
        pass
    return jobs


def dedupe(items: list) -> list:
    seen = set()
    out = []
    for item in items:
        key = item["url"] or f"{item['company']}|{item['title']}"
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def render_table(jobs: list) -> str:
    if not jobs:
        return "<p style='color:#666;font-size:14px;'>No matching openings found in this category today — check the live &lt;7-day links below.</p>"
    rows = []
    for j in jobs[:15]:
        rows.append(
            f"<tr>"
            f"<td style='padding:8px;border:1px solid #ddd;'><b>{html.escape(j['title'])}</b></td>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{html.escape(j['company'])}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{html.escape(j['type'])}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{html.escape(j['location'])}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{html.escape(j['age'])}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{html.escape(j['skills'])}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'><a href='{html.escape(j['url'])}'>Apply</a></td>"
            f"</tr>"
        )
    return (
        "<table style='border-collapse:collapse;width:100%;font-size:13px;'>"
        "<thead><tr style='background:#f4f6f8;text-align:left;'>"
        "<th style='padding:8px;border:1px solid #ddd;'>Role</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Company</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Type</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Location</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Posted</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Matching Skills</th>"
        "<th style='padding:8px;border:1px solid #ddd;'>Link</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )


def build_html(categorized: dict) -> str:
    today_str = NOW.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y")
    sections = []
    for cat, items in categorized.items():
        sections.append(f"<h3 style='color:#1a73e8;margin-top:24px;'>{html.escape(cat)} ({len(items)})</h3>")
        sections.append(render_table(items))

    live_links = """
    <h3 style="color:#1a73e8;margin-top:28px;">Live &lt; 7 Days One-Click Apply Filters</h3>
    <ul style="line-height:1.8;font-size:14px;">
      <li><a href="https://www.linkedin.com/jobs/search/?keywords=%28DevOps%20OR%20SRE%20OR%20DevSecOps%29%20%28Intern%20OR%20Fresher%20OR%20Junior%20OR%20Entry%29&location=India&f_TPR=r604800&f_E=1%2C2">LinkedIn — DevOps / SRE / DevSecOps (India, Past 7 Days, Intern &amp; Entry-Level)</a></li>
      <li><a href="https://www.linkedin.com/jobs/search/?keywords=%28DevOps%20OR%20SRE%20OR%20DevSecOps%29%20%28Intern%20OR%20Fresher%20OR%20Junior%29&location=Pune%2C%20Maharashtra%2C%20India&f_TPR=r604800&f_E=1%2C2">LinkedIn — Pune Priority (Past 7 Days)</a></li>
      <li><a href="https://in.indeed.com/jobs?q=%28DevOps+OR+SRE+OR+DevSecOps%29+%28Intern+OR+Fresher+OR+Junior%29&l=Pune%2C+Maharashtra&fromage=7">Indeed India — Pune DevOps / SRE / DevSecOps (Past 7 Days)</a></li>
      <li><a href="https://www.naukri.com/devops-fresher-jobs?experience=0&jobAge=7">Naukri — DevOps / Cloud Fresher 0–1 yr (Past 7 Days)</a></li>
      <li><a href="https://wellfound.com/location/india/l/devops-engineer">Wellfound — Startup DevOps &amp; SRE Roles (India / Remote)</a></li>
      <li><a href="https://internshala.com/internships/devops-internship/">Internshala — DevOps / Cloud Internships</a></li>
    </ul>
    """

    return f"""
    <html>
      <body style="font-family:Arial,sans-serif;color:#222;max-width:900px;margin:auto;">
        <h2 style="margin-bottom:4px;">Daily DevOps / SRE / DevSecOps Digest — {today_str}</h2>
        <p style="color:#555;margin-top:0;">Filtered for <b>Entry-Level / Internships</b> posted <b>&lt; 7 days ago</b> (India, Pune &amp; Remote) matched to your AWS, Kubernetes, Terraform, Observability &amp; DevSecOps stack.</p>
        {''.join(sections)}
        {live_links}
      </body>
    </html>
    """


def send_email(subject: str, html_body: str):
    gmail_user = os.environ["GMAIL_USER"]
    gmail_pass = os.environ["GMAIL_APP_PASSWORD"]
    to_email = os.environ.get("TO_EMAIL", gmail_user)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = to_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_pass)
        server.sendmail(gmail_user, [to_email], msg.as_string())


def main():
    categorized = fetch_greenhouse()
    jsearch_jobs = fetch_jsearch()
    for cat, items in jsearch_jobs.items():
        categorized[cat].extend(items)

    extra_startups = fetch_remotive() + fetch_arbeitnow()
    categorized["Startups & High-Growth Tech"].extend(extra_startups)

    for cat in categorized:
        categorized[cat] = dedupe(categorized[cat])

    total = sum(len(v) for v in categorized.values())
    today_str = NOW.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y")
    subject = f"Daily DevOps/SRE/DevSecOps Jobs ({today_str}) — {total} Matches"
    html_body = build_html(categorized)
    send_email(subject, html_body)
    print(f"Sent email with {total} matching openings.")


if __name__ == "__main__":
    main()
