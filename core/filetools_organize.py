"""File organization & Data processingTools —— categoryArchive/batch rename/deduplication/ETL//"""

import os
import re
import json
import csv
import io
import hashlib
import datetime
import shutil
from typing import Optional

from core.tools import register_tool


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def _get_file_category(ext: str) -> str:
    """nameReturnFilecategory"""
    ext = ext.lower()
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp", ".svg", ".ico"):
        return "Image"
    if ext in (".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".pdf", ".txt", ".md", ".csv"):
        return "Document"
    if ext in (".mp4", ".avi", ".mov", ".wmv", ".flv", ".mkv", ".webm", ".mpg", ".mpeg"):
        return ""
    if ext in (".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"):
        return ""
    if ext in (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"):
        return "Archive"
    if ext in (".py", ".js", ".ts", ".java", ".cpp", ".c", ".h", ".go", ".rs", ".php", ".rb", ".swift"):
        return "code"
    if ext in (".exe", ".msi", ".dll", ".deb", ".rpm", ".appimage"):
        return "ExecuteFile"
    return "Other"


# ═══════════════════════════════════════════════════════════════
# Tools: Filecategorize
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="organize_files",
    description="Type/Date/SizecategoryFilecategoryFolderin, supportnamegroupor",
    parameters={
        "source_dir": {"type": "string", "description": "FolderPath"},
        "mode": {
            "type": "string",
            "description": "categoryMode: type(FileType), date(yearmonth), size(Size), flat(columncategory)",
        },
        "preview": {
            "type": "boolean",
            "description": "Mode(displaycategoryResultmove file),  false",
        },
        "recursive": {
            "type": "boolean",
            "description": "yesnoprocessFolder,  false",
        },
    },
    category="filesystem",
    timeout=120,
)
def organize_files(source_dir: str = "", mode: str = "type", preview: bool = False, recursive: bool = False) -> str:
    from core.path_policy import check_path, default_browse_path
    if not source_dir:
        source_dir = default_browse_path()
    source_dir, err = check_path(source_dir, must_exist=True, must_be_dir=True)
    if err:
        return err

    if not os.path.isdir(source_dir):
        return f"Error: folder does not exist'{source_dir}'"

    # collect files
    files = []
    if recursive:
        for root, dirs, fnames in os.walk(source_dir):
            for fn in fnames:
                files.append(os.path.join(root, fn))
    else:
        for fn in os.listdir(source_dir):
            fp = os.path.join(source_dir, fn)
            if os.path.isfile(fp):
                files.append(fp)

    if not files:
        return "Foldercontains no files"

    files.sort()

    # category
    categorized = {}
    for fp in files:
        try:
            stat = os.stat(fp)
            ext = os.path.splitext(fp)[1].lower()
            fname = os.path.basename(fp)
            mtime = datetime.datetime.fromtimestamp(stat.st_mtime)
            size = stat.st_size
        except Exception:
            continue

        if mode == "type":
            cat = _get_file_category(ext)
        elif mode == "date":
            cat = mtime.strftime("%Yyear%mmonth")
        elif mode == "size":
            if size < 100 * 1024:
                cat = "100KB"
            elif size < 1024 * 1024:
                cat = "100KB~1MB"
            elif size < 100 * 1024 * 1024:
                cat = "1MB~100MB"
            else:
                cat = "100MB"
        else:  # flat
            cat = _get_file_category(ext)

        categorized.setdefault(cat, []).append(fp)

    # OutputResult
    lines = [f"📂 Folder: {source_dir}", f"Mode: {mode} | total {len(files)} files |  {len(categorized)} category\n"]

    for cat in sorted(categorized):
        items = categorized[cat]
        total_size = sum(os.path.getsize(f) for f in items if os.path.isfile(f))
        lines.append(f"── {cat} ({len(items)} , {_format_size(total_size)}) ──")
        for fp in items:
            fname = os.path.basename(fp)
            fsize = _format_size(os.path.getsize(fp))
            lines.append(f"  📄 {fname} ({fsize})")
        lines.append("")

    if not preview and mode != "flat":
        # Actualmove file
        moved = 0
        for cat in sorted(categorized):
            target_dir = os.path.join(source_dir, cat)
            os.makedirs(target_dir, exist_ok=True)

            for fp in categorized[cat]:
                # such asFileinTarget, 
                if os.path.dirname(fp) == target_dir:
                    continue
                try:
                    dest = os.path.join(target_dir, os.path.basename(fp))
                    # duplicate-name handling
                    if os.path.exists(dest):
                        base, ext = os.path.splitext(os.path.basename(fp))
                        counter = 1
                        while os.path.exists(os.path.join(target_dir, f"{base}_{counter}{ext}")):
                            counter += 1
                        dest = os.path.join(target_dir, f"{base}_{counter}{ext}")
                    shutil.move(fp, dest)
                    moved += 1
                except Exception as e:
                    lines.append(f"  ❌ move failed: {os.path.basename(fp)} - {str(e)[:60]}")

        lines.append(f"\n✅ moved {moved} filescategoryFolder")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# Tools: batch rename
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="rename_files",
    description="batch renameFile, supportprefix/, , , ",
    parameters={
        "directory": {"type": "string", "description": "renameFileinFolderPath"},
        "pattern": {
            "type": "string",
            "description": "operationMode: prefix(prefix), suffix(), replace(), regex(), number()",
        },
        "value": {
            "type": "string",
            "description": "Modeparameter: prefix/suffix yes, replace yes |, regex yes |, number yes prefix",
        },
        "ext_filter": {
            "type": "string",
            "description": "name(processTypeFile), such as .txt,.md oremptyprocess",
        },
        "preview": {
            "type": "boolean",
            "description": "Mode(displayrenameResultActualExecute),  true",
        },
        "start_from": {
            "type": "integer",
            "description": "( number Mode),  1",
        },
    },
    category="filesystem",
    timeout=60,
)
def rename_files(directory: str = "", pattern: str = "prefix", value: str = "",
                 ext_filter: str = "", preview: bool = True, start_from: int = 1) -> str:
    from core.path_policy import check_path, default_browse_path
    if not directory:
        directory = default_browse_path()
    directory, err = check_path(directory, must_exist=True, must_be_dir=True)
    if err:
        return err

    if not os.path.isdir(directory):
        return f"Error: folder does not exist'{directory}'"

    # collect files
    all_files = []
    for fn in sorted(os.listdir(directory)):
        fp = os.path.join(directory, fn)
        if not os.path.isfile(fp):
            continue
        # name
        if ext_filter:
            allowed = [e.strip().lower() for e in ext_filter.split(",")]
            if os.path.splitext(fn)[1].lower() not in allowed:
                continue
        all_files.append(fn)

    if not all_files:
        return "itemsFile"

    # generateFilename
    renamed = []
    for i, fn in enumerate(all_files):
        base, ext = os.path.splitext(fn)
        new_name = fn  # 

        try:
            if pattern == "prefix":
                new_name = value + fn
            elif pattern == "suffix":
                new_name = base + value + ext
            elif pattern == "replace":
                if "|" in value:
                    old_text, new_text = value.split("|", 1)
                    new_name = fn.replace(old_text, new_text)
                else:
                    return "Error: replace ModeFormat |"
            elif pattern == "regex":
                if "|" in value:
                    reg, repl = value.split("|", 1)
                    new_name = re.sub(reg, repl, fn)
                else:
                    return "Error: regex ModeFormat Table|"
            elif pattern == "number":
                num = start_from + i
                digits = len(str(start_from + len(all_files) - 1))
                prefix_text = value
                new_name = f"{prefix_text}{num:0{digits}d}{ext}"
            else:
                return f"Error: UnknownMode'{pattern}', support prefix/suffix/replace/regex/number"
        except re.error as e:
            return f"TableError: {e}"
        except Exception as e:
            renamed.append((fn, new_name, f"❌ {str(e)[:60]}"))
            continue

        if fn != new_name:
            renamed.append((fn, new_name, ""))

    if not renamed:
        return "Filename, "

    lines = [f"📝 batch rename - {pattern}Mode", f"Folder: {directory}", f"matchFile: {len(all_files)}  | name: {len(renamed)} \n"]

    for old_name, new_name, err in renamed:
        status = err if err else "✅"
        lines.append(f"  {old_name}  →  {new_name}  {status}")

    if not preview and not any(err for _, _, err in renamed):
        actual_move = 0
        for old_name, new_name, err in renamed:
            if err:
                continue
            try:
                old_path = os.path.join(directory, old_name)
                new_path = os.path.join(directory, new_name)
                if os.path.exists(new_path):
                    base, ext = os.path.splitext(new_name)
                    counter = 1
                    while os.path.exists(os.path.join(directory, f"{base}_{counter}{ext}")):
                        counter += 1
                    new_path = os.path.join(directory, f"{base}_{counter}{ext}")
                os.rename(old_path, new_path)
                actual_move += 1
            except Exception as e:
                lines.append(f"  ❌ renamefailed: {old_name} - {str(e)[:60]}")
        lines.append(f"\n✅ rename {actual_move} files")

    if preview:
        lines.append(f"\n💡 Mode, ActualExecute.confirmSettings preview=false row")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# Tools: Filededuplication
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="deduplicate_files",
    description="DeleteFile( MD5 ), supportnamematch",
    parameters={
        "directory": {"type": "string", "description": "Folder path to scan"},
        "action": {
            "type": "string",
            "description": "operation: scan(column), delete(DeleteFile, ), move_to()",
        },
        "move_dir": {
            "type": "string",
            "description": "FileTarget( move_to Mode)",
        },
        "fuzzy_name": {
            "type": "boolean",
            "description": "yesnoFilenamematch(such as (1).docx and .docx),  true",
        },
    },
    category="filesystem",
    timeout=120,
)
def deduplicate_files(directory: str = "", action: str = "scan",
                      move_dir: str = "", fuzzy_name: bool = True) -> str:
    from core.path_policy import check_path, default_browse_path
    if not directory:
        directory = default_browse_path()
    directory, err = check_path(directory, must_exist=True, must_be_dir=True)
    if err:
        return err

    if not os.path.isdir(directory):
        return f"Error: folder does not exist'{directory}'"

    # File
    all_files = []
    for root, dirs, fnames in os.walk(directory):
        for fn in fnames:
            fp = os.path.join(root, fn)
            try:
                stat = os.stat(fp)
                all_files.append({
                    "path": fp,
                    "name": fn,
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                })
            except Exception:
                pass

    if not all_files:
        return "Foldercontains no files"

    # Sizegroup()
    size_groups = {}
    for f in all_files:
        size_groups.setdefault(f["size"], []).append(f)

    # SizeFile MD5
    md5_groups = {}
    fuzzy_groups = {}
    for size, files in size_groups.items():
        if len(files) < 2:
            continue
        for f in files:
            try:
                md5 = hashlib.md5()
                with open(f["path"], "rb") as fp:
                    for chunk in iter(lambda: fp.read(8192), b""):
                        md5.update(chunk)
                f["md5"] = md5.hexdigest()
                md5_groups.setdefault(md5.hexdigest(), []).append(f)
            except Exception:
                pass

    #  MD5 
    exact_dupes = {k: v for k, v in md5_groups.items() if len(v) > 1}

    # namematch
    fuzzy_dupes = []
    if fuzzy_name:
        for f in all_files:
            base = os.path.splitext(f["name"])[0]
            # match "(1)" or "_1" or " - copy" category
            fuzzy_base = re.sub(r"[\s\-_]*\(?\d+\)?$|[\s\-_]*copy[\s\-_]*$", "", base).strip().lower()
            if fuzzy_base:
                f["fuzzy_key"] = fuzzy_base

        fuzzy_map = {}
        for f in all_files:
            if "fuzzy_key" not in f:
                continue
            fuzzy_map.setdefault(f["fuzzy_key"], []).append(f)
        fuzzy_dupes = {k: v for k, v in fuzzy_map.items() if len(v) > 1 and k != ""}

    # OutputResult
    lines = [f"🔍 Filededuplication", f"Folder: {directory}", f"File: {len(all_files)} \n"]

    if exact_dupes:
        lines.append(f"📊 MD5 group: {len(exact_dupes)} group")
        total_saved = 0
        for md5, files in sorted(exact_dupes.items()):
            size = _format_size(files[0]["size"])
            lines.append(f"\n  ── MD5: {md5[:12]}... ({size}, {len(files)} files) ──")
            for i, f in enumerate(files):
                keep = " ✅ " if i == 0 else " ❌ Delete"
                mtime = datetime.datetime.fromtimestamp(f["mtime"]).strftime("%Y-%m-%d %H:%M")
                lines.append(f"    {f['name']}{keep}")
                if i > 0:
                    total_saved += f["size"]
            lines.append(f"  empty: {_format_size(total_saved)}")
    else:
        lines.append("✅  MD5 File")

    if fuzzy_dupes and fuzzy_name:
        lines.append(f"\n📊 namegroup: {len(fuzzy_dupes)} group")
        for key, files in sorted(fuzzy_dupes.items()):
            if len(files) < 2:
                continue
            lines.append(f"\n  ── name: {key} ({len(files)} ) ──")
            for f in files:
                lines.append(f"    {f['name']} ({_format_size(f['size'])})")

    # Executeoperation
    if action == "delete" and exact_dupes:
        deleted = 0
        saved = 0
        for md5, files in exact_dupes.items():
            for i, f in enumerate(files):
                if i == 0:
                    continue  # first
                try:
                    os.remove(f["path"])
                    deleted += 1
                    saved += f["size"]
                except Exception as e:
                    lines.append(f"\n  ❌ Delete failed: {f['name']} - {str(e)[:60]}")
        lines.append(f"\n✅ Deleted {deleted} File,  {_format_size(saved)} empty")

    elif action == "move_to" and exact_dupes and move_dir:
        move_dir, err = check_path(move_dir)
        if err:
            return err
        os.makedirs(move_dir, exist_ok=True)
        moved = 0
        for md5, files in exact_dupes.items():
            for i, f in enumerate(files):
                if i == 0:
                    continue
                try:
                    dest = os.path.join(move_dir, f["name"])
                    if os.path.exists(dest):
                        base, ext = os.path.splitext(f["name"])
                        c = 1
                        while os.path.exists(os.path.join(move_dir, f"{base}_{c}{ext}")):
                            c += 1
                        dest = os.path.join(move_dir, f"{base}_{c}{ext}")
                    shutil.move(f["path"], dest)
                    moved += 1
                except Exception as e:
                    lines.append(f"\n  ❌ move failed: {f['name']} - {str(e)[:60]}")
        lines.append(f"\n✅ moved {moved} File {move_dir}")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# Tools: ETL Data processingpipeline
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="etl_pipeline",
    description="ETL Data processingpipeline: Fileextractdata→process→OutputResult, supportoperation",
    parameters={
        "source": {"type": "string", "description": "data: File pathordataContent"},
        "steps": {
            "type": "string",
            "description": "processSteps(JSON countgroup), : {\"op\":\"operation\",\"params\":{}}.support filter,  sort, group group,  aggregate, columnoperation columns, deduplication distinct, Empty valueprocess fillna, Type cast",
        },
        "output_format": {
            "type": "string",
            "description": "OutputFormat: table(Table), json, csv, xlsx,  table",
        },
        "output_path": {
            "type": "string",
            "description": "OutputFile path( xlsx/csv Format)",
        },
    },
    category="data",
    timeout=60,
)
def etl_pipeline(source: str = "", steps: str = "",
                 output_format: str = "table", output_path: str = "") -> str:
    """Execute ETL Data processingpipeline"""
    import ast
    import statistics as stats_mod

    # ---- 1. Extract: Readdata ----
    rows = []
    if os.path.isfile(source):
        ext = os.path.splitext(source)[1].lower()
        try:
            if ext == ".csv":
                with open(source, "r", encoding="utf-8") as f:
                    rows = list(csv.reader(f))
            elif ext == ".xlsx":
                from openpyxl import load_workbook
                wb = load_workbook(source, read_only=True, data_only=True)
                ws = wb.active
                rows = [[str(c) if c is not None else "" for c in row] for row in ws.iter_rows(values_only=True)]
            elif ext == ".json":
                with open(source, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and data:
                        if isinstance(data[0], dict):
                            headers = list(data[0].keys())
                            rows = [headers] + [[str(r.get(h, "")) for h in headers] for r in data]
                        else:
                            rows = [["value"]] + [[str(v)] for v in data]
            else:
                with open(source, "r", encoding="utf-8") as f:
                    text = f.read()
                    rows = [line.split(",") for line in text.strip().split("\n") if line.strip()]
        except Exception as e:
            return f"Readdatafailed: {e}"
    else:
        for line in source.strip().split("\n"):
            line = line.strip()
            if line:
                rows.append([c.strip() for c in line.split(",")])

    if not rows or len(rows) < 1:
        return "dataempty"

    headers = rows[0] if rows else []
    data_rows = rows[1:] if len(rows) > 1 else []

    # ---- 2. Transform: ExecuteprocessSteps ----
    if steps:
        try:
            step_list = json.loads(steps) if isinstance(steps, str) else steps
        except json.JSONDecodeError:
            return "Error: steps parameteryes JSON countgroup"

        for step in step_list:
            op = step.get("op", "")
            params = step.get("params", {})

            try:
                if op == "filter":
                    col = params.get("column", 0)
                    op_fn = params.get("op", "eq")
                    val = params.get("value", "")
                    col_idx = _resolve_col(col, headers)

                    new_rows = []
                    for r in data_rows:
                        cell = r[col_idx] if col_idx < len(r) else ""
                        try:
                            cell_num = float(cell.replace(",", "").replace("¥", "").replace("$", ""))
                            val_num = float(val)
                            if op_fn == "gt" and cell_num > val_num: new_rows.append(r)
                            elif op_fn == "lt" and cell_num < val_num: new_rows.append(r)
                            elif op_fn == "ge" and cell_num >= val_num: new_rows.append(r)
                            elif op_fn == "le" and cell_num <= val_num: new_rows.append(r)
                            elif op_fn == "eq" and cell_num == val_num: new_rows.append(r)
                            elif op_fn == "ne" and cell_num != val_num: new_rows.append(r)
                            else: pass
                        except (ValueError, IndexError):
                            if op_fn == "eq" and cell == val: new_rows.append(r)
                            elif op_fn == "ne" and cell != val: new_rows.append(r)
                            elif op_fn == "contains" and val in cell: new_rows.append(r)
                            elif op_fn == "not_contains" and val not in cell: new_rows.append(r)
                            else: pass
                    data_rows = new_rows

                elif op == "sort":
                    col = params.get("column", 0)
                    desc = params.get("desc", False)
                    col_idx = _resolve_col(col, headers)
                    data_rows.sort(key=lambda r: _sort_key(r, col_idx), reverse=desc)

                elif op == "distinct":
                    seen = set()
                    new_rows = []
                    for r in data_rows:
                        key = tuple(r)
                        if key not in seen:
                            seen.add(key)
                            new_rows.append(r)
                    data_rows = new_rows

                elif op == "columns":
                    cols = params.get("columns", [])
                    indices = [_resolve_col(c, headers) for c in cols]
                    if indices:
                        headers = [headers[i] for i in indices]
                        data_rows = [[r[i] for i in indices] for r in data_rows]

                elif op == "fillna":
                    col = params.get("column", 0)
                    fill_val = params.get("value", "")
                    col_idx = _resolve_col(col, headers)
                    for r in data_rows:
                        if col_idx < len(r) and (r[col_idx] == "" or r[col_idx] is None):
                            r[col_idx] = str(fill_val)

                elif op == "aggregate":
                    col = params.get("column", 0)
                    agg_fn = params.get("function", "count")
                    col_idx = _resolve_col(col, headers)
                    values = []
                    for r in data_rows:
                        try:
                            v = float(r[col_idx].replace(",", "").replace("¥", "").replace("$", ""))
                            values.append(v)
                        except (ValueError, IndexError):
                            pass

                    aggs = {"sum": sum(values), "avg": stats_mod.mean(values) if values else 0,
                            "max": max(values) if values else 0, "min": min(values) if values else 0,
                            "count": len(values), "std": stats_mod.stdev(values) if len(values) > 1 else 0}
                    agg_name = params.get("name", f"{agg_fn}_{col}")

                    # row
                    result_row = [""] * len(headers)
                    if isinstance(col, str) and col in headers:
                        result_col = _resolve_col(col, headers)
                        result_row[result_col] = aggs.get(agg_fn, "")
                    elif isinstance(col, int) and col < len(headers):
                        result_row[col] = aggs.get(agg_fn, "")
                    else:
                        result_row[0] = str(aggs.get(agg_fn, ""))
                    data_rows.append(result_row)

                elif op == "group":
                    by_col = params.get("by", 0)
                    agg_col = params.get("agg_column", 1)
                    agg_fn = params.get("function", "sum")
                    by_idx = _resolve_col(by_col, headers)
                    agg_idx = _resolve_col(agg_col, headers)

                    groups = {}
                    for r in data_rows:
                        key = r[by_idx] if by_idx < len(r) else ""
                        val = 0
                        try:
                            val = float(r[agg_idx].replace(",", "").replace("¥", "").replace("$", ""))
                        except (ValueError, IndexError):
                            val = 0
                        groups.setdefault(key, []).append(val)

                    result_rows = []
                    for key, vals in groups.items():
                        if agg_fn == "sum": res = sum(vals)
                        elif agg_fn == "avg": res = stats_mod.mean(vals)
                        elif agg_fn == "max": res = max(vals)
                        elif agg_fn == "min": res = min(vals)
                        elif agg_fn == "count": res = len(vals)
                        else: res = sum(vals)
                        result_rows.append([key, str(round(res, 2))])

                    # Headeranddata
                    if by_idx < len(headers) and agg_idx < len(headers):
                        headers = [headers[by_idx], f"{agg_fn}({headers[agg_idx]})"]
                    else:
                        headers = ["group", f"{agg_fn}"]
                    data_rows = result_rows

            except Exception as e:
                return f"Steps [{op}] Execution failed: {str(e)[:200]}"

    # ---- 3. Load: OutputResult ----
    if output_format == "json":
        result_list = []
        for r in data_rows:
            row_dict = {}
            for i, h in enumerate(headers):
                row_dict[h] = r[i] if i < len(r) else ""
            result_list.append(row_dict)
        return json.dumps(result_list, ensure_ascii=False, indent=2)

    elif output_format in ("csv", "xlsx"):
        if output_format == "csv":
            if not output_path:
                output_path = os.path.expanduser("~\\Desktop\\etl_output.csv")
            with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(data_rows)
            return f"✅ CSV Saved: {output_path} ({len(data_rows)} row)"

        else:  # xlsx
            if not output_path:
                output_path = os.path.expanduser("~\\Desktop\\etl_output.xlsx")
            try:
                from openpyxl import Workbook
                wb = Workbook()
                ws = wb.active
                ws.title = "ETLResult"
                ws.append(headers)
                for r in data_rows:
                    ws.append(r)
                wb.save(output_path)
                return f"✅ Excel Saved: {output_path} ({len(data_rows)} row)"
            except ImportError:
                return "Error:  openpyxl "

    else:  # table
        lines = []
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for r in data_rows:
            line = []
            for i, h in enumerate(headers):
                line.append(r[i] if i < len(r) else "")
            lines.append("| " + " | ".join(line) + " |")
        lines.insert(0, f"📊 ETL processResult ({len(data_rows)} row)")
        return "\n".join(lines)


def _resolve_col(col, headers):
    """Column nameorColumn numbercolumn"""
    if isinstance(col, str) and col.isdigit():
        return int(col)
    if isinstance(col, str):
        col_lower = col.lower()
        for i, h in enumerate(headers):
            if col_lower in h.lower():
                return i
        return 0
    return int(col) if col < len(headers) else 0


def _sort_key(row, col_idx):
    """keycount(countprefer, textfallback)"""
    if col_idx < len(row):
        try:
            return (0, float(row[col_idx].replace(",", "").replace("¥", "").replace("$", "")))
        except (ValueError, IndexError):
            return (1, row[col_idx])
    return (1, "")


# ═══════════════════════════════════════════════════════════════
# Tools: Data cleaning
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="clean_data",
    description="data: processEmpty value, Format, , empty, row",
    parameters={
        "source": {"type": "string", "description": "data: File path(CSV/Excel)orCSVtext"},
        "operations": {
            "type": "string",
            "description": "operation, : trim(empty), fillna(Empty value), dropna(Deleteemptyrow), dedup(deduplicationrow), strip_punctuation(), lowercase(), uppercase(), normalize_whitespace(empty)",
        },
        "fill_value": {
            "type": "string",
            "description": "Empty value,  fillna operation,  'N/A'",
        },
        "columns": {
            "type": "string",
            "description": "operationcolumn, Column nameorColumn number(Default allcolumn)",
        },
        "output_format": {
            "type": "string",
            "description": "OutputFormat: table, json, csv,  table",
        },
    },
    category="data",
    timeout=30,
)
def clean_data(source: str = "", operations: str = "trim",
               fill_value: str = "N/A", columns: str = "",
               output_format: str = "table") -> str:
    rows = []
    if os.path.isfile(source):
        ext = os.path.splitext(source)[1].lower()
        try:
            if ext == ".csv":
                with open(source, "r", encoding="utf-8") as f:
                    rows = list(csv.reader(f))
            elif ext == ".xlsx":
                from openpyxl import load_workbook
                wb = load_workbook(source, read_only=True, data_only=True)
                ws = wb.active
                rows = [[str(c) if c is not None else "" for c in row] for row in ws.iter_rows(values_only=True)]
            else:
                return f"Unsupported file type: {ext}"
        except Exception as e:
            return f"Failed to read file: {e}"
    else:
        for line in source.strip().split("\n"):
            line = line.strip()
            if line:
                rows.append([c.strip() for c in line.split(",")])

    if not rows:
        return "No data"

    headers = rows[0]
    data_rows = rows[1:]
    if not data_rows:
        return "Header, No datarow"

    # operationcolumn
    if columns:
        col_indices = []
        for c in columns.split(","):
            c = c.strip()
            if c.isdigit():
                col_indices.append(int(c))
            else:
                for i, h in enumerate(headers):
                    if c.lower() in h.lower():
                        col_indices.append(i)
        col_indices = list(set(col_indices))
    else:
        col_indices = list(range(len(headers)))

    ops = [o.strip().lower() for o in operations.split(",") if o.strip()]

    summary = []
    original_count = len(data_rows)

    for op in ops:
        if op == "trim":
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r):
                        r[ci] = r[ci].strip()
            summary.append(f"trim:  {len(col_indices)} columnempty")

        elif op == "fillna":
            filled = 0
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r) and (r[ci] == "" or r[ci] is None):
                        r[ci] = fill_value
                        filled += 1
            summary.append(f"fillna:  {filled} Empty value")

        elif op == "dropna":
            new_rows = []
            dropped = 0
            for r in data_rows:
                is_empty = all(ci < len(r) and (r[ci] == "" or r[ci] is None) for ci in col_indices)
                if is_empty:
                    dropped += 1
                else:
                    new_rows.append(r)
            data_rows = new_rows
            summary.append(f"dropna: Delete {dropped} emptyrow")

        elif op == "dedup":
            seen = set()
            new_rows = []
            duped = 0
            for r in data_rows:
                key = tuple(r[ci] if ci < len(r) else "" for ci in col_indices)
                if key in seen:
                    duped += 1
                else:
                    seen.add(key)
                    new_rows.append(r)
            data_rows = new_rows
            summary.append(f"dedup: deduplication {duped} row")

        elif op == "lowercase":
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r):
                        r[ci] = r[ci].lower()
            summary.append(f"lowercase: {len(col_indices)} column")

        elif op == "uppercase":
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r):
                        r[ci] = r[ci].upper()
            summary.append(f"uppercase: {len(col_indices)} column")

        elif op == "strip_punctuation":
            import string
            punct = string.punctuation + ", ., ; : ?!"#$%&'()*+, -./: ; <=>?@[\]^_`{|}~()"""
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r):
                        r[ci] = r[ci].strip(punct)
            summary.append(f"strip_punctuation: ")

        elif op == "normalize_whitespace":
            for r in data_rows:
                for ci in col_indices:
                    if ci < len(r):
                        r[ci] = re.sub(r"\s+", " ", r[ci]).strip()
            summary.append(f"normalize_whitespace: empty")

    # Output
    summary_str = f"first {original_count} row →  {len(data_rows)} row\n" + "\n".join(f"  ✅ {s}" for s in summary)

    if output_format == "json":
        result = []
        for r in data_rows:
            d = {}
            for i, h in enumerate(headers):
                d[h] = r[i] if i < len(r) else ""
            result.append(d)
        return f"{summary_str}\n\n{json.dumps(result, ensure_ascii=False, indent=2)}"

    elif output_format == "csv":
        output = io.StringIO()
        w = csv.writer(output)
        w.writerow(headers)
        w.writerows(data_rows)
        return f"{summary_str}\n\n{output.getvalue()}"

    else:
        lines = [f"🧹 Data cleaningResult\n{summary_str}\n"]
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for r in data_rows[:50]:
            lines.append("| " + " | ".join(r[i] if i < len(r) else "" for i in range(len(headers))) + " |")
        if len(data_rows) > 50:
            lines.append(f"\n... showing only first 50 rows, total {len(data_rows)} row")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# Tools: Format
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="convert_data",
    description="dataFormat: CSV ↔ Excel ↔ JSON ↔ HTML Table",
    parameters={
        "source": {"type": "string", "description": "File path(support .csv/.xlsx/.json)ordata"},
        "target_format": {
            "type": "string",
            "description": "TargetFormat: csv, xlsx, json, html",
        },
        "output_path": {
            "type": "string",
            "description": "OutputFile path(Save to Desktop by default)",
        },
    },
    category="data",
    timeout=30,
)
def convert_data(source: str = "", target_format: str = "csv", output_path: str = "") -> str:
    rows = []
    source_is_file = os.path.isfile(source)

    if source_is_file:
        ext = os.path.splitext(source)[1].lower()
        try:
            if ext == ".csv":
                with open(source, "r", encoding="utf-8") as f:
                    rows = list(csv.reader(f))
            elif ext == ".xlsx":
                from openpyxl import load_workbook
                wb = load_workbook(source, read_only=True, data_only=True)
                ws = wb.active
                rows = [[str(c) if c is not None else "" for c in row] for row in ws.iter_rows(values_only=True)]
            elif ext == ".json":
                with open(source, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list) and data and isinstance(data[0], dict):
                    headers = list(data[0].keys())
                    rows = [headers] + [[str(r.get(h, "")) for h in headers] for r in data]
                elif isinstance(data, dict):
                    headers = list(data.keys())
                    rows = [headers] + [[str(v) for v in data.values()]]
                else:
                    return "support JSON Format"
            else:
                return f"Unsupported file type: {ext}"
        except Exception as e:
            return f"Failed to read file: {e}"
    else:
        for line in source.strip().split("\n"):
            line = line.strip()
            if line:
                rows.append([c.strip() for c in line.split(",")])

    if not rows:
        return "No data"

    headers = rows[0]
    data_rows = rows[1:]

    if not output_path and source_is_file:
        base = os.path.splitext(source)[0]
        output_path = f"{base}.{target_format}"
    elif not output_path:
        output_path = os.path.expanduser(f"~\\Desktop\\converted.{target_format}")

    try:
        if target_format == "csv":
            output_path = os.path.splitext(output_path)[0] + ".csv"
            with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(headers)
                w.writerows(data_rows)
            return f"✅ CSV Saved: {output_path} ({len(data_rows)} row)"

        elif target_format == "xlsx":
            output_path = os.path.splitext(output_path)[0] + ".xlsx"
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill
            wb = Workbook()
            ws = wb.active
            ws.title = "data"
            # Header
            header_font = Font(bold=True, color="FFFFFF", size=11)
            header_fill = PatternFill(start_color="4F6EF7", end_color="4F6EF7", fill_type="solid")
            for j, h in enumerate(headers, 1):
                cell = ws.cell(row=1, column=j, value=h)
                cell.font = header_font
                cell.fill = header_fill
            # data
            for i, r in enumerate(data_rows, 2):
                for j, v in enumerate(r, 1):
                    ws.cell(row=i, column=j, value=v)
            wb.save(output_path)
            return f"✅ Excel Saved: {output_path} ({len(data_rows)} row)"

        elif target_format == "json":
            output_path = os.path.splitext(output_path)[0] + ".json"
            result = []
            for r in data_rows:
                d = {}
                for i, h in enumerate(headers):
                    d[h] = r[i] if i < len(r) else ""
                result.append(d)
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            return f"✅ JSON Saved: {output_path} ({len(data_rows)} items)"

        elif target_format == "html":
            output_path = os.path.splitext(output_path)[0] + ".html"
            html = ['<!DOCTYPE html><html><meta charset="utf-8"><body>']
            html.append('<table border="1" cellpadding="6" style="border-collapse:collapse;width:100%;font-family:sans-serif">')
            html.append("<thead><tr>" + "".join(f"<th style='background:#4F6EF7;color:#fff'>{h}</th>" for h in headers) + "</tr></thead>")
            html.append("<tbody>")
            for i, r in enumerate(data_rows):
                bg = " style='background:#f5f5f5'" if i % 2 == 0 else ""
                html.append(f"<tr{bg}>" + "".join(f"<td>{r[j] if j < len(r) else ''}</td>" for j in range(len(headers))) + "</tr>")
            html.append("</tbody></table></body></html>")
            with open(output_path, "w", encoding="utf-8") as f:
                f.write("\n".join(html))
            return f"✅ HTML Saved: {output_path} ({len(data_rows)} row)"

        else:
            return f"supportTargetFormat: {target_format}"

    except ImportError as e:
        return f": {e}"
    except Exception as e:
        return f"failed: {str(e)[:200]}"
