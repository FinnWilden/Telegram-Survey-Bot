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

Writes tables into an Excel file (.xlsx) with one sheet per table.

An .xlsx file is a ZIP file with a few XML files. The bot only needs plain tables, so this small module
does without another library that everybody would have to install.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

MAX_CELL_LENGTH = 32767     # more characters are not possible in Excel
MIN_WIDTH, MAX_WIDTH = 8, 60
HEADER_STYLE = 1            # bold, see STYLES

XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
CONTENT = "application/vnd.openxmlformats-officedocument.spreadsheetml"

STYLES = (
    f'{XML}<styleSheet xmlns="{MAIN}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>'
)

# characters that XML does not allow, e.g. from a text that a participant copied from somewhere
_FORBIDDEN = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def excel_file(sheets: dict[str, list[list[object]]]) -> bytes:
    """
    :param sheets: name of the sheet -> rows; the first row contains the names of the columns
    :return: the content of the .xlsx file
    """
    numbers = range(1, len(sheets) + 1)
    files = {
        "[Content_Types].xml": (
            f'<Types xmlns="{PACKAGE}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{CONTENT}.sheet.main+xml"/>'
            f'<Override PartName="/xl/styles.xml" ContentType="{CONTENT}.styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{number}.xml" ContentType="{CONTENT}.worksheet+xml"/>'
                      for number in numbers)
            + "</Types>"),
        "_rels/.rels": _relationships([("officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": (
            f'<workbook xmlns="{MAIN}" xmlns:r="{RELATIONS}"><sheets>'
            + "".join(f'<sheet name={quoteattr(name)} sheetId="{number}" r:id="rId{number}"/>'
                      for number, name in zip(numbers, sheets))
            + "</sheets></workbook>"),
        "xl/_rels/workbook.xml.rels": _relationships(
            [("worksheet", f"worksheets/sheet{number}.xml") for number in numbers] + [("styles", "styles.xml")]),
        **{f"xl/worksheets/sheet{number}.xml": _sheet(rows) for number, rows in zip(numbers, sheets.values())},
    }
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, XML + content)
        archive.writestr("xl/styles.xml", STYLES)
    return buffer.getvalue()


def _relationships(targets: list[tuple[str, str]]) -> str:
    return (f'<Relationships xmlns="{PACKAGE}/relationships">'
            + "".join(f'<Relationship Id="rId{number}" Type="{RELATIONS}/{kind}" Target="{target}"/>'
                      for number, (kind, target) in enumerate(targets, start=1))
            + "</Relationships>")


def _sheet(rows: list[list[object]]) -> str:
    """
    A sheet whose first row is bold, stays visible and has the arrows for filtering and sorting.
    """
    area = f"A1:{column_letters(len(rows[0]))}{len(rows)}"
    widths = [max(len(str(row[column]).split("\n")[0]) for row in rows if row[column] is not None) + 2
              for column in range(len(rows[0]))]
    return (
        f'<worksheet xmlns="{MAIN}">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        '<cols>' + "".join(
            f'<col min="{number}" max="{number}" width="{min(max(width, MIN_WIDTH), MAX_WIDTH)}" customWidth="1"/>'
            for number, width in enumerate(widths, start=1)) + '</cols>'
        '<sheetData>' + "".join(_row(number, row) for number, row in enumerate(rows, start=1)) + '</sheetData>'
        f'<autoFilter ref="{area}"/>'
        # no green corners at participant numbers, which are texts because of zeros at the beginning
        f'<ignoredErrors><ignoredError sqref="{area}" numberStoredAsText="1"/></ignoredErrors>'
        '</worksheet>')


def _row(number: int, values: list[object]) -> str:
    return (f'<row r="{number}">'
            + "".join(_cell(f"{column_letters(column)}{number}", value, HEADER_STYLE if number == 1 else 0)
                      for column, value in enumerate(values, start=1))
            + "</row>")


def _cell(place: str, value: object, style: int) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{place}" s="{style}"><v>{value}</v></c>'
    text = escape(_FORBIDDEN.sub("", str(value))[:MAX_CELL_LENGTH]).replace("\r", "")
    return f'<c r="{place}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def column_letters(number: int) -> str:
    """
    1 -> "A", 27 -> "AA"
    """
    letters = ""
    while number:
        number, rest = divmod(number - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters
