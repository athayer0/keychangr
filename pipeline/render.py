import json
import os
import re
import tempfile
import verovio
from playwright.sync_api import sync_playwright

_VEROVIO_DATA = os.path.join(os.path.dirname(verovio.__file__), "data")

_HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ margin: 0; padding: 0; }}
  body {{ background: white; }}
  svg {{ display: block; width: 100%; height: auto; }}
</style>
</head>
<body>{svg}</body>
</html>"""

# Strips work-title and movement-title elements so oemer's filename
# doesn't appear as the score title in the rendered output.
_TITLE_RE = re.compile(
    r"<work>.*?</work>|<movement-title>.*?</movement-title>",
    re.DOTALL,
)


def render_to_pdf(musicxml_path: str) -> str:
    tk = verovio.toolkit()
    tk.setResourcePath(_VEROVIO_DATA)
    tk.setOptions(json.dumps({
        "pageWidth": 2100,
        "pageHeight": 2970,
        "scale": 40,
        "footer": "none",
        # No adjustPageHeight — let Verovio fill the full A4 page so
        # content spreads naturally rather than bunching at the top.
    }))

    with open(musicxml_path, "r", encoding="utf-8") as f:
        xml_content = f.read()

    xml_content = _TITLE_RE.sub("", xml_content)

    tk.loadData(xml_content)
    svg = tk.renderToSVG(1)

    html = _HTML_TEMPLATE.format(svg=svg)

    tmp_html = tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8")
    tmp_html.write(html)
    tmp_html.close()

    tmp_pdf = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp_pdf.close()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file:///{tmp_html.name.replace(chr(92), '/')}")
        page.pdf(
            path=tmp_pdf.name,
            print_background=True,
            width="793px",
            height="1122px",
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
        )
        browser.close()

    os.unlink(tmp_html.name)
    return tmp_pdf.name
