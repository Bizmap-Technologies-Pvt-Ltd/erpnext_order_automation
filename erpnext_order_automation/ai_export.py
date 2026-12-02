"""Export and analyse data from the AI chat (Flow).

Two Flow tools:

* `analyze_data`   runs a multi-table, calculated question through Insights' query
                   engine (joins, grouping, maths happen in the database, not in the
                   model) and returns the result for the chat.
* `export_to_file` gives the user an Excel / CSV download link for a report, a list
                   of records, or the same Insights pipeline `analyze_data` ran.

Nothing is stored. The link carries a one-hour token and `download_export` builds the
file when it is clicked, as that same user, so permissions apply at click time and a
forwarded link is useless to anyone else.

Access: reports and record lists follow Frappe's permissions. Analysis pipelines run
through Insights, so they need an Insights role (and, for files, Insights' download
permission), and Insights checks the user's read permission on every table.

Row cap: site config `ai_export_max_rows` (default 50,000) for reports and record lists;
Insights' own `max_export_rows` setting for analysis files.
"""

import csv
import io
import json
import re
import secrets
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

import frappe
from frappe import _
from frappe.flow.lib.tool import ToolContext, tool
from frappe.utils import now_datetime

LINK_TTL = 60 * 60
DEFAULT_MAX_ROWS = 50000
PREVIEW_MAX = 200
DOWNLOAD_METHOD = "erpnext_order_automation.ai_export.download_export"
FORMULA_START = ("=", "+", "@")
# builder operations only: no raw SQL, no scripts, no queries read from other workbooks
ANALYSIS_OPERATIONS = {
	"source", "join", "union", "filter_group", "select", "remove", "rename", "cast",
	"mutate", "summarize", "order_by", "limit", "pivot_wider",
}
ANALYSIS_DATA_SOURCE = "Site DB"


def _max_rows() -> int:
	return int(frappe.conf.get("ai_export_max_rows") or DEFAULT_MAX_ROWS)


def _cell(value: Any) -> Any:
	"""A value a spreadsheet cell can hold; text that could run as a formula is made plain text."""
	if value is None or (isinstance(value, float) and value != value):  # None or NaN
		return ""
	if isinstance(value, Decimal):
		return float(value)
	if isinstance(value, datetime):
		return value.isoformat(sep=" ")
	if isinstance(value, (date, time)):
		return value.isoformat()
	if isinstance(value, timedelta):
		return str(value)
	if isinstance(value, (bool, int, float)):
		return value
	text = str(value)
	if text.startswith(FORMULA_START) or (text.startswith("-") and not re.match(r"^-\d", text)):
		return "'" + text
	return text


# ---------------------------------------------------------------- reports and records


def _rows_for_doctype(doctype: str, filters: dict | None, fields: list[str] | None, limit: int):
	frappe.has_permission(doctype, "read", throw=True)
	meta = frappe.get_meta(doctype)
	if not fields:
		fields = ["name"] + [
			f.fieldname
			for f in meta.fields
			if f.in_list_view and f.fieldtype not in frappe.model.no_value_fields
		]
	rows = frappe.get_list(
		doctype,
		filters=filters or {},
		fields=fields,
		order_by="modified desc",
		limit_page_length=limit + 1,
	)
	labels = [meta.get_label(f) if f != "name" else _("ID") for f in fields]
	return labels, [[r.get(f) for f in fields] for r in rows]


def _rows_for_report(report_name: str, filters: dict | None, limit: int):
	from frappe.desk.query_report import get_report_doc, run
	from frappe.flow.tools.builtins import _report_filter_specs

	report = get_report_doc(report_name)  # raises if missing, forbidden or disabled
	if report.report_type == "Report Builder":
		frappe.throw(_("{0} is a Report Builder report: export its DocType instead.").format(report_name))

	specs = _report_filter_specs(report_name)
	defaults = {f["fieldname"]: f["default"] for f in specs if f["default"] not in (None, "")}
	given = (not filters and report.custom_filters) or {**defaults, **(filters or {})}
	data = run(report_name, filters=given, ignore_prepared_report=True, are_default_filters=not filters)

	columns = [c for c in data["columns"] if not c.get("hidden")]
	fieldnames = [c["fieldname"] for c in columns]
	labels = [c.get("label") or c["fieldname"] for c in columns]
	rows = []
	for row in data["result"] or []:
		cells = row if isinstance(row, dict) else dict(zip([c["fieldname"] for c in data["columns"]], row, strict=False))
		rows.append([cells.get(f) for f in fieldnames])
	return labels, rows[: limit + 1]


def _build(payload: dict):
	limit = _max_rows()
	if payload["kind"] == "report":
		labels, rows = _rows_for_report(payload["name"], payload.get("filters"), limit)
	else:
		labels, rows = _rows_for_doctype(payload["name"], payload.get("filters"), payload.get("fields"), limit)
	truncated = len(rows) > limit
	return labels, [[_cell(v) for v in r] for r in rows[:limit]], truncated


def _file_bytes(labels: list[str], rows: list[list], file_format: str, sheet: str) -> bytes:
	if file_format == "csv":
		out = io.StringIO()
		writer = csv.writer(out)
		writer.writerow(labels)
		writer.writerows(rows)
		return out.getvalue().encode("utf-8-sig")  # BOM so Excel opens non-English text correctly
	from frappe.utils.xlsxutils import make_xlsx

	return make_xlsx([labels, *rows], sheet[:31]).getvalue()


# ---------------------------------------------------------------- Insights analysis


def _analysis_query(operations):
	"""An unsaved Insights query for `operations`, after the access and shape checks."""
	from insights.permissions import check_app_permission

	if not check_app_permission():
		frappe.throw(
			_("Analysis queries need an Insights role. Ask your administrator for Insights access."),
			frappe.PermissionError,
		)
	if not isinstance(operations, list) or not operations or not all(isinstance(o, dict) for o in operations):
		frappe.throw(_("`operations` must be a list of operations, the first being a `source`."))
	if operations[0].get("type") != "source":
		frappe.throw(_("The first operation must be a `source`."))

	for index, op in enumerate(operations, 1):
		if op.get("type") not in ANALYSIS_OPERATIONS:
			frappe.throw(
				_("Operation {0} ({1}) is not allowed. Use only: {2}. Raw SQL and scripts are not available.").format(
					index, op.get("type"), ", ".join(sorted(ANALYSIS_OPERATIONS))
				)
			)
		table = op.get("table")
		if op.get("type") in ("source", "join", "union") and (
			not isinstance(table, dict)
			or table.get("type") != "table"
			or table.get("data_source") != ANALYSIS_DATA_SOURCE
		):
			frappe.throw(
				_("Operation {0} ({1}) must read a table of the {2} data source: "
				"{{'type': 'table', 'data_source': '{2}', 'table_name': 'tab<DocType>'}}.").format(
					index, op.get("type"), ANALYSIS_DATA_SOURCE
				)
			)

	return frappe.get_doc(
		{
			"doctype": "Insights Query v3",
			"title": "AI analysis",
			"operations": json.dumps(operations),
			"use_live_connection": 1,
			"is_builder_query": 1,
		}
	)


def _analysis_preview(operations, limit: int):
	from insights.insights.doctype.insights_data_source_v3.ibis_utils import execute_ibis_query
	import ibis.expr.datatypes as dt

	query = _analysis_query(operations)
	ibis_query = query.build()
	decimals = {
		col: ibis_query[col].cast("float64")
		for col in ibis_query.columns
		if isinstance(ibis_query[col].type(), dt.Decimal)
	}
	if decimals:
		ibis_query = ibis_query.mutate(**decimals)

	total = query.count_rows()
	results, _time = execute_ibis_query(
		ibis_query.limit(limit), cache=False, paginate=False, reference_doctype="Insights Query v3"
	)
	columns = list(results.columns)
	rows = [[_cell(v) for v in row] for row in results.itertuples(index=False, name=None)]
	return query, columns, rows, total


def _analysis_file(query, file_format: str) -> bytes:
	import base64

	if not _can_download():
		frappe.throw(_("You are not allowed to download this data. Contact your administrator."), frappe.PermissionError)
	content = query.export_rows("excel" if file_format == "xlsx" else "csv")
	if file_format == "xlsx":
		import openpyxl

		book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(content)))
		sheet = book.active
		for cell in sheet[1]:
			cell.value = _readable(cell.value)
		sheet.freeze_panes = "A2"
		out = io.BytesIO()
		book.save(out)
		return out.getvalue()

	lines = list(csv.reader(io.StringIO(content)))
	if lines:
		lines[0] = [_readable(h) for h in lines[0]]
	out = io.StringIO()
	csv.writer(out).writerows(lines)
	return out.getvalue().encode("utf-8-sig")


def _readable(header) -> str:
	"""net_sales -> Net Sales"""
	return str(header or "").replace("_", " ").strip().title()


def _can_download() -> bool:
	from insights.permissions import can_download

	return bool(can_download())


@tool
def analyze_data(operations: list[dict], limit: int = 50, *, ctx: ToolContext) -> dict[str, Any]:
	"""Answer a question that needs several tables, grouping or calculations, with the database doing the maths.

	Use this instead of reading records and adding them up yourself, whenever the answer needs a join
	(for example invoice lines with their invoice's customer or territory), a sum / count / average per group,
	a percentage of a total, a ratio, or a date calculation. Load the skill `ad-hoc-analysis` first: it has the
	exact format of `operations` and worked examples.
	`operations` is an Insights pipeline: an ordered list of builder operations (source, join, filter_group,
	select, mutate, summarize, order_by, limit, ...) over the "Site DB" data source. Nothing is saved.
	Returns `columns`, `row_count` (all rows the pipeline produces), and up to `limit` rows (max 200). Check the
	result against the question before you answer, and state your assumptions (period, what counts as net sales).
	To give the user the FULL result as a file, call export_to_file with source_type "analysis" and the same operations.
	Needs an Insights role; if the user lacks one, say so.
	"""
	limit = max(1, min(int(limit), PREVIEW_MAX))
	_query, columns, rows, total = _analysis_preview(operations, limit)
	return {"columns": columns, "row_count": total, "shown_rows": len(rows), "rows": rows}


@tool
def export_to_file(
	source_type: Literal["report", "doctype", "analysis"],
	name: str,
	filters: dict | None = None,
	fields: list[str] | None = None,
	file_format: Literal["xlsx", "csv"] = "xlsx",
	operations: list[dict] | None = None,
	*,
	ctx: ToolContext,
) -> dict[str, Any]:
	"""Give the user an Excel (xlsx) or CSV file of data, as a download link they click in the chat.

	Use this whenever the user asks to download, export or get data "as Excel", "as CSV" or "as a file".
	`source_type` is:
	- "report": `name` is a report such as "Sales Register"; `filters` is its filter dict, as for run_report.
	- "doctype": `name` is a DocType such as "Sales Invoice"; `filters` is a read_records style filter dict;
	  `fields` the columns (leave out for the DocType's list-view columns). For plain lists of records.
	- "analysis": for anything you calculated with analyze_data (joins, groups, totals, percentages). Pass the
	  SAME `operations` you ran there, and a short descriptive `name` for the file. The file holds every row
	  of the result, computed by the database, not the preview.
	The file holds every matching row up to the cap, not just a preview, and only what this user may see.

	IMPORTANT: the user can only download the file through `markdown_link`. Your reply MUST contain that
	link, exactly as returned, on its own line (for example "[Download Customer_20261201.xlsx](/api/method/...)").
	A reply without it gives the user nothing to click. Also say how many rows the file has, and mention if
	`truncated` is true (the cap cut it short). The link works for one hour and only for this user.
	Do not paste the full data into the chat as well.
	"""
	payload = {
		"kind": source_type,
		"name": name,
		"filters": filters or None,
		"fields": fields or None,
		"operations": operations or None,
		"format": file_format,
		"user": frappe.session.user,
	}
	truncated = False
	if source_type == "analysis":
		query, labels, _rows, row_count = _analysis_preview(operations, 1)  # runs as the user: surfaces errors now
		if not _can_download():
			frappe.throw(_("You are not allowed to download this data. Contact your administrator."), frappe.PermissionError)
		cap = frappe.db.get_single_value("Insights Settings", "max_export_rows")
		truncated = bool(cap and row_count > cap)
		row_count = min(row_count, cap) if cap else row_count
	else:
		labels, rows, truncated = _build(payload)  # runs as the user: surfaces permission or filter errors now
		row_count = len(rows)

	slug = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "export"
	payload["filename"] = f"{slug}_{now_datetime():%Y%m%d_%H%M}.{file_format}"

	token = secrets.token_urlsafe(24)
	frappe.cache.set_value(f"ai_export:{token}", payload, expires_in_sec=LINK_TTL)
	url = f"/api/method/{DOWNLOAD_METHOD}?token={token}"
	return {
		"markdown_link": f"[Download {payload['filename']}]({url})",
		"reply_instruction": "Your reply must include the markdown_link above, exactly as given, on its own line.",
		"file_name": payload["filename"],
		"row_count": row_count,
		"columns": labels,
		"truncated": truncated,
		"expires_in_minutes": LINK_TTL // 60,
	}


@frappe.whitelist()
def download_export(token: str):
	payload = frappe.cache.get_value(f"ai_export:{token}")
	if not payload:
		frappe.throw(
			_("This download link has expired. Ask the assistant to export it again."),
			frappe.DoesNotExistError,
		)
	if payload["user"] != frappe.session.user:
		frappe.throw(_("This download link belongs to another user."), frappe.PermissionError)

	if payload["kind"] == "analysis":
		content = _analysis_file(_analysis_query(payload["operations"]), payload["format"])
	else:
		labels, rows, _truncated = _build(payload)
		content = _file_bytes(labels, rows, payload["format"], payload["name"])

	frappe.response["filename"] = payload["filename"]
	frappe.response["filecontent"] = content
	frappe.response["type"] = "binary"
