# app.py
import json
import gradio as gr
from agent.agent import run_agent_chat


def ui_chat(message, history):
    """Used by the Gradio UI on the Space itself."""
    return run_agent_chat(message, history)


def ask_api(message, history_json):
    """
    Stable endpoint for the website widget: /ask
    History arrives as a JSON string so Gradio never has to guess the type.
    """
    try:
        history = json.loads(history_json) if history_json else []
    except Exception:
        history = []
    return run_agent_chat(message, history)


demo = gr.ChatInterface(
    fn=ui_chat,
    title="Sadat Mahmud's Portfolio Assistant",
    description="Meet Karoline Ravitt, Sadat's Communications Director. Ask anything about his background, data science projects, and technical stack!",
)

# Hidden, explicitly-named API endpoint used by index.html.
with demo:
    _api_message = gr.Textbox(visible=False, label="message")
    _api_history = gr.Textbox(visible=False, label="history_json")
    _api_output = gr.Textbox(visible=False, label="reply")
    _api_button = gr.Button(visible=False)

    _api_button.click(
        fn=ask_api,
        inputs=[_api_message, _api_history],
        outputs=[_api_output],
        api_name="ask",
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
