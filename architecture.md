# Architecture Document - Website Automation Agent

This document explains the architecture, workflow, design decisions, and components of the Website Automation Agent.

## System Overview

The Website Automation Agent is a modular, AI-ready browser automation engine designed to achieve tasks on web pages autonomously. It supports:
1. **Multimodal Visual LLM Reasoning** (via Gemini or OpenAI) using screenshot inputs and annotated overlay boxes.
2. **Rule-Based Heuristic Automation** that operates without LLM keys via direct DOM inspection.

```mermaid
graph TD
    A[main.py CLI Entrypoint] --> B[BrowserController]
    A --> C[Agent Runner]
    C -->|Heuristic Mode| D[HeuristicAgent]
    C -->|LLM Mode| E[LLMAgent]
    D & E --> F[ElementDetector]
    F -->|Analyze DOM & Annotate Screen| B
    E -->|Call LLM with Screenshot| G[Gemini / OpenAI API]
    D & E -->|Execute Coordinates/Keys Actions| B
```

---

## Component Details

### 1. Browser Controller (`browser_controller.py`)
Wraps the Playwright synchronous API. It exposes standard actions as high-level, human-like tools:
- `open_browser()`: Spawns a Chromium browser with standard custom viewports (`1280x800`).
- `navigate_to_url(url)`: Loads the target page and waits for dynamic client-side JS rendering.
- `take_screenshot(path)`: Captures the visible region of the page.
- `click_on_screen(x, y)`: Moves mouse to exact page coordinates and clicks, simulating physical input.
- `send_keys(text)`: Focuses the active field and types input keys with realistic delays.
- `scroll(direction, pixels)`: Scrolls window viewports.
- `double_click(x, y)`: Double-clicks coordinate locations to select text or trigger actions.

### 2. Element Detector (`element_detector.py`)
Scrapes visible interactive elements (`<input>`, `<textarea>`, `<button>`, `<a>`, `<select>`) from the page DOM using an evaluated JavaScript block:
- **Metadata Retrieval**: Gathers bounding rectangles (rect coordinates), labels (matching associated `<label>` tags, parent containers, placeholders, or title/aria attributes), and CSS paths.
- **Visual Overlay Engine**: Utilizes Python's `Pillow` (PIL) library to draw semi-transparent colored bounding boxes and numeric ID badges over screenshot images. This produces annotated visual representations that LLMs can easily reference.

### 3. Agent Runner (`agent.py`)
Hosts the reasoning execution loop.
- **`HeuristicAgent`**: Looks at the detected elements, matches Name/Title, Description, and Submit buttons by labels and text contents, clicks the centers of those elements, fills the inputs, and submits. This requires **no external API keys** and provides 100% reliable execution.
- **`LLMAgent`**: Communicates with `gemini-2.5-flash` or `gpt-4o-mini` via their vision capabilities. At each step, it feeds the annotated screenshot, the list of interactive elements, and previous action history to the LLM. The LLM outputs a structured JSON action block, which is validated and executed.

---

## Agent Workflow Loop

Each step in the automation cycle follows the **Observe-Reason-Act** design pattern:

```mermaid
sequenceDiagram
    participant Agent as Agent Runner
    participant Det as Element Detector
    participant Browser as Browser Controller
    participant LLM as Visual LLM API

    Agent->>Browser: Navigate to URL
    loop Until Task Completed or Max Steps Exceeded
        Agent->>Browser: take_screenshot()
        Browser-->>Agent: Raw PNG
        Agent->>Det: get_interactive_elements()
        Det-->>Agent: Element coordinates, labels, selectors
        Agent->>Det: annotate_screenshot()
        Det-->>Agent: Annotated PNG (with ID boxes)
        
        alt Heuristic Mode
            Agent->>Agent: Heuristically match form elements & resolve targets
        else LLM Mode
            Agent->>LLM: Send annotated screenshot, details, & history
            LLM-->>Agent: Return action JSON (thought, action, target ID, text)
        end
        
        Agent->>Browser: Dispatch action (Click coordinate / Type / Scroll)
        Browser-->>Agent: Action completed (UI updates)
        Note over Agent, Browser: Small delay to let page settle
    end
```

---

## Core Design Decisions

### 1. Viewport-Based Coordinates Click
Rather than clicking HTML selectors directly (which simplifies standard playwright scripts), our agent calculates the **exact center coordinates (`centerX`, `centerY`)** of elements within the viewport and executes click actions directly at those coordinates. This accurately mirrors how humans interact with browsers.

### 2. Pillow Annotation Badges
To maximize the intelligence of the `LLMAgent`, we overlay small colored number boxes over elements in screenshots. This means the LLM does not need to guess coordinate boundaries in raw pixels; it can simply read the labels and decide: *"Type 'Test Bug' into field ID 2."*

### 3. Synchronous Playwright API
The synchronous Playwright interface (`playwright.sync_api`) was chosen to avoid complex async state nesting. Since web automation tasks are sequentially dependent (you must click a field before typing), synchronous execution is cleaner, easier to debug, and maintains clear logging logs.

### 4. Comprehensive Logging & Color Coding
Logging uses standard python log streams with ANSI escape colors. It color-codes debugging lines:
- **Green** for normal browser info logs.
- **Blue** for coordinates click, scrolls, and agent typing details.
- **Yellow** for fallback triggers or warnings.
- **Red** for critical errors or exceptions.
This ensures a professional and easily read console output during live presentations.
