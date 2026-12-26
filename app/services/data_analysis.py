"""Deterministic tabular data inspection and aggregation (Step 10).

All calculations are done by pandas - the LLM only interprets results.
"""

import math
from typing import Any

import pandas as pd

from app.services.files import DATA_EXTENSIONS, FileServiceError
from app.services.workspace import Workspace

AGGREGATIONS = {"count", "sum", "mean", "min", "max"}
GROUP_RESULT_LIMIT = 50
SAMPLE_ROWS = 5


def _py(value):
    """Convert pandas/numpy scalars to JSON-safe Python values."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        return _py(value.item())
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _resolve_data_file(workspace: Workspace, relative_path: str):
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileServiceError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileServiceError("NOT_A_FILE", f"Not a file: {relative_path}")
    if resolved.suffix.lower() not in DATA_EXTENSIONS:
        raise FileServiceError("UNSUPPORTED_FORMAT", f"Not a CSV/Excel file: {relative_path}")
    return resolved


def _load(resolved, sheet: str | None = None):
    try:
        if resolved.suffix.lower() == ".xlsx":
            sheets = pd.read_excel(resolved, sheet_name=None)
            names = list(sheets)
            if sheet is not None and sheet not in sheets:
                raise FileServiceError(
                    "SHEET_NOT_FOUND", f"No sheet '{sheet}'. Available: {names}"
                )
            frame = sheets[sheet] if sheet is not None else sheets[names[0]]
            return frame, names
        return pd.read_csv(resolved), None
    except FileServiceError:
        raise
    except Exception as exc:
        raise FileServiceError("PARSE_ERROR", f"Could not parse {resolved.name}: {exc}") from exc


def _column_info(frame: pd.DataFrame) -> list[dict]:
    columns = []
    for name in frame.columns:
        series = frame[name]
        info: dict[str, Any] = {
            "name": str(name),
            "dtype": str(series.dtype),
            "missing_count": int(series.isna().sum()),
            "unique_count": int(series.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(series) and series.notna().any():
            info["stats"] = {
                "min": _py(series.min()),
                "max": _py(series.max()),
                "mean": _py(series.mean()),
                "sum": _py(series.sum()),
            }
        columns.append(info)
    return columns


def inspect_data_file(workspace: Workspace, relative_path: str, sheet: str | None = None) -> dict:
    resolved = _resolve_data_file(workspace, relative_path)
    frame, sheet_names = _load(resolved, sheet)
    if frame.empty and len(frame.columns) == 0:
        raise FileServiceError("EMPTY_FILE", f"No data found in: {relative_path}")

    return {
        "path": relative_path,
        "format": resolved.suffix.lower().lstrip("."),
        "sheets": sheet_names,
        "active_sheet": sheet or (sheet_names[0] if sheet_names else None),
        "rows": int(len(frame)),
        "columns": _column_info(frame),
        "sample_rows": [
            {str(k): _py(v) for k, v in row.items()}
            for row in frame.head(SAMPLE_ROWS).to_dict(orient="records")
        ],
    }


def group_by_data(
    workspace: Workspace,
    relative_path: str,
    group_column: str,
    value_column: str | None = None,
    agg: str = "count",
    sheet: str | None = None,
) -> dict:
    if agg not in AGGREGATIONS:
        raise FileServiceError(
            "INVALID_AGGREGATION", f"agg must be one of {sorted(AGGREGATIONS)}"
        )
    resolved = _resolve_data_file(workspace, relative_path)
    frame, sheet_names = _load(resolved, sheet)
    available = [str(c) for c in frame.columns]

    if group_column not in available:
        raise FileServiceError(
            "COLUMN_NOT_FOUND", f"No column '{group_column}'. Available: {available}"
        )
    if agg != "count" and value_column is None:
        raise FileServiceError("VALUE_COLUMN_REQUIRED", "value_column is required unless agg='count'")
    if value_column is not None and value_column not in available:
        raise FileServiceError(
            "COLUMN_NOT_FOUND", f"No column '{value_column}'. Available: {available}"
        )

    if agg == "count":
        grouped = frame.groupby(group_column, dropna=False).size()
        result = grouped.rename("count").reset_index()
        value_name = "count"
    else:
        assert value_column is not None  # narrowed by the check above
        grouped = frame.groupby(group_column, dropna=False)[value_column].agg(agg)
        value_name = agg
        result = grouped.rename(value_name).reset_index()

    result = result.sort_values(value_name, ascending=False).head(GROUP_RESULT_LIMIT)
    records = [
        {str(k): _py(v) for k, v in row.items()} for row in result.to_dict(orient="records")
    ]
    return {
        "path": relative_path,
        "sheets": sheet_names,
        "group_column": group_column,
        "value_column": value_column,
        "aggregation": agg,
        "groups": records,
        "truncated": len(grouped) > GROUP_RESULT_LIMIT,
    }
