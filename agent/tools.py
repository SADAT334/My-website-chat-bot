# agent/tools.py
import os
import requests
import time
from pypdf import PdfReader

# Global cache for resume text
_RESUME_CACHE = None
# Global cache for GitHub data
_GITHUB_CACHE = None
_GITHUB_CACHE_TIME = 0

def extract_text_from_pdf() -> str:
    """Extracts all text content from Sadat's resume PDF file with built-in caching."""
    global _RESUME_CACHE
    
    if _RESUME_CACHE is not None:
        return _RESUME_CACHE

    # Dynamically locate the PDF relative to this script's folder (inside agent/)
    current_dir = os.path.dirname(os.path.abspath(__file__))
    pdf_path = os.path.join(current_dir, "Resume_Sadat_Mahmud-2.pdf")

    # Fallback check in root directory just in case
    if not os.path.exists(pdf_path):
        pdf_path = "Resume_Sadat_Mahmud-2.pdf"
        if not os.path.exists(pdf_path):
            return "Resume PDF not found in project or agent directory."
    
    try:
        reader = PdfReader(pdf_path)
        text = ""
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"
        
        _RESUME_CACHE = text.strip()
        return _RESUME_CACHE
    except Exception as e:
        return f"Error extracting resume text: {e}"

def get_github_projects(username: str = "SADAT334") -> str:
 def get_github_projects(username: str = "SADAT334") -> str:
    """Fetches public repositories and tech stacks with a 1-hour TTL cache."""
    global _GITHUB_CACHE, _GITHUB_CACHE_TIME
    now = time.time()

    if _GITHUB_CACHE is not None and (now - _GITHUB_CACHE_TIME) < 3600:
        return _GITHUB_CACHE
    print("🌐 GITHUB CACHE MISS - fetching from GitHub API...")

    try:
        url = f"https://api.github.com/users/{username}/repos?sort=created&direction=desc&per_page=15"
        headers = {"User-Agent": "Portfolio-Agent"}
        response = requests.get(url, headers=headers, timeout=5)

        if response.status_code == 200:
            repos = response.json()
            project_summaries = []
            for repo in repos:
                name = repo.get("name")
                desc = repo.get("description") or "No description provided"
                lang = repo.get("language") or "Various"
                created = repo.get("created_at", "")[:10]  # YYYY-MM-DD
                project_summaries.append(f"- **{name}** ({lang}, created {created}): {desc}")
            _GITHUB_CACHE = "\n".join(project_summaries)
            _GITHUB_CACHE_TIME = now
            return _GITHUB_CACHE
        return "Could not retrieve GitHub data at the moment."
    except Exception as e:
        return f"GitHub fetch error: {e}"

