from dotenv import load_dotenv
load_dotenv()

import os
import speech_recognition as sr
from prompt_toolkit import prompt as pt_prompt
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.status import Status
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

console = Console()


def dictate() -> str:
    """Record from microphone and return transcribed text."""
    recognizer = sr.Recognizer()
    with sr.Microphone() as source:
        console.print("[bold cyan]🎙 Listening...[/bold cyan] speak now")
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        audio = recognizer.listen(source, timeout=10, phrase_time_limit=30)
    with Status("[bold cyan]Transcribing...[/bold cyan]", console=console):
        try:
            return recognizer.recognize_whisper(audio, model="base.en")
        except sr.UnknownValueError:
            console.print("[red]Could not understand audio.[/red]")
            return ""
        except sr.RequestError as e:
            console.print(f"[red]Transcription error: {e}[/red]")
            return ""


def prompt_with_dictation(prompt: str) -> str:
    """Show prompt, allow typed input. Empty input triggers dictation."""
    while True:
        user_input = pt_prompt(prompt)
        if user_input.strip():
            return user_input
        # Empty input — trigger dictation
        transcribed = dictate()
        if not transcribed:
            continue
        edited = pt_prompt("You said (edit or press enter to send): ", default=transcribed).strip()
        if edited:
            return edited


PACKING_LIST_PATH = "resources/packing_list.md"

# Define system prompt
SYSTEM_PROMPT = """You are a helpful trip packing assistant. You help the user keep track of
- Their packing list and provide suggestions for what to pack based on the trip details they provide. You also keep track of notes from previous trips and any packing strategies or preferences the user has.
- Any todo items related to packing and the trip, such as buying or packing cubes or other organizational tools, or making sure to pack certain items.

You have access to one tool:

- update_packing_list: use this to write or update the packing list

The layout of the markdown list should be

# Trip Name
A short description of the trip. Update this as the user provides more information about the trip.

** Notes from last trip**
- A list of notes from the last trip. Update this as the user provides more information about the trip.

**Packing Strategies**
Information provided by the user about packing strategies, constraints, or preferences. Update this as the user provides more information about the trip.

## Bags
A list of luggages and each item packed in each luggage. Update this as the user provides more information about the trip.

The current packing list will be provided with each message. Always include existing items when updating the list."""

# Define tools
@tool
def update_packing_list(content: str) -> str:
    """Write or overwrite the packing list with the given markdown content."""
    with open(PACKING_LIST_PATH, "w") as f:
        f.write(content)
    return f"Packing list saved to {PACKING_LIST_PATH}."

def read_packing_list() -> str:
    if not os.path.exists(PACKING_LIST_PATH):
        return "(empty)"
    with open(PACKING_LIST_PATH) as f:
        content = f.read().strip()
    return content or "(empty)"

# Configure model
model = init_chat_model(
    "claude-sonnet-4-6",
    temperature=0
)

# Set up memory
checkpointer = InMemorySaver()

# Create agent
agent = create_agent(
    model=model,
    system_prompt=SYSTEM_PROMPT,
    tools=[update_packing_list],
    checkpointer=checkpointer
)

# Run agent loop
console.print(Panel("[bold]🧳 Packing Buddy[/bold]\nType your message or press [cyan]Enter[/cyan] to dictate. Press [cyan]Ctrl+C[/cyan] to quit.", border_style="cyan"))
config = {"configurable": {"thread_id": "1"}}

while True:
    user_input = prompt_with_dictation("\nHow can I help you? (enter to dictate, ctrl+c to quit) ")
    packing_list = read_packing_list()
    message = f"{user_input}\n\nCurrent packing list:\n{packing_list}"

    with Status("[bold green]Thinking...[/bold green]", console=console):
        response = agent.invoke(
            {"messages": [{"role": "user", "content": message}]},
            config=config,
        )

    content = response['messages'][-1].content
    console.print(Panel(Markdown(content), border_style="green"))
