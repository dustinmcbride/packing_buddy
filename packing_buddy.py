from dotenv import load_dotenv
load_dotenv()

import os
import sys
import argparse
import urllib.request
import urllib.parse
import urllib.error
import json
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Input, RichLog, Static, TextArea


def parse_args():
    parser = argparse.ArgumentParser(description="Packing Buddy")
    parser.add_argument("trip_name", help="Name of the current trip (e.g. 'paris_2026')")
    parser.add_argument("trips_dir", help="Directory containing trip packing list files")
    return parser.parse_args()


def load_past_trips(trips_dir: str, current_file: str) -> str:
    past = []
    for fname in sorted(os.listdir(trips_dir)):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(trips_dir, fname)
        if os.path.abspath(fpath) == os.path.abspath(current_file):
            continue
        with open(fpath) as f:
            content = f.read().strip()
        if content:
            past.append(f"--- {fname} ---\n{content}")
    return "\n\n".join(past) if past else "(none)"


args = parse_args()
trip_name = args.trip_name.removesuffix(".md")
PACKING_LIST_PATH = os.path.join(args.trips_dir, f"{trip_name}.md")
PAST_TRIPS = load_past_trips(args.trips_dir, PACKING_LIST_PATH)

_SYSTEM_PROMPT_TEMPLATE = """You are a helpful trip packing assistant. You help the user keep track of
- Their packing list and provide suggestions for what to pack based on the trip details they provide. You also keep track of notes from previous trips and any packing strategies or preferences the user has.
- Any todo items related to packing and the trip, such as buying or packing cubes or other organizational tools, or making sure to pack certain items.

You have access to two tools:

- update_packing_list: use this to write or update the packing list
- get_weather_forecast: use this to look up the weather forecast for the trip destination and dates. Call this proactively when the user mentions a destination and travel dates, then use the forecast to suggest appropriate clothing and gear.

The layout of the markdown list should be

# Trip Name
A short description of the trip. Update this as the user provides more information about the trip.

** Notes from last trip**
- A list of notes from the last trip. Update this as the user provides more information about the trip.

**Packing Strategies**
Information provided by the user about packing strategies, constraints, or preferences. Update this as the user provides more information about the trip.

## Bags
A list of luggages and each item packed in each luggage. Update this as the user provides more information about the trip.

The current packing list will be provided with each message. Always include existing items when updating the list.

Past trip packing lists are provided below for reference. Use them to identify items the user commonly packs, notes from previous trips, and packing strategies. Proactively suggest items that appear in past trips but are missing from the current list.

{PAST_TRIPS}

When your response ends with a yes/no question or asks for confirmation, prefix the entire response with [QUESTION] on its own line. Example:
[QUESTION]
I can add sunscreen to your toiletries bag. Should I go ahead?"""

SYSTEM_PROMPT = _SYSTEM_PROMPT_TEMPLATE.replace("{PAST_TRIPS}", PAST_TRIPS)


@tool
def update_packing_list(content: str) -> str:
    """Write or overwrite the packing list with the given markdown content."""
    with open(PACKING_LIST_PATH, "w") as f:
        f.write(content)
    return f"Packing list saved to {PACKING_LIST_PATH}."


@tool
def get_weather_forecast(city: str, start_date: str, end_date: str) -> str:
    """Get weather forecast for a city and date range (dates as YYYY-MM-DD).
    Use this to suggest appropriate clothing and gear based on expected weather."""
    # Geocode city
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city)}&count=1"
    with urllib.request.urlopen(geo_url) as r:
        geo = json.loads(r.read())
    if not geo.get("results"):
        return f"Could not find location: {city}"
    loc = geo["results"][0]
    lat, lon = loc["latitude"], loc["longitude"]
    name = f"{loc['name']}, {loc.get('country', '')}"

    # Fetch forecast
    wx_url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"
        f"&temperature_unit=fahrenheit&precipitation_unit=inch"
        f"&start_date={start_date}&end_date={end_date}&timezone=auto"
    )
    try:
        with urllib.request.urlopen(wx_url) as r:
            wx = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return f"Weather API error: {e.code} for URL: {wx_url}\nBody: {e.read().decode()}"

    daily = wx["daily"]
    lines = [f"Weather forecast for {name} ({start_date} to {end_date}):"]
    wmo = {0:"Clear",1:"Mainly clear",2:"Partly cloudy",3:"Overcast",
           45:"Fog",51:"Light drizzle",61:"Light rain",63:"Moderate rain",
           65:"Heavy rain",71:"Light snow",73:"Moderate snow",75:"Heavy snow",
           80:"Rain showers",81:"Heavy showers",95:"Thunderstorm"}
    for date, hi, lo, precip, code in zip(
        daily["time"], daily["temperature_2m_max"], daily["temperature_2m_min"],
        daily["precipitation_sum"], daily["weather_code"]
    ):
        cond = wmo.get(code, f"Code {code}")
        lo_str = f"{lo:.0f}" if lo is not None else "?"
        hi_str = f"{hi:.0f}" if hi is not None else "?"
        pr_str = f"{precip:.2f}" if precip is not None else "?"
        lines.append(f"  {date}: {cond}, {lo_str}–{hi_str}°F, precip {pr_str}\"")
    return "\n".join(lines)


def read_packing_list() -> str:
    if not os.path.exists(PACKING_LIST_PATH):
        return "(empty)"
    with open(PACKING_LIST_PATH) as f:
        content = f.read().strip()
    return content or "(empty)"


model = init_chat_model("claude-sonnet-4-6", temperature=0)
checkpointer = InMemorySaver()
agent = create_agent(
    model=model,
    system_prompt=SYSTEM_PROMPT,
    tools=[update_packing_list, get_weather_forecast],
    checkpointer=checkpointer,
)
config = {"configurable": {"thread_id": "1"}}


class DictateInput(Input):
    """Input that triggers dictation on Enter when empty."""

    def _on_key(self, event) -> None:
        if event.key == "enter" and not self.value.strip():
            event.prevent_default()
            event.stop()
            self.app.run_worker(self.app._dictate_and_fill(), exclusive=False)  # type: ignore
        elif event.key == "escape":
            event.prevent_default()
            event.stop()
            self.value = ""


class PackingBuddy(App):
    CSS = """
    #left {
        width: 1fr;
        border: solid green;
        padding: 1;
    }
    #right {
        width: 1fr;
        border: solid cyan;
        padding: 1;
    }
    #packing {
        height: 1fr;
    }
    #input-bar {
        height: 3;
        dock: bottom;
    }
    #status {
        height: 1;
        dock: bottom;
        color: yellow;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="left"):
                yield Static("🧳 [bold]Chat[/bold]", markup=True)
                yield RichLog(id="chat", wrap=True, markup=True)
            with Vertical(id="right"):
                yield Static("📋 [bold]Packing List[/bold]", markup=True)
                yield TextArea(read_packing_list(), id="packing", language="markdown", tab_behavior="focus")
        yield Static("", id="status")
        yield DictateInput(placeholder="Type a message or press Enter to dictate...", id="input-bar")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#input-bar").focus()

    def set_status(self, msg: str) -> None:
        self.query_one("#status", Static).update(msg)

    def append_chat(self, text: str, style: str = "") -> None:
        log = self.query_one("#chat", RichLog)
        if style:
            log.write(f"[{style}]{text}[/{style}]")
        else:
            log.write(text)

    def refresh_packing_list(self) -> None:
        self.query_one("#packing", TextArea).load_text(read_packing_list())

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        if event.text_area.id == "packing":
            with open(PACKING_LIST_PATH, "w") as f:
                f.write(event.text_area.text)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        user_input = event.value.strip()
        if not user_input:
            return
        event.input.clear()
        self._send_message(user_input)

    def _send_message(self, user_input: str) -> None:
        self.append_chat(f"You: {user_input}", "bold white")
        self.set_status("Thinking...")
        self.run_worker(self._invoke_agent(user_input), exclusive=True)

    async def _invoke_agent(self, user_input: str) -> None:
        packing_list = read_packing_list()
        message = f"{user_input}\n\nCurrent packing list:\n{packing_list}"
        response = await self.run_in_thread(
            lambda: agent.invoke(
                {"messages": [{"role": "user", "content": message}]},
                config=config,
            )
        )
        content = response["messages"][-1].content
        is_question = content.startswith("[QUESTION]")
        display = content.removeprefix("[QUESTION]").lstrip("\n")
        self.append_chat(f"Assistant: {display}", "green")
        self.refresh_packing_list()
        self.set_status("")
        if is_question:
            self.query_one("#input-bar", DictateInput).value = "Yes"

    async def action_dictate(self) -> None:
        await self._dictate_and_fill()

    async def _dictate_and_fill(self) -> None:
        input_widget = self.query_one("#input-bar", DictateInput)
        input_widget.placeholder = "🎙 Listening... speak now"
        self.set_status("🎙 Listening...")
        transcribed, error = await self.run_in_thread(self._do_dictate)
        input_widget.placeholder = "Type a message or press Enter to dictate..."
        self.set_status("")
        if error:
            self.set_status(f"Dictation error: {error}")
        elif transcribed:
            input_widget.value = transcribed
            input_widget.focus()
        else:
            self.set_status("Dictation returned empty — try speaking louder or longer")

    def _do_dictate(self) -> tuple[str, str]:
        import subprocess, sys
        script = (
            "import speech_recognition as sr\n"
            "r = sr.Recognizer()\n"
            "r.pause_threshold = 2.0\n"
            "with sr.Microphone() as src:\n"
            "    r.adjust_for_ambient_noise(src, duration=0.5)\n"
            "    audio = r.listen(src, timeout=10, phrase_time_limit=30)\n"
            "print(r.recognize_google(audio), end='')\n"
        )
        try:
            result = subprocess.run(
                [sys.executable, "-c", script],
                capture_output=True, text=True, timeout=45,
            )
            if result.returncode != 0:
                return "", result.stderr.strip()
            return result.stdout.strip(), ""
        except Exception as e:
            return "", str(e)

    async def run_in_thread(self, fn):
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, fn)


if __name__ == "__main__":
    app = PackingBuddy()
    app.title = f"Packing Buddy — {trip_name}"
    app.run()
