"""Build the PayLink documentation site.

Reads docs/site/template.html and every docs/contributions/*.md file, and writes
docs/site/index.html with each member's notes in section 10.

Usage (from the repository root):
    pip install markdown
    python scripts/build_site.py
"""

from __future__ import annotations

import datetime as dt
import html
import re
import subprocess
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "docs" / "site" / "template.html"
OUTPUT = ROOT / "docs" / "site" / "index.html"
CONTRIB_DIR = ROOT / "docs" / "contributions"
REPO_URL = "https://github.com/roonaa2/PayLink-Project"

# Expected members, in the order they appear on the site.
# A member without a file yet gets a placeholder card.
MEMBERS = [
    ("yara-ayman", "Yara Ayman"),
    ("asmaa-farouq", "Asmaa Farouq"),
    ("arwa-bashier", "Arwa Bashier"),
    ("alaa-mamdouh", "Alaa Mamdouh"),
]

START = "<!-- CONTRIBUTIONS:START -->"
END = "<!-- CONTRIBUTIONS:END -->"
STAMP = "<!-- BUILD:STAMP -->"

MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)
DIAGRAM_LINE = re.compile(r"^@diagram\s+(\S+)\s*$")


def diagram_markdown(rel_path: str) -> str:
    """Turn '@diagram path' into a fenced block the site can show."""
    path = ROOT / rel_path
    link = f"{REPO_URL}/blob/main/{rel_path}"
    if not path.is_file():
        return f"*Diagram not found: `{rel_path}`.*\n"
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        match = MERMAID_BLOCK.search(text)
        if not match:
            return f"*No Mermaid block found in `{rel_path}`.*\n"
        code = match.group(1)
    elif path.suffix == ".mmd":
        code = text
    else:
        # PlantUML and anything else: show the source, not a drawing.
        return (
            f"```text\n{text.rstrip()}\n```\n\n"
            f"*Source: [{rel_path}]({link}). PlantUML is shown as text; "
            "open it with a PlantUML viewer to see the drawing.*\n"
        )
    return f"```mermaid\n{code.rstrip()}\n```\n\n*Source: [{rel_path}]({link}).*\n"


def preprocess(md_text: str) -> str:
    """Expand @diagram lines and shift headings down two levels (# -> ###)."""
    out = []
    in_fence = False
    for line in md_text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence:
            diagram = DIAGRAM_LINE.match(line.strip())
            if diagram:
                out.append(diagram_markdown(diagram.group(1)))
                continue
            if line.startswith("#"):
                line = "##" + line
        out.append(line)
    return "\n".join(out) + "\n"


def postprocess(body: str) -> str:
    """Make Mermaid blocks drawable and tables scrollable on small screens."""
    body = re.sub(
        r'<pre><code class="language-mermaid">(.*?)</code></pre>',
        r'<div class="mermaid-box"><pre class="mermaid">\1</pre></div>',
        body,
        flags=re.DOTALL,
    )
    body = body.replace("<table>", '<div class="table-wrap"><table>')
    body = body.replace("</table>", "</table></div>")
    return body


def render_member(slug: str, name: str) -> str:
    path = CONTRIB_DIR / f"{slug}.md"
    if not path.is_file():
        return (
            f'<article class="contrib" id="{slug}">\n'
            f"<h3>{html.escape(name)}</h3>\n"
            f'<p class="pending">Not added yet. {html.escape(name.split()[0])} adds '
            f"<code>docs/contributions/{slug}.md</code>, using "
            "<code>_TEMPLATE.md</code> as the guide.</p>\n</article>"
        )
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"])
    body = postprocess(md.convert(preprocess(path.read_text(encoding="utf-8"))))
    if not body.lstrip().startswith("<h3"):
        # The file has no "# Name" title, so add one: otherwise the section looks like
        # part of the member before it.
        body = f"<h3>{html.escape(name)}</h3>\n{body}"
    return f'<article class="contrib" id="{slug}">\n{body}\n</article>'


def extra_members() -> list[tuple[str, str]]:
    """Files someone added that are not in MEMBERS (still shown, never lost)."""
    known = {slug for slug, _ in MEMBERS}
    extras = []
    for path in sorted(CONTRIB_DIR.glob("*.md")):
        if path.stem.startswith("_") or path.stem in known:
            continue
        extras.append((path.stem, path.stem.replace("-", " ").title()))
    return extras


def build_stamp() -> str:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sha = "unknown"
    when = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    return f"Built from commit <code>{sha}</code> on {when}."


def main() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    if START not in template or END not in template:
        raise SystemExit(f"Markers {START} / {END} missing from {TEMPLATE}")

    members = MEMBERS + extra_members()
    chips = "".join(
        f'<li><a href="#{slug}">{html.escape(name)}</a></li>' for slug, name in members
    )
    articles = "\n".join(render_member(slug, name) for slug, name in members)
    block = f'{START}\n<ul class="contrib-list">{chips}</ul>\n{articles}\n{END}'

    head, rest = template.split(START, 1)
    _, tail = rest.split(END, 1)
    page = head + block + tail
    page = page.replace("{{REPO}}", REPO_URL).replace(STAMP, build_stamp())

    OUTPUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT.relative_to(ROOT)} with {len(members)} contributor sections.")


if __name__ == "__main__":
    main()
