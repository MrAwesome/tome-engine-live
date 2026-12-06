/**
 * Allow-list sanitizer for rendered talent descriptions.
 *
 * Descriptions arrive as HTML from either a preset bundle or the talent API.
 * The API promises sanitized HTML, but the builder still sanitizes before
 * `dangerouslySetInnerHTML`. Only paragraph/list/table text markup survives;
 * `class` tokens used by the renderer's talent-point spans are kept, and a
 * `style` attribute is reduced to a safe `color` so engine colour markup still
 * shows. Links, images, scripts, event handlers, and every other attribute are
 * dropped.
 */

const ALLOWED_TAGS = new Set([
  "p",
  "span",
  "acronym",
  "br",
  "strong",
  "b",
  "em",
  "i",
  "u",
  "ul",
  "ol",
  "li",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
  "hr",
]);

const DROP_TAGS = new Set([
  "script",
  "style",
  "template",
  "iframe",
  "object",
  "embed",
  "link",
  "meta",
  "base",
  "img",
  "svg",
  "video",
  "audio",
]);

const POINT_CLASS = /^(?:talent-points|talent-point|talent-point-[1-5])$/;

const COLOR_VALUE =
  /^(?:#[0-9a-f]{3,8}|(?:rgb|rgba|hsl|hsla)\([0-9.,%\s/+-]+\)|[a-zA-Z]{3,24})$/;

function safeColor(style: string): string | null {
  for (const declaration of style.split(";")) {
    const separator = declaration.indexOf(":");
    if (separator < 0) continue;

    const property = declaration.slice(0, separator).trim().toLowerCase();
    if (property !== "color") continue;

    const value = declaration.slice(separator + 1).trim();
    if (COLOR_VALUE.test(value)) return value;
  }

  return null;
}

function unwrap(element: Element): void {
  const parent = element.parentNode;
  if (!parent) {
    element.remove();
    return;
  }

  while (element.firstChild) {
    parent.insertBefore(element.firstChild, element);
  }
  parent.removeChild(element);
}

function sanitizeAttributes(element: Element): void {
  const tag = element.tagName.toLowerCase();
  const classes = (element.getAttribute("class") ?? "")
    .split(/\s+/)
    .filter((token) => POINT_CLASS.test(token));
  const pointGroup = tag === "acronym" && classes.includes("talent-points");

  if (classes.length > 0) {
    element.setAttribute("class", classes.join(" "));
  } else {
    element.removeAttribute("class");
  }

  for (const attribute of Array.from(element.attributes)) {
    if (attribute.name === "class") continue;

    if (attribute.name === "style") {
      const color = safeColor(attribute.value);
      if (color) {
        element.setAttribute("style", `color: ${color}`);
      } else {
        element.removeAttribute("style");
      }
      continue;
    }

    // The renderer puts the advanced-display tooltip on the point group.
    // Keep it as plain text; every other attribute is dropped.
    if (attribute.name === "title" && pointGroup) continue;

    element.removeAttribute(attribute.name);
  }
}

/** Return HTML safe to place in the detail panel. */
export function sanitizeTalentDescription(html: string): string {
  if (!html) return "";

  const document = new DOMParser().parseFromString(html, "text/html");
  const body = document.body;
  if (!body) return "";

  for (const element of Array.from(body.querySelectorAll<HTMLElement>("*"))) {
    const tag = element.tagName.toLowerCase();

    if (DROP_TAGS.has(tag)) {
      element.remove();
      continue;
    }

    if (!ALLOWED_TAGS.has(tag)) {
      unwrap(element);
      continue;
    }

    sanitizeAttributes(element);
  }

  return body.innerHTML;
}

/** Point variants present in rendered description HTML, in numeric order. */
export function talentPointVariants(html: string): number[] {
  const found = new Set<number>();

  for (const match of html.matchAll(/talent-point-([1-5])\b/g)) {
    found.add(Number(match[1]));
  }

  return Array.from(found).sort((a, b) => a - b);
}
