"""Вырезает встроенные <script> из index.html в один .js для проверки типов (tsc --checkJs).

Строки вне встроенных скриптов заменяются пустыми, поэтому номер строки в ошибке tsc
совпадает с номером строки в index.html. Скрипты с src= (CDN) пропускаются.

    python .github/typecheck/extract_inline_js.py index.html .github/typecheck/build/index.inline.js
"""

import re
import sys
from pathlib import Path


def extract(html: str) -> str:
    lines = html.split("\n")
    out = [""] * len(lines)
    inside = False
    for i, line in enumerate(lines):
        if not inside:
            m = re.search(r"<script(?![^>]*\bsrc=)[^>]*>", line)
            if m and "</script>" not in line[m.end():]:
                inside = True
                out[i] = " " * m.end() + line[m.end():]
        else:
            end = line.find("</script>")
            if end >= 0:
                inside = False
                out[i] = line[:end]
            else:
                out[i] = line
    return "\n".join(out)


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(extract(src.read_text(encoding="utf-8")), encoding="utf-8")
