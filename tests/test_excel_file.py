"""
The Excel file of the data export.
"""
import io
import xml.etree.ElementTree as ElementTree
from zipfile import ZipFile

import pytest

from bot_utils.excel_file import MAX_CELL_LENGTH, column_letters, excel_file

NAMES = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_excel(content: bytes) -> dict[str, list[dict[str, object]]]:
    """
    Name of the sheet -> rows; each row: column letters -> number or text
    """
    with ZipFile(io.BytesIO(content)) as archive:
        assert archive.testzip() is None
        sheets = ElementTree.fromstring(archive.read("xl/workbook.xml")).findall("m:sheets/m:sheet", NAMES)
        result = {}
        for number, sheet in enumerate(sheets, start=1):
            root = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{number}.xml"))
            result[sheet.get("name")] = [
                {cell.get("r").rstrip("0123456789"): _value(cell) for cell in row}
                for row in root.findall("m:sheetData/m:row", NAMES)]
        return result


def _value(cell):
    if cell.get("t") == "inlineStr":
        return cell.find("m:is/m:t", NAMES).text
    return float(cell.find("m:v", NAMES).text)


def test_texts_stay_texts_and_numbers_stay_numbers():
    content = excel_file({
        "participants": [["participant", "count", "share"], ["04711", 3, 0.5], ["00012", None, ""]],
        "a & b": [["text"], ["<Müller> & \"Co\" 😀\nsecond line"]],
    })

    assert read_excel(content) == {
        "participants": [{"A": "participant", "B": "count", "C": "share"}, {"A": "04711", "B": 3, "C": 0.5},
                         {"A": "00012"}],
        "a & b": [{"A": "text"}, {"A": "<Müller> & \"Co\" 😀\nsecond line"}],
    }


def test_a_table_can_be_empty():
    assert read_excel(excel_file({"prompts": [["prompt", "participant"]]})) == {
        "prompts": [{"A": "prompt", "B": "participant"}]}


def test_texts_that_excel_cannot_read_are_cleaned():
    [_, row] = read_excel(excel_file({"reports": [["text", "long"], ["a\x00b\x0bc\ud800", "x" * 40000]]}))["reports"]
    assert row == {"A": "abc", "B": "x" * MAX_CELL_LENGTH}


@pytest.mark.parametrize("number, letters", [(1, "A"), (26, "Z"), (27, "AA"), (52, "AZ"), (703, "AAA")])
def test_column_letters(number, letters):
    assert column_letters(number) == letters
