import argparse
import sys
import logging
import time
from browser_controller import BrowserController
from agent import HeuristicAgent, LLMAgent
import config

# Color terminal formatting helpers
class ColorFormatter(logging.Formatter):
    """Custom logging formatter that adds colors based on log level."""
    BLUE = "\033[94m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    BOLD = "\033[1m"

    FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

    def format(self, record):
        log_fmt = self.FORMAT
        if record.levelno == logging.DEBUG:
            log_fmt = self.BLUE + self.FORMAT + self.RESET
        elif record.levelno == logging.INFO:
            log_fmt = self.GREEN + self.FORMAT + self.RESET
        elif record.levelno == logging.WARNING:
            log_fmt = self.YELLOW + self.FORMAT + self.RESET
        elif record.levelno in [logging.ERROR, logging.CRITICAL]:
            log_fmt = self.RED + self.BOLD + self.FORMAT + self.RESET
        
        formatter = logging.Formatter(log_fmt, datefmt="%Y-%m-%d %H:%M:%S")
        return formatter.format(record)


def setup_logging(log_level_str: str) -> None:
    """Configures the root logging stream."""
    log_level = getattr(logging, log_level_str.upper(), logging.INFO)
    
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(ColorFormatter())
    
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(handler)


def main() -> None:
    # 1. Parse command line arguments
    parser = argparse.ArgumentParser(
        description="Website Automation Agent - An autonomous browser automation bot.",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "-m", "--mode",
        choices=["llm", "heuristic", "auto"],
        default="auto",
        help="Decision-making mode: 'llm' (requires API keys), 'heuristic' (rule-based coordination), or 'auto' (llm if keys exist, else heuristic)."
    )
    
    parser.add_argument(
        "-p", "--provider",
        choices=["gemini", "openai"],
        default="gemini",
        help="LLM provider to use if running in LLM mode (default: gemini)."
    )
    
    parser.add_argument(
        "-u", "--url",
        default=config.DEFAULT_TARGET_URL,
        help=f"Target URL to automate (default: {config.DEFAULT_TARGET_URL})."
    )
    
    parser.add_argument(
        "-t", "--task",
        default="Navigate to the URL, fill in the Name and Description fields, and click Submit to complete the form.",
        help="Goal description to hand to the agent."
    )
    
    parser.add_argument(
        "--headless",
        choices=["true", "false"],
        help="Override HEADLESS setting (true/false) from environment."
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Override logging verbosity."
    )

    args = parser.parse_args()

    # 2. Setup Logging
    log_level_val = args.log_level or config.LOG_LEVEL
    setup_logging(log_level_val)
    logger = logging.getLogger("WebsiteAgent.Main")

    logger.info("==========================================")
    logger.info("       WEBSITE AUTOMATION AGENT RUN       ")
    logger.info("==========================================")

    # 3. Handle Configuration Overrides
    if args.headless is not None:
        config.HEADLESS = args.headless.lower() == "true"
        logger.info(f"Overriding Headless Mode: {config.HEADLESS}")
    
    logger.info(f"Browser Headless: {config.HEADLESS}")
    logger.info(f"Target URL: {args.url}")
    logger.info(f"Task: {args.task}")

    # 4. Resolve Execution Mode
    mode = args.mode
    if mode == "auto":
        # Check if keys are set
        has_gemini = bool(config.GEMINI_API_KEY)
        has_openai = bool(config.OPENAI_API_KEY)
        
        if (args.provider == "gemini" and has_gemini) or (args.provider == "openai" and has_openai):
            mode = "llm"
        elif has_gemini or has_openai:
            # Swap provider to what's available
            if has_gemini:
                args.provider = "gemini"
            else:
                args.provider = "openai"
            mode = "llm"
        else:
            logger.info("No API keys found in environment. Automatically selecting Heuristic Mode.")
            mode = "heuristic"

    # 5. Initialize browser and agent
    browser = BrowserController()
    agent = None

    if mode == "llm":
        logger.info(f"Initializing LLM Agent (provider: {args.provider})...")
        try:
            agent = LLMAgent(browser, model_provider=args.provider)
        except Exception as e:
            logger.error(f"Failed to initialize LLM agent: {e}")
            logger.info("Falling back to Heuristic Mode due to initialization failure.")
            mode = "heuristic"

    if mode == "heuristic":
        logger.info("Initializing Heuristic Agent...")
        agent = HeuristicAgent(browser)

    # 6. Execute Agent Loop
    start_time = time.time()
    success = False
    try:
        success = agent.run(args.task, args.url)
    except KeyboardInterrupt:
        logger.warning("\nExecution interrupted by user.")
    except Exception as e:
        logger.critical(f"Unhandled agent error: {e}", exc_info=True)
    finally:
        # Guarantee browser cleanup
        browser.close_browser()
        elapsed = time.time() - start_time
        logger.info("==========================================")
        logger.info(f"Execution finished in {elapsed:.2f} seconds.")
        logger.info(f"Outcome: {'SUCCESS ✅' if success else 'FAILURE ❌'}")
        logger.info("==========================================")

    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
