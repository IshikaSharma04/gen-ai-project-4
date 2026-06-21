import logging
from typing import List, Dict, Any
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import Page

logger = logging.getLogger("WebsiteAgent.ElementDetector")

class ElementDetector:
    """
    ElementDetector retrieves interactive elements from the page
    and provides visual annotations on screenshots.
    """

    @staticmethod
    def get_interactive_elements(page: Page) -> List[Dict[str, Any]]:
        """
        Executes JavaScript on the page to identify visible, interactive elements.
        Returns their coordinates, types, labels, and selector paths.
        """
        js_script = """
        () => {
            const elements = [];
            // Query all candidate interactive elements
            const candidates = document.querySelectorAll(
                'input:not([type="hidden"]), textarea, button, select, a, [role="button"], [role="link"], [contenteditable="true"]'
            );

            candidates.forEach((el, index) => {
                const rect = el.getBoundingClientRect();
                // Skip zero-dimension elements (not visible)
                if (rect.width === 0 || rect.height === 0) return;

                // Check if the element is visually displayed on screen (opacity, visibility, display)
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return;

                // Check if element coordinates are within the viewport boundaries
                const inViewport = (
                    rect.bottom >= 0 &&
                    rect.right >= 0 &&
                    rect.top <= (window.innerHeight || document.documentElement.clientHeight) &&
                    rect.left <= (window.innerWidth || document.documentElement.clientWidth)
                );

                // Try to resolve a meaningful label
                let label = "";

                // 1. Associated label tags (for inputs/textarea)
                if (el.id && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT')) {
                    const labelEl = document.querySelector(`label[for="${el.id}"]`);
                    if (labelEl) label = labelEl.innerText.trim();
                }

                // 2. Parent label element
                if (!label && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
                    const parentLabel = el.closest('label');
                    if (parentLabel) label = parentLabel.innerText.trim();
                }

                // 3. Placeholder attribute
                if (!label && el.placeholder) {
                    label = el.placeholder;
                }

                // 4. Aria-label attribute
                if (!label && el.getAttribute('aria-label')) {
                    label = el.getAttribute('aria-label');
                }

                // 5. Inner text (mostly for buttons, links, etc.)
                if (!label && el.innerText) {
                    label = el.innerText.trim();
                }

                // 6. Name, Title, or ID as final fallback
                if (!label) {
                    label = el.getAttribute('title') || el.name || el.id || "";
                }

                // Clean label whitespace
                label = label.replace(/\\s+/g, ' ').trim();
                if (!label) {
                    label = `Unnamed ${el.tagName.toLowerCase()}`;
                }

                // Function to build a unique selector path for any element
                const getUniqueSelector = (element) => {
                    if (element.id) {
                        return `#${CSS.escape(element.id)}`;
                    }
                    if (element.name && (element.tagName === 'INPUT' || element.tagName === 'TEXTAREA' || element.tagName === 'SELECT')) {
                        return `${element.tagName.toLowerCase()}[name="${CSS.escape(element.name)}"]`;
                    }
                    
                    const path = [];
                    let current = element;
                    while (current && current.nodeType === Node.ELEMENT_NODE) {
                        let selector = current.tagName.toLowerCase();
                        if (current.id) {
                            selector += `#${CSS.escape(current.id)}`;
                            path.unshift(selector);
                            break;
                        } else {
                            let index = 1;
                            let sibling = current.previousElementSibling;
                            while (sibling) {
                                if (sibling.tagName === current.tagName) {
                                    index++;
                                }
                                sibling = sibling.previousElementSibling;
                            }
                            selector += `:nth-of-type(${index})`;
                        }
                        path.unshift(selector);
                        current = current.parentNode;
                    }
                    return path.join(' > ');
                };

                const selector = getUniqueSelector(el);

                // Center coordinates in current viewport
                const centerX = rect.left + rect.width / 2;
                const centerY = rect.top + rect.height / 2;

                elements.push({
                    id: elements.length, // Sequential identifier for annotations
                    tagName: el.tagName,
                    type: el.getAttribute('type') || null,
                    label: label,
                    x: rect.left,
                    y: rect.top,
                    width: rect.width,
                    height: rect.height,
                    centerX: centerX,
                    centerY: centerY,
                    selector: selector,
                    inViewport: inViewport,
                    textValue: el.value || el.innerText || ""
                });
            });
            return elements;
        }
        """
        try:
            elements = page.evaluate(js_script)
            logger.info(f"Detected {len(elements)} interactive elements on the page.")
            return elements
        except Exception as e:
            logger.error(f"Failed to extract interactive elements: {e}")
            return []

    @staticmethod
    def annotate_screenshot(image_path: str, elements: List[Dict[str, Any]], output_path: str) -> None:
        """
        Draws bounding boxes and ID overlays on the screenshot to assist LLM decision-making.
        Only draws elements that are inside the viewport.
        """
        visible_elements = [el for el in elements if el.get("inViewport", True)]
        logger.info(f"Annotating screenshot with bounding boxes for {len(visible_elements)} visible elements...")
        try:
            with Image.open(image_path) as img:
                # Convert to RGBA for transparent overlay boxes
                overlay = Image.new("RGBA", img.size, (255, 255, 255, 0))
                draw = ImageDraw.Draw(overlay)

                # Set colors based on element types for readability
                # Red for inputs, blue for buttons/links, green for others
                for el in visible_elements:
                    x, y, w, h = el["x"], el["y"], el["width"], el["height"]
                    tag = el["tagName"]
                    
                    if tag in ["INPUT", "TEXTAREA"]:
                        box_color = (255, 0, 0, 60) # Translucent red fill
                        border_color = (255, 0, 0, 255)
                    elif tag in ["BUTTON", "A"] or el.get("type") == "button":
                        box_color = (0, 0, 255, 60) # Translucent blue fill
                        border_color = (0, 0, 255, 255)
                    else:
                        box_color = (0, 128, 0, 60) # Translucent green fill
                        border_color = (0, 128, 0, 255)

                    # Draw rectangle fill and border
                    draw.rectangle([x, y, x + w, y + h], fill=box_color, outline=border_color, width=2)

                    # Draw a solid small box for the label tag
                    font_size = 12
                    tag_text = f" {el['id']} "
                    
                    # Estimate tag background size
                    text_w = len(tag_text) * (font_size - 4)
                    text_h = font_size + 4
                    
                    # Make sure the tag background doesn't draw off-screen
                    tag_x1 = max(0, x)
                    tag_y1 = max(0, y - text_h)
                    tag_x2 = tag_x1 + text_w + 4
                    tag_y2 = tag_y1 + text_h

                    draw.rectangle([tag_x1, tag_y1, tag_x2, tag_y2], fill=border_color)
                    
                    # Draw text ID in white
                    # Use default font if custom font load fails
                    try:
                        draw.text((tag_x1 + 2, tag_y1), tag_text, fill=(255, 255, 255, 255))
                    except Exception:
                        draw.text((tag_x1 + 2, tag_y1), tag_text, fill="white")

                # Composite drawing back onto original image and convert to RGB
                final_img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
                final_img.save(output_path, "PNG")
                logger.info(f"Annotated screenshot saved to: {output_path}")

        except Exception as e:
            logger.error(f"Failed to annotate screenshot: {e}")
