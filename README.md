# Packing Buddy

A voice-first terminal UI for planning and managing trip packing lists, powered by Claude.

## Features

- **Voice dictation** — press Enter on an empty prompt to dictate instead of type
- **AI packing assistant** — Claude helps build and refine your packing list based on trip details
- **Weather-aware suggestions** — automatically fetches the forecast for your destination and dates (via [Open-Meteo](https://open-meteo.com/), no API key required)
- **Past trip context** — loads previous trip packing lists from your trips directory so the assistant can learn your habits and spot missing items
- **Live editable packing list** — edit the markdown packing list directly in the UI; changes are saved immediately

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- An Anthropic API key

## Setup

```bash
uv sync
cp .env.example .env  # add your ANTHROPIC_API_KEY
```

## Usage

```bash
uv run packing_buddy.py <trip_name> <trips_dir>
```

**Example:**

```bash
uv run packing_buddy.py paris_2026 dir_to/my_trips/
```

This will:
- Save/load the current trip list at `dir_to/my_trips/paris_2026.md`
- Load all other `.md` files in `dir_to/my_trips/` as past trip context

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Enter` (empty input) | Start voice dictation |
| `Enter` (with text) | Send message to assistant |
| `Escape` | Clear the input field |

## How It Works

1. Tell the assistant about your trip — destination, dates, type of trip, bags you're bringing
2. The assistant fetches the weather forecast and suggests appropriate gear
3. It references your past trips to flag items you usually pack
4. Confirm suggestions or ask for changes; the packing list updates in real time
5. Edit the list directly in the right panel at any time


## TODO
- [ ] Fix slowness, context to big? 
  - [ ] Only provide past trips when asked.
  - [ ] Clear context occasionally? 