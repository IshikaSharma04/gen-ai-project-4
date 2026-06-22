# Website Automation Agent

An intelligent, autonomous website automation agent built in Python using Playwright. This agent can navigate to web pages, scan the DOM, generate visual coordinates, and interact with interactive elements (clicking, scrolling, typing, double-clicking) either through visual LLM reasoning (Gemini/OpenAI) or smart rule-based heuristics.

---

## Features

- **Standard Toolset Integration**: Fully implements all requested agent actions:
  - `open_browser`: Launches headed or headless Chromium contexts.
  - `navigate_to_url`: Directs browser navigation to target URLs.
  - `take_screenshot`: Captures current screen states.
  - `click_on_screen(x, y)`: Simulates coordinate-based mouse clicks.
  - `send_keys`: Types keys with human-like delays into focused inputs.
  - `scroll`: Scrolls the viewport up, down, left, or right.
  - `double_click(x, y)`: Performs coordinate double-clicks to select text/reset fields.
- **Smart Element Detection**: Evaluates JavaScript in the DOM to list all interactive tags (`<input>`, `<textarea>`, `<button>`, `<select>`, `<a>`) along with their labels, current values, CSS selectors, and exact center coordinates.
- **Visual Bounding Overlays**: Automatically annotates screenshot images with semi-transparent boxes and numeric ID badges using Python `Pillow`.
- **Dual Execution Modes**:
  1. **Heuristic Agent Mode (Zero API-Key Fallback)**: Uses DOM path heuristics and label matching to automatically locate, scroll into view, recalculate viewport coordinates, and execute form-filling/submission. **Perfect for viva demonstrations without active API keys!**
  2. **LLM Agent Mode (AI-Driven)**: Connects to Gemini (`gemini-2.5-flash`) or OpenAI (`gpt-4o-mini`) to execute an autonomous reasoning-action loop. Reads the annotated screenshot and decides steps step-by-step.
- **Color-Coded Logging**: Rich stdout logs with customized level formatting (blue for clicks/types, green for loading/success, red for errors).

---

## Project Structure

- `main.py`: CLI entrypoint. Handles configuration, logging setup, and initiates the runner.
- `app.py`: **Web frontend** — Flask server exposing a control panel UI at `http://localhost:5000`.
- `browser_controller.py`: Playwright wrapper implementing core coordinate, keyboard, and scroll tools.
- `element_detector.py`: Evaluates elements, calculates bounding rects, and draws image annotations.
- `agent.py`: Houses both the `HeuristicAgent` and `LLMAgent` execution logic.
- `config.py`: Resolves environment variables from the `.env` file with default fallbacks.
- `templates/index.html`: The web frontend HTML/CSS/JS control panel.
- `requirements.txt`: Python package requirements.
- `architecture.md`: Explains architecture components, workflows, and key design decisions.

---

## Setup & Installation

### 1. Pre-requisites
Ensure you have Python 3.10+ and `pip` installed.

### 2. Create Virtual Environment
Create and activate a virtual environment to avoid polluting your global libraries:
```bash
python3 -m venv .venv
source .venv/bin/activate  # On macOS/Linux
# .venv\Scripts\activate  # On Windows
```

### 3. Install Dependencies
Install Python libraries and the Playwright browser dependencies:
```bash
pip install -r requirements.txt
playwright install chromium
```

---

## Configuration

Duplicate `.env.example` to `.env` and fill out optional values:
```bash
cp .env.example .env
```

Open `.env` in a text editor to configure:
- `GEMINI_API_KEY`: Set your Google Gemini API Key (only required for LLM mode with Gemini).
- `OPENAI_API_KEY`: Set your OpenAI API Key (only required for LLM mode with OpenAI).
- `HEADLESS`: Set to `false` (default) to watch the browser launch and fill the form in real time during vivas.
- `DEFAULT_TIMEOUT`: Timeout in milliseconds (default: `30000`).

---

## How to Run

Run the agent from your terminal inside the virtual environment:

### A. Heuristic Mode (Recommended for Viva Demo - No Keys Required)
Automatically fills out the shadcn react-hook-form name and description fields and submits it:
```bash
python main.py --mode heuristic --headless false
```
*You will see the browser window launch, navigate to the React Hook Form page, scroll down, fill "Bug Title", scroll and fill "Description", and click "Submit".*

### B. LLM-driven Mode (Requires API Key in `.env`)
Uses Gemini or OpenAI multimodal vision to dynamically solve the page layout:
```bash
# Using Gemini (default provider)
python main.py --mode llm --provider gemini --headless false

# Using OpenAI
python main.py --mode llm --provider openai --headless false
```

### C. Customized Task Run
You can direct the agent to navigate to other pages or perform other goals:
```bash
python main.py --mode heuristic --url "https://example.com" --task "Click on the more info link"
```

---

## 🌐 Web Frontend (Recommended for Evaluators)

A beautiful interactive control panel lets you configure and run the agent entirely through a web browser — no terminal flags needed.

### Launch the Web Server
```bash
source .venv/bin/activate      # activate virtual env
python app.py                  # starts on http://localhost:5000
```

Open **http://localhost:5000** in your browser. You will see:

| Feature | Description |
|---------|-------------|
| **Mode selector** | Toggle between Auto / Heuristic / LLM modes |
| **Provider selector** | Choose Gemini or OpenAI for LLM mode |
| **Target URL** | Pre-filled with the shadcn React Hook Form demo |
| **Task description** | Customise what the agent should do |
| **Browser mode** | Visible (watch it live!) or Headless |
| **API Keys** | Enter keys inline — no `.env` editing required |
| **Live log stream** | Real-time colour-coded logs appear as the agent runs |
| **Screenshot gallery** | Click any screenshot produced during the run to enlarge it |

---

## Logging & Visual Artifacts

Every run produces progress screenshots:
- `heuristic_loaded.png`: The initial loaded page state.
- `heuristic_annotated.png`: Bounding overlay boxes highlighting all detected interactive elements.
- `heuristic_name_filled.png`: Page screenshot after coordinate typing the title field.
- `heuristic_desc_filled.png`: Page screenshot after coordinate typing the description text area.
- `heuristic_submitted.png`: The final state showing the submitted page response.
