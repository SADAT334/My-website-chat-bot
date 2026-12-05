import time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any
from agent.agent import run_agent_chat

app = FastAPI(title="Sadat Mahmud Portfolio Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://sadatmahmud.github.io",
        "http://localhost:3000",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    history: List[Dict[str, Any]] = []

@app.get("/")
def health_check():
    return {"status": "ok", "agent": "Karoline Leavitt"}

@app.post("/chat")
def chat(req: ChatRequest):
    t_start = time.time()
    reply = run_agent_chat(req.message, req.history)
    print(f"⏱️ Total /chat time: {round(time.time() - t_start, 2)}s")
    return {"reply": reply}