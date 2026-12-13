"""credits.html for export.py: attribution for every exported image (CC BY / BY-SA)."""
from __future__ import annotations

from html import escape

PAGE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bildnachweise – Auto-Quiz</title>
<style>
body {{ font: 15px/1.45 system-ui, sans-serif; max-width: 1100px; margin: 0 auto; padding: 16px; color: #222; }}
h2 {{ margin-top: 32px; border-bottom: 1px solid #ccc; }}
ul {{ list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 18px; }}
li {{ display: flex; gap: 10px; align-items: flex-start; }}
img {{ width: 120px; height: auto; flex: none; background: #eee; }}
small {{ color: #555; }}
</style>
</head>
<body>
<h1>Bildnachweise</h1>
<p>Alle {count} Fotos stammen von Wikimedia Commons. Sie wurden verändert (siehe jeweils „Änderungen“);
es gelten die jeweils angegebenen Lizenzen.</p>
{sections}
</body>
</html>
"""


def _link(url: str | None, text: str) -> str:
    if url and url.startswith(("https://", "http://")):
        return f'<a href="{escape(url)}" rel="noopener">{escape(text)}</a>'
    return escape(text)


def render(catalogue: dict) -> str:
    by_class: dict[str, list[dict]] = {}
    for img in catalogue["images"]:
        by_class.setdefault(img["class_id"], []).append(img)
    sections = []
    for cls in catalogue["classes"]:
        images = by_class.get(cls["id"], [])
        if not images:
            continue
        items = []
        for img in images:
            c = img["credit"]
            thumb = img["files"]["webp"][min(img["files"]["webp"], key=int)]
            title = (c.get("title") or "").removeprefix("File:") or img["id"]
            items.append(
                f'<li><img src="{escape(thumb)}" alt="" loading="lazy" width="120"><div>'
                f'<b>{_link(c.get("source_url"), title)}</b><br>'
                f'Urheber: {escape(c.get("author") or "unbekannt")}<br>'
                f'Lizenz: {_link(c.get("license_url"), c.get("license") or "?")}<br>'
                f'Quelle: {_link(c.get("source_url"), "Wikimedia Commons")}<br>'
                f'<small>Änderungen: {escape(c.get("modifications") or "keine")}</small>'
                f'</div></li>')
        name = " ".join(x for x in (cls.get("make"), cls.get("model"), cls.get("generation")) if x)
        sections.append(f'<h2 id="{escape(cls["id"])}">{escape(name)} '
                        f'<small>({escape(cls.get("years") or "")})</small></h2>\n<ul>\n'
                        + "\n".join(items) + "\n</ul>")
    return PAGE.format(count=len(catalogue["images"]), sections="\n".join(sections))
