import os
import time
import json
import base64
import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from PIL import Image

from browser_controller import BrowserController
from element_detector import ElementDetector
import config

logger = logging.getLogger("WebsiteAgent.Agent")

class BaseAgent(ABC):
    """Abstract base class for Website Automation Agents."""
    def __init__(self, browser: BrowserController) -> None:
        self.browser = browser

    @abstractmethod
    def run(self, task: str, url: str) -> bool:
        """Executes the agent loop to achieve the given task on the specified URL."""
        pass


class HeuristicAgent(BaseAgent):
    """
    HeuristicAgent uses DOM parsing and label heuristics to automatically
    locate, fill, and submit forms. This requires no LLM API keys, serving
    as an extremely reliable fallback.
    """
    def _interact_with_element(self, selector: str, action_type: str, text_value: str = None) -> bool:
        """Scrolls element into view, re-scrapes elements to get updated coordinates, and executes the action."""
        logger.info(f"Interacting with selector: '{selector}' (Action: {action_type})")
        
        # 1. Scroll into view
        self.browser.scroll_to_selector(selector)
        time.sleep(0.5)
        
        # 2. Re-scrape elements to get accurate coordinates relative to the current viewport
        elements = ElementDetector.get_interactive_elements(self.browser.page)
        
        # 3. Find element by selector
        target = next((el for el in elements if el["selector"] == selector), None)
        if not target:
            # Fallback check for partial selector matches
            target = next((el for el in elements if selector in el["selector"] or el["selector"] in selector), None)
            
        if not target:
            logger.error(f"Could not find element with selector '{selector}' after scrolling.")
            return False
            
        cx, cy = target["centerX"], target["centerY"]
        logger.info(f"Target found at viewport coordinates: ({cx}, {cy})")
        
        # 4. Perform action
        if action_type == "click":
            self.browser.click_on_screen(cx, cy)
        elif action_type == "double_click":
            self.browser.double_click(cx, cy)
        elif action_type == "type":
            self.browser.click_on_screen(cx, cy)
            self.browser.double_click(cx, cy)
            self.browser.send_keys(text_value)
        return True

    def run(self, task: str, url: str) -> bool:
        logger.info("Initializing Heuristic Agent...")
        
        if not self.browser.is_open:
            self.browser.open_browser()
            
        self.browser.navigate_to_url(url)
        
        # Take initial screenshot of loaded page
        screenshot_path = "heuristic_loaded.png"
        self.browser.take_screenshot(screenshot_path)
        
        # Identify interactive elements on page
        elements = ElementDetector.get_interactive_elements(self.browser.page)
        ElementDetector.annotate_screenshot(screenshot_path, elements, "heuristic_annotated.png")
        
        # We need to fill the Name (Bug Title) and Description fields, then submit
        name_el = None
        desc_el = None
        submit_el = None
        
        for el in elements:
            label = el["label"].lower()
            tag = el["tagName"].lower()
            
            # Match name/title
            if ("title" in label or "name" in label or "username" in label) and tag == "input":
                if not name_el:
                    name_el = el
                    logger.info(f"Matched Name/Title element: ID {el['id']}, Label: '{el['label']}'")
            # Match description
            elif "description" in label and tag in ["textarea", "input"]:
                if not desc_el:
                    desc_el = el
                    logger.info(f"Matched Description element: ID {el['id']}, Label: '{el['label']}'")
            # Match submit button
            elif ("submit" in label or "send" in label) and tag == "button":
                if not submit_el:
                    submit_el = el
                    logger.info(f"Matched Submit button: ID {el['id']}, Label: '{el['label']}'")

        # Fallback selectors if label matching fails
        if not name_el:
            for el in elements:
                # Match standard ID tags commonly associated with title/username/name
                if el["tagName"].lower() == "input" and any(x in el["selector"].lower() for x in ["title", "name", "user"]):
                    name_el = el
                    logger.info(f"Fallback matched Name/Title element by selector: ID {el['id']}")
                    break
        
        if not desc_el:
            for el in elements:
                if el["tagName"].lower() == "textarea" or "desc" in el["selector"].lower():
                    desc_el = el
                    logger.info(f"Fallback matched Description element by selector/tag: ID {el['id']}")
                    break
                    
        if not submit_el:
            for el in elements:
                if el["tagName"].lower() == "button" and any(x in el["selector"].lower() for x in ["submit", "btn-primary"]):
                    submit_el = el
                    logger.info(f"Fallback matched Submit button by selector: ID {el['id']}")
                    break

        # Action Phase
        try:
            # 1. Fill Name/Title
            if name_el:
                self._interact_with_element(name_el["selector"], "type", "Bug Title - Agent Test")
                self.browser.take_screenshot("heuristic_name_filled.png")
            else:
                logger.error("Could not find the Name/Title field.")

            # 2. Fill Description
            if desc_el:
                self._interact_with_element(desc_el["selector"], "type", "This description was auto-filled by the Heuristic Agent using visual coordinate control and input selectors.")
                self.browser.take_screenshot("heuristic_desc_filled.png")
            else:
                logger.error("Could not find the Description field.")

            # 3. Submit Form
            if submit_el:
                self._interact_with_element(submit_el["selector"], "click")
                time.sleep(2) # Allow redirect/action to occur
                self.browser.take_screenshot("heuristic_submitted.png")
                logger.info("Heuristic execution successfully completed!")
                return True
            else:
                logger.warning("Could not find Submit button. Attempting to press enter to submit...")
                self.browser.page.keyboard.press("Enter")
                time.sleep(2)
                self.browser.take_screenshot("heuristic_submitted.png")
                return True

        except Exception as e:
            logger.error(f"Heuristic agent encountered an error: {e}")
            return False


class LLMAgent(BaseAgent):
    """
    LLMAgent coordinates with Gemini or OpenAI models.
    It takes screenshot inputs, reads the list of interactive elements,
    and runs a self-correction reasoning loop.
    """
    def __init__(self, browser: BrowserController, model_provider: str = "gemini") -> None:
        super().__init__(browser)
        self.provider = model_provider.lower()
        self._init_api_clients()

    def _init_api_clients(self) -> None:
        """Initializes the respective LLM clients."""
        if self.provider == "gemini":
            if not config.GEMINI_API_KEY:
                raise ValueError("GEMINI_API_KEY is not set in environment.")
            from google import genai
            self.gemini_client = genai.Client(api_key=config.GEMINI_API_KEY)
            # Default model for vision tasks
            self.model_name = "gemini-2.5-flash"
        elif self.provider == "openai":
            if not config.OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY is not set in environment.")
            from openai import OpenAI
            self.openai_client = OpenAI(api_key=config.OPENAI_API_KEY)
            self.model_name = "gpt-4o-mini"
        else:
            raise ValueError(f"Unsupported model provider: {self.provider}")

    def _call_llm(self, prompt: str, image_path: str) -> str:
        """Sends the prompt and image to the selected LLM provider and returns the raw response."""
        if self.provider == "gemini":
            img = Image.open(image_path)
            response = self.gemini_client.models.generate_content(
                model=self.model_name,
                contents=[img, prompt]
            )
            return response.text or ""
        
        elif self.provider == "openai":
            # Encode local image to base64
            with open(image_path, "rb") as image_file:
                encoded_image = base64.b64encode(image_file.read()).decode("utf-8")

            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{encoded_image}"
                            }
                        }
                    ]
                }
            ]
            response = self.openai_client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                max_tokens=1000,
                response_format={"type": "json_object"}
            )
            return response.choices[0].message.content or ""
        
        return ""

    def run(self, task: str, url: str) -> bool:
        logger.info(f"Starting LLM Agent Loop (Provider: {self.provider}) for task: '{task}'")
        
        if not self.browser.is_open:
            self.browser.open_browser()
            
        self.browser.navigate_to_url(url)

        max_steps = 10
        history: List[str] = []

        system_prompt = """
You are an intelligent Website Automation Agent. Your task is to achieve the user's objective on the web page.
You are provided with:
1. A screenshot of the web page where visible, interactive elements are outlined with numbered bounding boxes (IDs starting from 0).
2. A textual list of those matching interactive elements including their tags and labels.
3. The conversation history showing what you did in previous steps.

Your response MUST be a valid JSON object ONLY. Do NOT enclose it in Markdown blocks unless they are standard ```json ... ``` tags.
Your JSON must strictly match this schema:
{
  "thought": "A detailed explanation of what you see, what the next action is, and why.",
  "action": "click" | "type" | "double_click" | "scroll" | "navigate" | "finish",
  "id": number (required for click, type, double_click),
  "text": "text to type" (required for type),
  "url": "url to navigate" (required for navigate),
  "direction": "up" | "down" | "left" | "right" (required for scroll),
  "pixels": number (optional for scroll, default 400)
}

Instructions:
- To fill in text inputs, first select the element by ID, choose action "type", and provide the "text". (The engine will automatically click it and type).
- If there is default text in the box, the engine will click and write.
- To click buttons, links, or checkboxes, use "action": "click" with the corresponding element ID.
- If you cannot find the elements or need to reveal more of the page, use "scroll".
- When you are certain you have completed the task (e.g. submitted the form and see success or page reaction), use "action": "finish" and describe what you accomplished.
"""

        for step in range(1, max_steps + 1):
            logger.info(f"--- Step {step}/{max_steps} ---")
            
            # 1. Capture and extract
            screenshot_raw = f"step_{step}_raw.png"
            screenshot_annotated = f"step_{step}_annotated.png"
            self.browser.take_screenshot(screenshot_raw)
            
            elements = ElementDetector.get_interactive_elements(self.browser.page)
            ElementDetector.annotate_screenshot(screenshot_raw, elements, screenshot_annotated)
            
            # Format elements string
            elements_desc = ""
            for el in elements:
                elements_desc += f"- ID {el['id']}: {el['tagName']} (label: '{el['label']}') [selector: '{el['selector']}', current_value: '{el['textValue'][:40]}']\n"

            # 2. Build prompt
            prompt = f"{system_prompt}\n\n"
            prompt += f"USER OBJECTIVE: {task}\n"
            prompt += f"CURRENT URL: {self.browser.page.url}\n\n"
            
            prompt += "PREVIOUS ACTION HISTORY:\n"
            if not history:
                prompt += "- No actions taken yet. This is the starting screen.\n"
            else:
                for h in history:
                    prompt += f"- {h}\n"
            
            prompt += f"\nDETECTED INTERACTIVE ELEMENTS IN VIEWPORT:\n{elements_desc}\n"
            prompt += "Analyze the screenshot and elements list. Respond with your next action in the specified JSON format."

            # 3. Call LLM
            logger.info("Querying LLM agent for next action...")
            try:
                response_text = self._call_llm(prompt, screenshot_annotated)
                logger.debug(f"LLM Response: {response_text}")
                
                # Parse JSON
                action_data = self._parse_json(response_text)
            except Exception as e:
                logger.error(f"Failed to get/parse LLM decision: {e}")
                # Log history and try heuristic fallback or stop
                history.append(f"Error on step {step}: Failed to communicate with LLM or parse JSON.")
                time.sleep(2)
                continue

            thought = action_data.get("thought", "")
            action = action_data.get("action", "").lower()
            logger.info(f"Thought: {thought}")
            logger.info(f"Decided Action: {action.upper()}")

            # 4. Dispatch action
            try:
                if action == "finish":
                    msg = action_data.get("message", "Task successfully completed.")
                    logger.info(f"Agent reports completion: {msg}")
                    history.append(f"Step {step} - FINISH: {msg}")
                    return True
                
                elif action == "navigate":
                    target_url = action_data.get("url", "")
                    if not target_url:
                        raise ValueError("Action 'navigate' requires a 'url' key.")
                    logger.info(f"Executing: Navigate to {target_url}")
                    self.browser.navigate_to_url(target_url)
                    history.append(f"Step {step} - NAVIGATE: {target_url}")
                    
                elif action in ["click", "type", "double_click"]:
                    el_id = action_data.get("id")
                    if el_id is None:
                        raise ValueError(f"Action '{action}' requires an element 'id'.")
                    
                    # Find element in list
                    target_el = next((el for el in elements if el["id"] == int(el_id)), None)
                    if not target_el:
                        raise ValueError(f"Element ID {el_id} is not visible or was not detected.")
                        
                    cx, cy = target_el["centerX"], target_el["centerY"]
                    
                    if action == "click":
                        logger.info(f"Executing: Click element {el_id} ('{target_el['label']}') at ({cx}, {cy})")
                        self.browser.click_on_screen(cx, cy)
                        history.append(f"Step {step} - CLICK element {el_id} ('{target_el['label']}')")
                        
                    elif action == "double_click":
                        logger.info(f"Executing: Double click element {el_id} ('{target_el['label']}') at ({cx}, {cy})")
                        self.browser.double_click(cx, cy)
                        history.append(f"Step {step} - DOUBLE_CLICK element {el_id} ('{target_el['label']}')")
                        
                    elif action == "type":
                        text_val = action_data.get("text", "")
                        logger.info(f"Executing: Type '{text_val}' into element {el_id} ('{target_el['label']}')")
                        # Click to focus first, then send keys
                        self.browser.click_on_screen(cx, cy)
                        self.browser.double_click(cx, cy) # Clear existing text
                        self.browser.send_keys(text_val)
                        history.append(f"Step {step} - TYPED '{text_val}' into element {el_id} ('{target_el['label']}')")

                elif action == "scroll":
                    direction = action_data.get("direction", "down")
                    pixels = action_data.get("pixels", 400)
                    logger.info(f"Executing: Scroll {direction} by {pixels}px")
                    self.browser.scroll(direction, pixels)
                    history.append(f"Step {step} - SCROLL {direction} {pixels}px")

                else:
                    logger.warning(f"Unknown action decided: '{action}'")
                    history.append(f"Step {step} - UNKNOWN ACTION: '{action}'")
                    
            except Exception as e:
                logger.error(f"Action execution error on step {step}: {e}")
                history.append(f"Step {step} - FAILED action '{action}': {e}")
            
            # Small delay between steps to let page settle
            time.sleep(1.5)

        logger.warning(f"Reached maximum steps ({max_steps}) without agent reporting completion.")
        return False

    def _parse_json(self, text: str) -> Dict[str, Any]:
        """Cleans and parses a JSON response from the LLM."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return json.loads(text)
