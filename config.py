import os
from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

# API Keys (Optional, fallback to heuristic mode if not provided)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Browser Settings
# Default to headed mode (HEADLESS=False) for live demos during vivas
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

# Timeout for navigation and page events (in milliseconds)
DEFAULT_TIMEOUT = int(os.getenv("DEFAULT_TIMEOUT", "30000"))

# Log settings
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Default Target URL forshadcn/ui form
DEFAULT_TARGET_URL = "https://ui.shadcn.com/docs/forms/react-hook-form"
