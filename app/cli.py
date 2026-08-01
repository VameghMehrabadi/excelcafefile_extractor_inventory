"""Command-line interface to extract a cafe report file without running the server.

Usage:
    python -m app.cli "C:\\path\\to\\file.xls"
    python -m app.cli "file.xls" --report-type inventory_review
    python -m app.cli "file.xls" --format json
    python -m app.cli "file.xls" --out result.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.extractors.dispatcher import detect_report_type, extract
from app.utils.file_utils import read_rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Extract a cafe Excel/CSV report.")
    parser.add_argument("file", help="Path to the .xlsx/.xls/.csv file")
    parser.add_argument(
        "--report-type",
        choices=["inventory_review", "recipe_bom"],
        default=None,
        help="Force a report type (auto-detected if omitted)",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "both"],
        default="both",
        help="What to print",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Optional path to write the JSON output to",
    )
    parser.add_argument(
        "--dump",
        type=int,
        default=0,
        metavar="N",
        help="Print the first N raw rows (as JSON, normalized) for debugging",
    )
    parser.add_argument(
        "--html",
        default=None,
        metavar="PATH",
        help="Write a viewer-friendly HTML page (open it in your browser)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Include debug fields (detected header row, column mapping) in output",
    )
    args = parser.parse_args(argv)

    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2

    content = path.read_bytes()
    if not content:
        print("ERROR: file is empty", file=sys.stderr)
        return 2

    try:
        rows = read_rows(content, path.name)
    except Exception as exc:
        print(f"ERROR: could not read file: {exc}", file=sys.stderr)
        return 1

    if args.dump:
        from app.utils.persian import normalize_text
        n = min(args.dump, len(rows))
        dumped = []
        for i in range(n):
            dumped.append({
                "row": i,
                "raw": [("" if c is None else str(c)) for c in rows[i]],
                "norm": [normalize_text(c) for c in rows[i]],
            })
        print(json.dumps({"total_rows": len(rows), "rows": dumped},
                        ensure_ascii=False, indent=2))
        return 0

    detected = detect_report_type(rows)
    chosen = args.report_type or detected
    result = extract(rows, report_type=chosen)

    payload = result.to_clean_dict(include_debug=args.debug)
    payload["detected_report_type"] = detected

    if args.html:
        Path(args.html).write_text(_to_html(payload), encoding="utf-8")
        print(f"Wrote HTML to {args.html}  -> open it in your browser")

    if args.out:
        Path(args.out).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Wrote JSON to {args.out}")

    if args.format in ("json", "both"):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.format in ("markdown", "both"):
        print("\n----- MARKDOWN -----\n")
        print(result.markdown)

    return 0


def _to_html(payload: dict) -> str:
    import html
    import json

    meta = payload.get("meta", {})
    # Debug info now lives in payload["debug"] (only when --debug is set).
    clean_meta = meta
    debug_meta = payload.get("debug", {}) or {}

    records = payload.get("records", [])
    warnings = payload.get("warnings", [])

    # Build table columns from records keys (preserve insertion order).
    cols: list[str] = []
    seen = set()
    for rec in records:
        for k in rec.keys():
            if k not in seen:
                seen.add(k)
                cols.append(k)

    def esc(x):
        return html.escape("" if x is None else str(x))

    # Meta rows
    meta_rows = "".join(
        f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in clean_meta.items()
    )
    debug_rows = "".join(
        f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in debug_meta.items()
    )
    warnings_html = "".join(f"<li>{esc(w)}</li>" for w in warnings)

    # Table header
    th = "".join(f"<th>{esc(c)}</th>" for c in cols)

    def render_cell(value):
        if isinstance(value, list) and value and isinstance(value[0], dict):
            # Nested components (recipe report).
            sub_cols = []
            sub_seen = set()
            for item in value:
                for k in item.keys():
                    if k not in sub_seen:
                        sub_seen.add(k)
                        sub_cols.append(k)
            sub_th = "".join(f"<th>{esc(c)}</th>" for c in sub_cols)
            sub_rows = []
            for item in value:
                tds = "".join(f"<td>{esc(item.get(c))}</td>" for c in sub_cols)
                sub_rows.append(f"<tr>{tds}</tr>")
            return (
                f'<table class="sub"><thead><tr>{sub_th}</tr></thead>'
                f'<tbody>{"".join(sub_rows)}</tbody></table>'
            )
        return esc(value)

    # Table body
    body = []
    for rec in records:
        tds = "".join(f"<td>{render_cell(rec.get(c))}</td>" for c in cols)
        body.append(f"<tr>{tds}</tr>")
    body_html = "\n".join(body)

    json_text = esc(json.dumps(payload, ensure_ascii=False, indent=2))

    return f"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<title>خروجی استخراج گزارش کافه</title>
<style>
  body {{ font-family: Tahoma, Vazirmatn, sans-serif; margin: 24px; background:#f7f7f9; color:#222; }}
  h1 {{ font-size: 20px; }}
  h2 {{ font-size: 16px; margin-top: 28px; border-bottom: 2px solid #ddd; padding-bottom:4px; }}
  table {{ border-collapse: collapse; width: 100%; background:#fff; font-size: 13px; }}
  th, td {{ border: 1px solid #ddd; padding: 6px 8px; text-align: right; white-space: nowrap; }}
  th {{ background: #f0f3f7; position: sticky; top: 0; }}
  tr:nth-child(even) td {{ background: #fafbfc; }}
  .meta th {{ width: 200px; }}
  table.sub {{ margin: 4px 0; font-size: 12px; }}
  table.sub th {{ background: #eef; }}
  pre {{ background:#1e1e2e; color:#e0e0e0; padding:14px; border-radius:8px; overflow:auto; font-size:12px; }}
  .warn {{ background:#fff3cd; padding:10px 14px; border-radius:6px; }}
  .tabs button {{ padding:8px 14px; cursor:pointer; }}
  .tab {{ display:none; }}
  .tab.active {{ display:block; }}
</style>
</head>
<body>
<h1>خروجی استخراج گزارش کافه</h1>
<p>نوع گزارش: <b>{esc(payload.get('report_type'))}</b>
&nbsp;|&nbsp; نوع تشخیص‌داده‌شده: <b>{esc(payload.get('detected_report_type'))}</b>
&nbsp;|&nbsp; تعداد رکوردها: <b>{esc(payload.get('count'))}</b></p>

{('<div class="warn"><b>هشدارها:</b><ul>' + warnings_html + '</ul></div>') if warnings else ''}

<h2>متادیتا</h2>
<table class="meta">{meta_rows}{debug_rows}</table>

<h2>رکوردها</h2>
<div class="tabs">
  <button onclick="showTab('table')">جدول</button>
  <button onclick="showTab('json')">JSON</button>
</div>
<div id="tab-table" class="tab active">
  <table><thead><tr>{th}</tr></thead><tbody>{body_html}</tbody></table>
</div>
<div id="tab-json" class="tab">
  <pre>{json_text}</pre>
</div>

<script>
function showTab(id) {{
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
}}
</script>
</body>
</html>"""


if __name__ == "__main__":
    raise SystemExit(main())
