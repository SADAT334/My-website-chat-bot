import time
from typing import List, Dict, Any, Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from agent.agent import run_agent_chat, send_email_transcript

app = FastAPI(title="Sadat Mahmud Portfolio Agent")



app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://www.sadatmahmud.com",
        "https://sadatmahmud.com",
        "https://sadatmahmud.github.io",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    history: List[Dict[str, Any]] = []


class ContactInfo(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    linkedin: Optional[str] = None
    whatsapp: Optional[str] = None


@app.get("/")
def health_check():
    return {"status": "ok", "agent": "Karoline"}


@app.post("/chat")
def chat(req: ChatRequest):
    t_start = time.time()
    reply = run_agent_chat(req.message, req.history)
    print(f"⏱️ Total /chat time: {round(time.time() - t_start, 2)}s")
    return {"reply": reply}


@app.post("/contact")
async def submit_contact(info: ContactInfo):
    details = [
        f"Name: {info.name or 'Not provided'}",
        f"Email: {info.email or 'Not provided'}",
        f"LinkedIn: {info.linkedin or 'Not provided'}",
        f"WhatsApp: {info.whatsapp or 'Not provided'}",
    ]
    formatted = "\n".join(details)

    # Only email if the visitor actually filled in at least one field
    if any([info.name, info.email, info.linkedin, info.whatsapp]):
        send_email_transcript(
            client_message=f"📩 OPTIONAL CONTACT FORM SUBMITTED:\n{formatted}",
            agent_reply="Visitor submitted optional contact info via the portfolio popup.",
        )
        return {"status": "saved", "message": "Got it—Sadat will reach out personally."}

    return {"status": "skipped", "message": "No problem at all—feel free to chat anonymously."}