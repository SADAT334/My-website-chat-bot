# app.py
import gradio as gr
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from agent.agent import run_agent_chat

# --- Your existing Gradio UI, unchanged ---
demo = gr.ChatInterface(
    fn=run_agent_chat,
    title="Sadat Mahmud's Portfolio Assistant",
    description="Meet Karoline Ravitt, Sadat's Communications Director. Ask anything about his background, data science projects, and technical stack!"
)

# --- FastAPI app that will host both the Gradio UI and your custom /chat route ---
app = FastAPI()

# Allow your website's domain to call this API (adjust origins as needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for production, replace "*" with your actual website domain, e.g. "https://sadatmahmud.com"
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/chat")
async def chat_endpoint(request: Request):
    """Custom REST endpoint for the website's chat widget."""
    body = await request.json()
    message = body.get("message", "")

    if not message.strip():
        return {"response": "Please send a non-empty message."}

    # run_agent_chat expects (message, history) — website widget has no history, so pass empty list
    reply_text = run_agent_chat(message, [])
    return {"response": reply_text}

# Mount the Gradio app onto the FastAPI app at the root path.
# The Gradio UI will still be visible at your Space's normal URL,
# while /chat becomes available as a plain JSON API for your widget.
app = gr.mount_gradio_app(app, demo, path="/")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)