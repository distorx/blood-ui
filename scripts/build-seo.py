#!/usr/bin/env python3
"""Write crawlable SEO/AEO files from web/seo.json.

Updates web/index.html head tags, JSON-LD, and the answer article.
Writes one index.html per docs route, web/route-meta.js, web/llms.txt,
and web/robots.txt. Edit web/seo.json, then run this script.
"""

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SEO_PATH = WEB / "seo.json"
INDEX_PATH = WEB / "index.html"

BOTS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "ClaudeBot",
    "Google-Extended",
    "Applebot-Extended",
    "Bingbot",
)


def esc(value):
    return html.escape(value, quote=True)


def load():
    data = json.loads(SEO_PATH.read_text(encoding="utf-8"))
    routes = data["routes"]
    codes = [route["code"] for route in routes]
    paths = [route["path"] for route in routes]
    if len(codes) != len(set(codes)):
        raise SystemExit("duplicate route code in web/seo.json")
    if len(paths) != len(set(paths)):
        raise SystemExit("duplicate route path in web/seo.json")
    if not any(route["path"] == "/" for route in routes):
        raise SystemExit("web/seo.json is missing the home route")
    for route in routes:
        if len(route["title"]) > 70:
            raise SystemExit(f"title too long ({len(route['title'])}): {route['path']}")
        if len(route["description"]) > 170:
            raise SystemExit(f"description too long ({len(route['description'])}): {route['path']}")
    return data


def replace_text(document, element_id, text):
    pattern = rf'(<(?:title) id="{element_id}">)(.*?)(</title>)'
    updated, count = re.subn(pattern, lambda match: match.group(1) + esc(text) + match.group(3), document, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"missing text element #{element_id}")
    return updated


def replace_attr(document, element_id, attr, value):
    pattern = rf'<[^>]*id="{element_id}"[^>]*>'
    match = re.search(pattern, document)
    if not match:
        raise SystemExit(f"missing #{element_id}")
    tag = match.group(0)
    attr_pattern = rf'({attr}=")[^"]*(")'
    if not re.search(attr_pattern, tag):
        raise SystemExit(f"missing {attr} on #{element_id}")
    new_tag = re.sub(attr_pattern, lambda found: found.group(1) + esc(value) + found.group(2), tag, count=1)
    return document[: match.start()] + new_tag + document[match.end() :]


def replace_block(document, pattern, replacement):
    updated, count = re.subn(pattern, lambda match: match.group(1) + replacement + match.group(3), document, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"missing block {pattern}")
    return updated


def apply_head(document, data, route):
    document = replace_text(document, "page-title", route["title"])
    document = replace_attr(document, "page-description", "content", route["description"])
    document = replace_attr(document, "page-keywords", "content", data["keywords"])
    document = replace_attr(document, "page-canonical", "href", route["path"])
    document = replace_attr(document, "og-title", "content", route["title"])
    document = replace_attr(document, "og-description", "content", route["description"])
    document = replace_attr(document, "og-url", "content", route["path"])
    document = replace_attr(document, "tw-title", "content", route["title"])
    document = replace_attr(document, "tw-description", "content", route["description"])
    return document


def software_app(data):
    return {
        "@type": "SoftwareApplication",
        "name": data["name"],
        "applicationCategory": "DeveloperApplication",
        "operatingSystem": "Cross-platform",
        "isAccessibleForFree": True,
        "license": data["license"],
        "codeRepository": data["repo"],
        "keywords": data["keywords"],
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "author": {"@type": "Person", "name": data["author"]["name"], "url": data["author"]["url"]},
        "description": data["lead"],
    }


def crumbs(route):
    items = [
        {"@type": "ListItem", "position": 1, "name": "BloodUI", "item": "/"},
    ]
    if route["kind"] != "home":
        items.append({"@type": "ListItem", "position": 2, "name": "Docs", "item": "/docs"})
    if route["kind"] == "component":
        items.append({"@type": "ListItem", "position": 3, "name": route["h1"], "item": route["path"]})
    elif route["kind"] == "tokens":
        items.append({"@type": "ListItem", "position": 3, "name": "Design system", "item": "/docs/design-system/theme"})
        items.append({"@type": "ListItem", "position": 4, "name": route["h1"], "item": route["path"]})
    return {"@type": "BreadcrumbList", "itemListElement": items}


def home_graph(data):
    components = [route for route in data["routes"] if route["kind"] == "component"]
    catalog = components + data["catalog_only"]
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": data["name"],
                "description": data["lead"],
                "inLanguage": "en",
            },
            software_app(data),
            {
                "@type": "ItemList",
                "name": "BloodUI components",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": index,
                        "name": item["h1"],
                        "description": item["summary"],
                        "url": item_href(item),
                    }
                    for index, item in enumerate(catalog, start=1)
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": faq["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": faq["answer"]},
                    }
                    for faq in data["faqs"]
                ],
            },
        ],
    }


def page_graph(data, route):
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "name": route["title"],
                "description": route["description"],
                "inLanguage": "en",
                "isPartOf": {"@type": "WebSite", "name": data["name"]},
                "about": software_app(data),
            },
            crumbs(route),
        ],
    }


def json_ld(data, route):
    graph = home_graph(data) if route["kind"] == "home" else page_graph(data, route)
    return "\n" + json.dumps(graph, indent=2, ensure_ascii=False) + "\n"


def item_href(item):
    if "path" in item:
        return item["path"]
    return item["registry"]


def link_list(items):
    lines = []
    for item in items:
        href = item_href(item)
        lines.append(f'<li><a href="{esc(href)}">{esc(item["h1"])}</a> — {esc(item["summary"])}</li>')
    return "<ul>\n" + "\n".join(lines) + "\n</ul>"


def home_about(data):
    components = [route for route in data["routes"] if route["kind"] == "component"]
    tokens = [route for route in data["routes"] if route["kind"] == "tokens"]
    catalog = components + data["catalog_only"]
    faqs = "\n".join(
        f"<h3>{esc(faq['question'])}</h3>\n<p>{esc(faq['answer'])}</p>"
        for faq in data["faqs"]
    )
    return f"""
<article>
<h1>{esc(data["name"])}</h1>
<p>{esc(data["lead"])}</p>
<p>{esc(data["agent_lead"])}</p>
<h2>UI components</h2>
<p>{esc(data["components_intro"])}</p>
{link_list(catalog)}
<h2>Design system</h2>
{link_list(tokens)}
<h2>Questions</h2>
{faqs}
</article>
"""


def page_about(data, route):
    if route["kind"] == "component":
        install = (
            f'To add this UI component, fetch <a href="{esc(route["registry"])}">{esc(route["registry"])}</a> '
            "and follow the <a href=\"/AGENT.md\">AGENT.md</a> install instructions. "
            'Fetch <a href="/r/styles.json">/r/styles.json</a> only when the project does not already have compatible styles.'
        )
    elif route["kind"] == "tokens":
        install = (
            'These design tokens ship with BloodUI. Fetch <a href="/r/styles.json">/r/styles.json</a> '
            "when a project does not already have compatible styles."
        )
    else:
        install = (
            "Open a component page and choose Use in project, or fetch <code>/r/&lt;component&gt;.json</code>. "
            'Agent install instructions: <a href="/AGENT.md">AGENT.md</a>.'
        )
    return f"""
<article>
<p>{esc(data["lead"])}</p>
<h1>{esc(route["h1"])}</h1>
<p>{esc(route["description"])}</p>
<p>{install}</p>
<p><a href="/">BloodUI</a> · <a href="/docs">Docs</a></p>
</article>
"""


def apply_document(document, data, route):
    document = apply_head(document, data, route)
    about = home_about(data) if route["kind"] == "home" else page_about(data, route)
    document = replace_block(
        document,
        r"(<!-- seo:about -->)(.*?)(<!-- /seo:about -->)",
        "\n" + about.strip() + "\n",
    )
    document = replace_block(
        document,
        r'(<script id="structured-data" type="application/ld\+json">)(.*?)(</script>)',
        json_ld(data, route),
    )
    return document


def write_routes(template, data):
    home = next(route for route in data["routes"] if route["path"] == "/")
    index = apply_document(template, data, home)
    INDEX_PATH.write_text(index, encoding="utf-8")
    for route in data["routes"]:
        if route["path"] == "/":
            continue
        page = apply_document(template, data, route)
        page = page.replace("<!doctype html>\n", "<!doctype html>\n<!-- Generated by scripts/build-seo.py from web/seo.json. -->\n", 1)
        target = WEB / route["path"].lstrip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")


def write_route_meta(data):
    payload = [
        {
            "code": route["code"],
            "path": route["path"],
            "title": route["title"],
            "description": route["description"],
        }
        for route in data["routes"]
    ]
    text = (
        "// Generated by scripts/build-seo.py from web/seo.json.\n"
        "export const ROUTES = "
        + json.dumps(payload, indent=2, ensure_ascii=False)
        + "\n"
    )
    (WEB / "route-meta.js").write_text(text, encoding="utf-8")


def write_llms(data):
    lines = [
        f"# {data['name']}",
        "",
        f"> {data['lead']}",
        "",
        data["agent_lead"],
        "",
        "BloodUI is free to use. The license is MIT. There is no paid plan.",
        "",
        "## Docs",
        "",
    ]
    for route in data["routes"]:
        lines.append(f"- [{route['h1']}]({route['path']}): {route['description']}")
    lines.extend(["", "## Registry", ""])
    lines.append("- [Agent install instructions](/AGENT.md): How to add BloodUI files to a project.")
    lines.append("- [Styles](/r/styles.json): Theme, spacing, radius, typography, and box tokens.")
    for route in data["routes"]:
        if route["kind"] == "component":
            lines.append(f"- [{route['h1']} registry]({route['registry']}): {route['summary']}")
    for item in data["catalog_only"]:
        lines.append(f"- [{item['h1']} registry]({item['registry']}): {item['summary']}")
    lines.extend(["", "## Questions", ""])
    for faq in data["faqs"]:
        lines.append(f"### {faq['question']}")
        lines.append("")
        lines.append(faq["answer"])
        lines.append("")
    (WEB / "llms.txt").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def write_robots():
    lines = [
        "User-agent: *",
        "Allow: /",
        "",
        "# Answer-engine summary: /llms.txt",
    ]
    for bot in BOTS:
        lines.extend(["", f"User-agent: {bot}", "Allow: /"])
    lines.append("")
    (WEB / "robots.txt").write_text("\n".join(lines), encoding="utf-8")


def main():
    data = load()
    template = INDEX_PATH.read_text(encoding="utf-8")
    write_routes(template, data)
    write_route_meta(data)
    write_llms(data)
    write_robots()
    print(f"seo: {len(data['routes'])} routes, llms.txt, robots.txt, route-meta.js")


if __name__ == "__main__":
    main()
