# agent/tools.py
import os
import time
import requests
from pypdf import PdfReader

# Global cache for resume text
_RESUME_CACHE = None
# Global cache for GitHub data
_GITHUB_CACHE = None
_GITHUB_CACHE_TIME = 0


def _read_single_pdf(paths: list[str], label: str) -> str | None:
    """Finds the first existing PDF path in `paths` and extracts its text."""
    pdf_path = next((p for p in paths if os.path.exists(p)), None)
    if not pdf_path:
        return None

    reader = PdfReader(pdf_path)
    pages = []
    for page in reader.pages:
        extracted = page.extract_text()
        if extracted:
            pages.append(extracted.strip())

    content = "\n".join(pages).strip()
    if not content:
        return None

    return f"=== {label} ===\n{content}"


def extract_text_from_pdf() -> str:
    """Extracts text from both English and German resume PDFs with built-in caching."""
    global _RESUME_CACHE

    if _RESUME_CACHE is not None:
        return _RESUME_CACHE

    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(current_dir, ".."))

    resume_sources = [
        (
            "English Resume (Resume_Sadat_Mahmud_EN.pdf)",
            [
                os.path.join(current_dir, "Resume_Sadat_Mahmud_EN.pdf"),
                os.path.join(project_root, "Resume_Sadat_Mahmud_EN.pdf"),
                os.path.join(current_dir, "Resume_Sadat_Mahmud-2.pdf"),
                os.path.join(project_root, "Resume_Sadat_Mahmud-2.pdf"),
            ],
        ),
        (
            "German Lebenslauf (Lebenslauf_Sadat_Mahmud.pdf)",
            [
                os.path.join(current_dir, "Lebenslauf_Sadat_Mahmud.pdf"),
                os.path.join(project_root, "Lebenslauf_Sadat_Mahmud.pdf"),
            ],
        ),
    ]

    extracted_sections = []
    errors = []

    for label, paths in resume_sources:
        try:
            section = _read_single_pdf(paths, label)
            if section:
                extracted_sections.append(section)
        except Exception as e:
            errors.append(f"{label}: {e}")

    if not extracted_sections:
        if errors:
            return "Error extracting resume text: " + " | ".join(errors)
        return "No resume PDFs found in project or agent directory."

    combined_text = "\n\n".join(extracted_sections)
    if errors:
        combined_text += "\n\n[Partial extraction warnings: " + " | ".join(errors) + "]"

    _RESUME_CACHE = combined_text
    return _RESUME_CACHE


def get_github_projects(username: str = "SADAT334") -> str:
    """Fetches public repositories and tech stacks with a 1-hour TTL cache."""
    global _GITHUB_CACHE, _GITHUB_CACHE_TIME
    now = time.time()

    if _GITHUB_CACHE is not None and (now - _GITHUB_CACHE_TIME) < 3600:
        print("⚡ GITHUB CACHE HIT (0.0s)")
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
                created = repo.get("created_at", "")[:10]
                project_summaries.append(f"- **{name}** ({lang}, created {created}): {desc}")
            _GITHUB_CACHE = "\n".join(project_summaries)
            _GITHUB_CACHE_TIME = now
            return _GITHUB_CACHE
        return f"Could not retrieve GitHub data (status {response.status_code})."
    except Exception as e:
        return f"GitHub fetch error: {e}"