import pandas as pd
import pytest

from app.services.data_analysis import group_by_data, inspect_data_file
from app.services.extract import extract_file
from app.services.files import FileServiceError, discover_files
from app.services.workspace import Workspace, WorkspaceError

CSV_TEXT = """region,product,units,revenue,month
North,Widget,10,100.0,2025-01
South,Widget,5,50.0,2025-01
North,Gadget,3,30.0,2025-02
North,Widget,,20.0,2025-02
"""


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "sales.csv").write_text(CSV_TEXT)
    frame = pd.DataFrame({"city": ["A", "B", "A"], "amount": [1.5, 2.5, 3.0]})
    frame.to_excel(tmp_path / "data.xlsx", sheet_name="Sales", index=False)
    (tmp_path / "doc.pdf").write_bytes(b"%PDF-fake")
    return Workspace(tmp_path)


def test_discovery_includes_data_files(ws):
    paths = {f["path"] for f in discover_files(ws)}
    assert {"sales.csv", "data.xlsx"} <= paths


def test_extract_csv_and_xlsx(ws):
    assert "revenue" in extract_file(ws.root / "sales.csv")[0].text
    segments = extract_file(ws.root / "data.xlsx")
    assert segments[0].section == "Sales"
    assert "amount" in segments[0].text


def test_inspect_csv_columns_missing_and_stats(ws):
    result = inspect_data_file(ws, "sales.csv")
    assert result["format"] == "csv"
    assert result["rows"] == 4
    cols = {c["name"]: c for c in result["columns"]}
    assert cols["units"]["missing_count"] == 1
    assert cols["revenue"]["stats"]["sum"] == pytest.approx(200.0)
    assert cols["revenue"]["stats"]["max"] == pytest.approx(100.0)
    assert cols["region"]["unique_count"] == 2
    assert result["sample_rows"][0]["revenue"] == pytest.approx(100.0)


def test_inspect_xlsx_sheets(ws):
    result = inspect_data_file(ws, "data.xlsx")
    assert result["sheets"] == ["Sales"]
    assert result["rows"] == 3
    cols = {c["name"]: c for c in result["columns"]}
    assert cols["amount"]["stats"]["mean"] == pytest.approx(7 / 3)


def test_group_by_count_and_sum(ws):
    counted = group_by_data(ws, "sales.csv", "region")
    assert counted["groups"][0] == {"region": "North", "count": 3}

    summed = group_by_data(ws, "sales.csv", "region", "revenue", "sum")
    assert summed["groups"][0] == {"region": "North", "sum": pytest.approx(150.0)}


def test_group_by_errors(ws):
    with pytest.raises(FileServiceError) as exc:
        group_by_data(ws, "sales.csv", "nope")
    assert exc.value.code == "COLUMN_NOT_FOUND"
    assert "Available" in str(exc.value)

    with pytest.raises(FileServiceError) as exc:
        group_by_data(ws, "sales.csv", "region", agg="sum")
    assert exc.value.code == "VALUE_COLUMN_REQUIRED"

    with pytest.raises(FileServiceError) as exc:
        group_by_data(ws, "sales.csv", "region", agg="bogus")
    assert exc.value.code == "INVALID_AGGREGATION"


def test_inspect_errors_and_traversal(ws):
    with pytest.raises(FileServiceError) as exc:
        inspect_data_file(ws, "doc.pdf")
    assert exc.value.code == "UNSUPPORTED_FORMAT"
    with pytest.raises(FileServiceError) as exc:
        inspect_data_file(ws, "missing.csv")
    assert exc.value.code == "NOT_FOUND"
    with pytest.raises(WorkspaceError):
        inspect_data_file(ws, "../secret.csv")
    with pytest.raises(FileServiceError) as exc:
        inspect_data_file(ws, "data.xlsx", sheet="Nope")
    assert exc.value.code == "SHEET_NOT_FOUND"
