"""
The website that is made from the wiki, with a menu that always stays visible.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_wiki_website import MOST_SECTIONS, WEBSITE_URL, WIKI_URL, WikiWebsite, anchor_of  # noqa: E402

SIDEBAR = f"""
- [[Home]]
- [Requirements](Home#requirements)

## Setup & Run

1. [[Add People]]
   - [Wizard](https://example.com/wizard)

## Help

- [[Problems]]
- [The wiki on our website]({WEBSITE_URL})
"""


def website(folder: Path, sidebar: str = SIDEBAR, **pages: str) -> WikiWebsite:
    texts = {"Home": "## Requirements\n\nA computer.", "Add People": "Text", "Problems": "Text", **pages}
    for name, text in texts.items():
        (folder / f"{name}.md").write_text(text, encoding="utf-8")
    (folder / "_Sidebar.md").write_text(sidebar, encoding="utf-8")
    return WikiWebsite(folder)


def html(folder: Path, text: str) -> str:
    """
    The text of a page, without the menu and the rest of the layout.
    """
    site = website(folder, Problems=text)
    assert site.problems == []
    return re.search(r"<main.*?>(.*)<footer>", site.html(site.pages["problems"]), re.DOTALL).group(1)


@pytest.mark.parametrize("link, address", [
    ("[[Add People]]", "Add-People.html"),
    ("[[Add-People]]", "Add-People.html"),
    ("[[people|Add People]]", "Add-People.html"),
    ("[[computer|Home#requirements]]", "index.html#requirements"),
    ("[computer](Home#requirements)", "index.html#requirements"),
    (f"[computer]({WIKI_URL}/Home#requirements)", "index.html#requirements"),
    (f"[people]({WIKI_URL}/Add-People)", "Add-People.html"),
    (f"[start]({WIKI_URL})", "index.html"),
    ("[file](https://github.com/FinnWilden/Telegram-Survey-Bot/blob/main/README.md)",
     "https://github.com/FinnWilden/Telegram-Survey-Bot/blob/main/README.md"),
    ("Look here: https://example.com/a.", "https://example.com/a"),
    ("<https://example.com/a>", "https://example.com/a"),
])
def test_links_lead_to_the_page_of_the_website(tmp_path, link, address):
    assert f'<a href="{address}">' in html(tmp_path, link)


def test_link_to_a_section_of_the_same_page_and_equal_headings(tmp_path):
    page = html(tmp_path, "## Two `words` (a), b\n\n[x](#two-words-a-b)\n\n## Same\n\n## Same\n\n[y](#same-1)")

    assert '<h2 id="two-words-a-b">' in page and '<a href="#two-words-a-b">' in page
    assert '<h2 id="same">' in page and '<h2 id="same-1">' in page


@pytest.mark.parametrize("link", ["[[Unknown]]", "[[Home#unknown]]", "[x](#unknown)", f"[x]({WIKI_URL}/Unknown)"])
def test_links_that_lead_nowhere_are_reported(tmp_path, link):
    site = website(tmp_path, Problems=link)

    assert len(site.problems) == 1 and "Problems" in site.problems[0]


def test_examples_are_not_changed(tmp_path):
    page = html(tmp_path, '`[[Home]]`\n\n```yaml\nurl: "https://example.com/?id={participant}"   # {{menu}}\n```\n')

    assert "<code>[[Home]]</code>" in page
    text = re.sub(r"<[^>]+>", "", page)
    assert "https://example.com/?id={participant}" in text and "{{menu}}" in text and "<a" not in page


def test_html_of_the_wiki_is_only_shown_as_text(tmp_path):
    page = html(tmp_path, '<script>alert(1)</script>\n\n<img src=x onerror="alert(1)">\n\n[x](javascript:alert(1))\n\n'
                          '[[images/a.png|alt="><script>alert(1)</script>]]\n\n<!-- a hidden\n\nidea -->\n')

    assert "<script" not in page and "<img src=x" not in page and 'href="javascript' not in page
    assert "hidden" not in page


def test_layout_forbids_foreign_programs(tmp_path):
    site = website(tmp_path)
    page = site.html(site.pages["home"])

    assert "default-src 'none'" in page and "script-src 'self'" in page and "unsafe" not in page
    assert re.findall(r"<script[^>]*>", page) == ['<script src="page.js" defer>']


def test_menu_has_the_order_of_the_sidebar(tmp_path):
    site = website(tmp_path, **{"Not in the sidebar": "Text"})
    groups = [(title, [entry if isinstance(entry, tuple) else entry.title for entry in entries])
              for title, entries in site.menu_groups()]

    assert groups == [
        ("", ["Home"]),
        ("Setup & Run", ["Add People", ("Wizard", "https://example.com/wizard")]),
        ("Help", ["Problems"]),
        ("More", ["Not in the sidebar"]),
    ]


def test_menu_shows_the_sections_of_the_open_page(tmp_path):
    site = website(tmp_path, Problems="# All problems\n\n## Links\n\n### Late\n\n#### Detail\n\n## Times")
    menu = re.search(r"<nav.*?</nav>", site.html(site.pages["problems"]), re.DOTALL).group()

    assert '<a href="Problems.html" aria-current="page">' in menu
    assert re.findall(r'<li class="depth-(\d)"><a href="#(\w+)">', menu) == [("0", "links"), ("1", "late"), ("0", "times")]


def test_menu_of_a_page_with_very_many_sections_only_shows_the_main_ones(tmp_path):
    site = website(tmp_path, Problems="## Codes\n\n" + "\n\n".join(f"### E{i}" for i in range(MOST_SECTIONS)))

    assert [heading.text for _, heading in site.sections(site.pages["problems"])] == ["Codes"]


def test_hint_to_this_website_is_left_out(tmp_path):
    page = html(tmp_path, f"- one\n- read [this page]({WEBSITE_URL}Problems.html) there\n- two\n")

    assert page.count("<li>") == 2 and "there" not in page


def test_all_files_are_written(tmp_path):
    wiki, folder = tmp_path / "wiki", tmp_path / "public" / "wiki"
    (wiki / "images").mkdir(parents=True)
    (wiki / "images" / "a.PNG").write_bytes(b"1")
    website(wiki, Problems="[[images/a.PNG|alt=A picture]]").write(folder)

    assert sorted(str(file.relative_to(folder).as_posix()) for file in folder.rglob("*") if file.is_file()) == [
        "Add-People.html", "Problems.html", "images/a.PNG", "index.html", "page.js", "style.css"]
    assert '<img src="images/a.PNG" alt="A picture">' in (folder / "Problems.html").read_text(encoding="utf-8")


def test_names_of_sections_are_the_ones_of_github():
    assert anchor_of("Reliable Deletion, Also After a Restart") == "reliable-deletion-also-after-a-restart"
    assert anchor_of("Install & Setup Instructions") == "install--setup-instructions"
    assert anchor_of("Which files? `prompts.csv`_1") == "which-files-promptscsv_1"
