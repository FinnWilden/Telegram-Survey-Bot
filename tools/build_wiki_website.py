"""
Copyright: (c) 2020, Michael Barthelmäs, Marcel Killinger, Johannes Keller
GNU General Public License v3.0 (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

This file is part of Telegram Survey Bot.

Telegram Survey Bot is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Telegram Survey Bot is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Telegram Survey Bot.  If not, see <http://www.gnu.org/licenses/>.

Turn the wiki into a website with a menu that always stays visible:

    python tools/build_wiki_website.py <folder of the wiki> <folder for the website>

The wiki is the only place to edit the pages. GitHub runs this program after every change of the wiki
(.github/workflows/website.yml). The order of the menu is the one of _Sidebar.md in the wiki.
"""
from __future__ import annotations

import re
import shutil
import sys
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from markdown_it import MarkdownIt            # both packages are installed together with rich
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "website"                     # page.html, style.css and page.js
WIKI_URL = "https://github.com/FinnWilden/Telegram-Survey-Bot/wiki"
WEBSITE_URL = "https://finnwilden.github.io/Telegram-Survey-Bot/wiki/"
MOST_SECTIONS = 60                            # with more, the menu only shows the main sections
BARE_URL = re.compile(r"https?://[^\s<>\"]*[^\s<>\".,;:!?)]")


@dataclass
class Heading:
    level: int
    text: str
    anchor: str


@dataclass
class Page:
    name: str                                 # like the file in the wiki, e.g. "Add Participants"
    source: str
    tokens: list[Token] = field(default_factory=list)
    headings: list[Heading] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.name.replace("-", " ")

    @property
    def github_name(self) -> str:
        return self.name.replace(" ", "-")

    @property
    def file(self) -> str:
        return "index.html" if self.name == "Home" else f"{self.github_name}.html"


def page_key(name: str) -> str:
    """
    GitHub finds a page with spaces or hyphens, and in upper and lower case.
    """
    return name.strip().replace(" ", "-").lower()


def anchor_of(text: str) -> str:
    """
    The name GitHub gives to a heading, so that links to a section are the same on both sides.
    """
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def color_code(code: str, language: str, _attributes: str) -> str:
    try:
        lexer = get_lexer_by_name(language, stripnl=False)
    except ClassNotFound:
        return escape(code)
    return highlight(code, lexer, HtmlFormatter(nowrap=True))


def wiki_link(state: StateInline, silent: bool) -> bool:
    """
    The links of the wiki: [[Page]], [[text|Page#section]] and [[images/file.png|alt=text]].
    """
    end = state.src.find("]]", state.pos)
    if not state.src.startswith("[[", state.pos) or end < 0:
        return False
    if not silent:
        text, *more = state.src[state.pos + 2:end].split("|")
        if text.startswith("images/"):
            alt = next((part[len("alt="):] for part in more if part.startswith("alt=")), "")
            state.push("html_inline", "", 0).content = f'<img src="{escape(text)}" alt="{escape(alt)}">'
        else:
            state.push("link_open", "a", 1).attrs = {"href": more[-1] if more else text}
            state.push("text", "", 0).content = text
            state.push("link_close", "a", -1)
    state.pos = end + 2
    return True


def link_bare_urls(children: list[Token]) -> list[Token]:
    """
    Like GitHub: an address in the text becomes a link, except inside another link.
    """
    result, depth = [], 0
    for token in children:
        depth += token.nesting if token.type in ("link_open", "link_close") else 0
        if token.type != "text" or depth:
            result.append(token)
            continue
        position = 0
        for match in BARE_URL.finditer(token.content):
            result += [Token("text", "", 0, content=token.content[position:match.start()]),
                       Token("link_open", "a", 1, attrs={"href": match.group()}),
                       Token("text", "", 0, content=match.group()), Token("link_close", "a", -1)]
            position = match.end()
        result.append(Token("text", "", 0, content=token.content[position:]))
    return result


def without_links_to_this_website(tokens: list[Token]) -> list[Token]:
    """
    Leaves out the list items that send readers of the wiki to this website.
    """
    result: list[Token] = []
    starts: list[int] = []                    # where the open list items begin in the result
    for token in tokens:
        if token.type == "list_item_open":
            starts.append(len(result))
        result.append(token)
        if token.type == "list_item_close":
            start = starts.pop()
            links = [child for part in result[start:] for child in part.children or [] if child.type == "link_open"]
            if any(str(link.attrGet("href")).startswith(WEBSITE_URL) for link in links):
                del result[start:]
    return result


class WikiWebsite:
    def __init__(self, wiki: Path) -> None:
        self.wiki = wiki
        self.problems: list[str] = []
        # "html": False shows HTML in the wiki as text. Nobody can bring a program onto the website this
        # way, where people also enter their bot token in the config wizard.
        self.markdown = MarkdownIt("commonmark", {"html": False, "highlight": color_code}).enable("table")
        self.markdown.inline.ruler.before("link", "wiki_link", wiki_link)
        self.pages = {page_key(file.stem): Page(file.stem, file.read_text(encoding="utf-8"))
                      for file in sorted(wiki.glob("*.md")) if not file.stem.startswith("_")}
        for page in self.pages.values():
            self._parse(page)
        for page in self.pages.values():      # only now, all sections are known
            self._change_links(page)

    def _parse(self, page: Page) -> None:
        source = re.sub(r"^<!--.*?-->", "", page.source, flags=re.DOTALL | re.MULTILINE)
        page.tokens = without_links_to_this_website(self.markdown.parse(source))
        used: dict[str, int] = {}
        for token, content in zip(page.tokens, page.tokens[1:]):
            if token.type != "heading_open":
                continue
            text = "".join(child.content for child in content.children or [] if child.type in ("text", "code_inline"))
            anchor = anchor_of(text)
            used[anchor] = used.get(anchor, -1) + 1
            anchor += f"-{used[anchor]}" if used[anchor] else ""
            token.attrSet("id", anchor)
            page.headings.append(Heading(int(token.tag[1]), text, anchor))
        for token in page.tokens:
            if token.children:
                token.children = link_bare_urls(token.children)

    def find_target(self, address: str) -> tuple[Page | None, str, bool]:
        """
        The page of the wiki and the section a link leads to, and whether it leads into the wiki at all.
        """
        if address.startswith(WIKI_URL):
            address = address[len(WIKI_URL):].lstrip("/") or "Home"
        elif re.match(r"[a-z]+:|/|#", address):
            return None, "", False
        name, _, anchor = address.replace("%20", " ").partition("#")
        return self.pages.get(page_key(name)), anchor, True

    def _change_links(self, page: Page) -> None:
        for link in (child for token in page.tokens for child in token.children or [] if child.type == "link_open"):
            address = str(link.attrGet("href"))
            target, anchor, in_wiki = (page, address[1:], True) if address[:1] == "#" else self.find_target(address)
            if not in_wiki:
                continue
            if target is None or anchor and anchor not in [heading.anchor for heading in target.headings]:
                self.problems.append(f"{page.name}: the link '{address}' leads nowhere")
            if target is not None:
                section = f"#{anchor}" if anchor else ""
                link.attrSet("href", section if target is page and section else target.file + section)

    def menu_groups(self) -> list[tuple[str, list[Page | tuple[str, str]]]]:
        """
        The menu as in _Sidebar.md: groups of pages and of links (text, address) to other websites.
        """
        groups: list[tuple[str, list[Page | tuple[str, str]]]] = [("", [])]
        missing = list(self.pages.values())
        sidebar = self.wiki / "_Sidebar.md"
        tokens = self.markdown.parse(sidebar.read_text(encoding="utf-8")) if sidebar.exists() else []
        tokens = without_links_to_this_website(tokens)
        for before, token in zip([None, *tokens], tokens):
            children = token.children or []
            if before is not None and before.type == "heading_open":
                groups.append((token.content, []))
            for link, text in zip(children, children[1:]):
                if link.type != "link_open":
                    continue
                address = str(link.attrGet("href"))
                page, anchor, in_wiki = self.find_target(address)
                if page in missing and not anchor:
                    missing.remove(page)
                    groups[-1][1].append(page)
                elif not in_wiki:
                    groups[-1][1].append((text.content, address))
        groups.append(("More", missing))
        return [group for group in groups if group[1]]

    @staticmethod
    def sections(page: Page) -> list[tuple[int, Heading]]:
        """
        The sections of a page for the menu, as (0 or 1 = below the one before, heading). A single main
        heading is the title of the page.
        """
        headings = [heading for heading in page.headings if heading.level > 1]
        if len(page.headings) - len(headings) > 1:
            headings = page.headings
        top = min((heading.level for heading in headings), default=1)
        result = [(heading.level - top, heading) for heading in headings if heading.level <= top + 1]
        return result if len(result) <= MOST_SECTIONS else [entry for entry in result if entry[0] == 0]

    def _menu(self, current: Page) -> str:
        lines = []
        for title, entries in self.menu_groups():
            lines += [f"<h2>{escape(title)}</h2>"] if title else []
            lines.append("<ul>")
            for entry in entries:
                if not isinstance(entry, Page):
                    lines.append(f'<li><a href="{escape(entry[1])}">{escape(entry[0])}</a></li>')
                    continue
                mark = ' aria-current="page"' if entry is current else ""
                lines.append(f'<li><a href="{escape(entry.file)}"{mark}>{escape(entry.title)}</a>')
                if entry is current and self.sections(entry):
                    lines += ['<ul id="sections">', *(
                        f'<li class="depth-{depth}"><a href="#{escape(heading.anchor)}">{escape(heading.text)}</a></li>'
                        for depth, heading in self.sections(entry)), "</ul>"]
                lines.append("</li>")
            lines.append("</ul>")
        return "\n".join(lines)

    def html(self, page: Page) -> str:
        content = self.markdown.renderer.render(page.tokens, self.markdown.options, {})
        content = content.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
        starts_with_title = page.tokens and page.tokens[0].tag == "h1"
        values = {
            "title": escape(page.title),
            "menu": self._menu(page),
            "heading": "" if starts_with_title else f"<h1>{escape(page.title)}</h1>",
            "content": content,
            "github": escape(f"{WIKI_URL}/{page.github_name}"),
        }
        layout = (LAYOUT / "page.html").read_text(encoding="utf-8")
        return re.sub(r"{{(\w+)}}", lambda match: values[match.group(1)], layout)

    def write(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        for page in self.pages.values():
            (folder / page.file).write_text(self.html(page), encoding="utf-8", newline="\n")
        for name in ("style.css", "page.js"):
            shutil.copy2(LAYOUT / name, folder / name)
        if (self.wiki / "images").exists():
            shutil.copytree(self.wiki / "images", folder / "images", dirs_exist_ok=True)


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python tools/build_wiki_website.py <folder of the wiki> <folder for the website>")
    website = WikiWebsite(Path(sys.argv[1]))
    website.write(Path(sys.argv[2]))
    print(f"{len(website.pages)} pages written to {sys.argv[2]}")
    for problem in website.problems:
        print(f"Warning: {problem}")


if __name__ == "__main__":
    main()
