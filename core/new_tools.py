"""extended tool set —— codeExecute, Filebrowse, Knowledge Base, Documentgenerate, Data processing"""

import os
import sys
import csv
import io
import json
import re
import datetime
import statistics
import tempfile
import subprocess
from pathlib import Path
from typing import Optional

from core.tools import register_tool
from core.path_policy import (
    check_path,
    default_browse_path,
    list_allowed_directories as _list_allowed_directories,
    run_code_sandbox_preamble,
)

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
from core.document.parser import parse_document, is_supported, get_file_metadata
from core.document.indexer import get_indexer
from core.rag.vector_store import get_vector_store
from core.database.db import get_db


# ═══════════════════════════════════════════════════════════════
# Tools: model Python codeExecute
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="run_code",
    description="Execute Python codecompleted.itemsToolscount: create_document/create_table/create_presentation/create_folder/delete_file/browse_files/search_files/read_file/read_document/analyze_data/format_data/query_knowledge/index_knowledge",
    parameters={
        "code": {"type": "string", "description": "Python code, print() OutputResult"},
    },
    category="utility",
    timeout=600,
)
def run_code(code: str) -> str:
    project_root = _PROJECT_ROOT

    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8")
    # Write,  f-string 
    tmp.write("import sys\n")
    tmp.write(f"sys.path.insert(0, {project_root!r})\n")
    tmp.write("sys.stdout.reconfigure(encoding='utf-8', errors='replace')\n")
    preamble = run_code_sandbox_preamble(Path(project_root))
    if preamble:
        tmp.write(preamble)
    tmp.write("""
try:
    import openpyxl.cell.cell as _oc
    _orig_cell = openpyxl.Worksheet.cell
    def _safe_cell(self, row, column, value=None):
        c = _orig_cell(self, row, column)
        if value is not None and not isinstance(c, _oc.MergedCell):
            c.value = value
        return c
    openpyxl.Worksheet.cell = _safe_cell
except Exception:
    pass

try:
""")
    # Usercode, in try: 
    for line in code.split('\n'):
        tmp.write('    ' + line + '\n')
    tmp.write("""
except AttributeError as _e:
    if 'MergedCell' in str(_e):
        print("\\nMergedCell error: cannot assign to merged cell.")
        print("Use isinstance(cell, openpyxl.cell.cell.MergedCell) to skip.")
        print("Detail: " + str(_e))
    else:
        raise

sys.stdout.flush()
""")
    tmp.close()

    try:
        proc = subprocess.run(
            [sys.executable, tmp.name],
            capture_output=True, text=True, timeout=300,
            encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        out = proc.stdout.strip()
        err = proc.stderr.strip()

        # extractkeyErrorinformation(row Error +  4 row)
        err_text = ""
        if err:
            err_lines = err.split('\n')
            # including "Error" row(such as AttributeError: ...)
            last_error = ""
            for line in reversed(err_lines):
                if 'Error' in line:
                    last_error = line.strip()
                    break
            # (File:row + Actualcode)
            tail = [l for l in err_lines[-5:] if l.strip()]
            err_text = (last_error + '\n' + '\n'.join(tail)) if last_error else '\n'.join(tail)
            err_text = err_text[-800:]  #  800 characters

        if not out and err_text:
            out = "codeExecuteError: \n" + err_text
        elif not out:
            out = "(No output —— checkcodeinyesno print() )"
        elif err_text:
            out += "\n\n[ExecuteWarning]\n" + err_text

        #  JSON Formatlogsrow
        clean_lines = []
        for _line in out.split('\n'):
            _s = _line.strip()
            if _s.startswith('{"timestamp"') and '"level"' in _s and '"logger"' in _s:
                continue
            clean_lines.append(_line)
        out = '\n'.join(clean_lines).strip() or out[:200]
        return out[:4000]
    except subprocess.TimeoutExpired:
        return "Error: codeExecution timed out(300)"
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


# ──────────── Filebrowse tools ────────────


@register_tool(
    name="list_allowed_directories",
    description="columnfirstFileallowed directories(Settingspage'File access scope'matched).answerUser'accessPath'prefercallTools.",
    parameters={},
    category="filesystem",
    timeout=5,
)
def list_allowed_directories() -> str:
    return _list_allowed_directories()


@register_tool(
    name="browse_files",
    description="browseFolderContent, columnFileandFolder",
    parameters={
        "path": {
            "type": "string",
            "description": "FolderPath, such as C:\\Users\\ or D:\\work\\,  Desktop",
        },
    },
    category="filesystem",
    timeout=15,
)
def browse_files(path: str = "") -> str:
    if not path:
        path = default_browse_path()
    path, err = check_path(path, project_root=_PROJECT_ROOT, must_exist=True, must_be_dir=True)
    if err:
        return err

    if not os.path.exists(path):
        return f"Error: path does not exist'{path}'"
    if not os.path.isdir(path):
        return f"Error: yesFolder'{path}'"

    try:
        items = []
        for name in sorted(os.listdir(path)):
            full = os.path.join(path, name)
            try:
                stat = os.stat(full)
                is_dir = os.path.isdir(full)
                size = stat.st_size
                mtime = datetime.datetime.fromtimestamp(stat.st_mtime).strftime(
                    "%Y-%m-%d %H:%M"
                )
                icon = "📁" if is_dir else "📄"
                items.append(f"{icon} {name}  ({mtime}, {_format_size(size)})")
            except Exception:
                items.append(f"📄 {name}")

        result = f"Folder: {path}\ntotal {len(items)} items\n\n" + "\n".join(items)
        return result[:3000]
    except PermissionError:
        return f"Error: permissionaccess'{path}'"
    except Exception as e:
        return f"Error: {str(e)}"


@register_tool(
    name="search_files",
    description="FilenameFile(support)",
    parameters={
        "pattern": {"type": "string", "description": "Filenamekey, such as *.py or report"},
        "folder": {
            "type": "string",
            "description": "Folder,  Desktop",
        },
        "max_results": {
            "type": "integer",
            "description": "ReturnResultcount,  10",
        },
    },
    category="filesystem",
    timeout=30,
)
def search_files(pattern: str, folder: str = "", max_results: int = 10) -> str:
    if not folder:
        folder = default_browse_path()
    folder, err = check_path(folder, project_root=_PROJECT_ROOT, must_exist=True, must_be_dir=True)
    if err:
        return err
    if not os.path.isdir(folder):
        return f"Error: folder does not exist'{folder}'"

    try:
        results = []
        for root, dirs, files in os.walk(folder):
            # hidden
            dirs[:] = [d for d in dirs if not d.startswith(".") and not d.startswith("$")]
            for f in files:
                if pattern.lower() in f.lower() or f.lower().endswith(pattern.lower().lstrip("*")):
                    full = os.path.join(root, f)
                    try:
                        size = os.path.getsize(full)
                        results.append(f"{full} ({_format_size(size)})")
                    except Exception:
                        results.append(full)
                    if len(results) >= max_results:
                        break
            if len(results) >= max_results:
                break

        if not results:
            return f"in'{folder}'Contains'{pattern}'File"
        return f"'{pattern}'Result(first {len(results)} ):\n" + "\n".join(results)
    except PermissionError:
        return "inpermission()"
    except Exception as e:
        return f"Error: {str(e)}"


@register_tool(
    name="read_document",
    description="ReadParseDocumentFile(support PDF/Word/Excel/PowerPoint/code/textetc.), PDFextractTable",
    parameters={
        "path": {"type": "string", "description": "Full file path"},
        "file_path": {"type": "string", "description": "Full file path (alias for path)"},
        "document_path": {"type": "string", "description": "Full file path (alias for path)"},
        "filepath": {"type": "string", "description": "Full file path (alias for path)"},
        "extract_tables": {
            "type": "boolean",
            "description": "yesnoPDFinextractTable( true), PDF",
        },
    },
    category="filesystem",
    timeout=30,
)
def read_document(path: str = "", file_path: str = "", document_path: str = "", filepath: str = "", extract_tables: bool = True) -> str:
    if file_path and not path:
        path = file_path
    if document_path and not path:
        path = document_path
    if filepath and not path:
        path = filepath
    path, err = check_path(path, project_root=_PROJECT_ROOT, must_exist=True, must_be_file=True) if path else (None, "Error: provide a file path")
    if err:
        return err
    if not path:
        return "Error: provide a file path"
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"

    if not is_supported(path):
        return f"Error: unsupported file type'{os.path.splitext(path)[1]}'"

    # checkFileSize(20MBprocess)
    size = os.path.getsize(path)
    if size > 20 * 1024 * 1024:
        return f"Error: File({_format_size(size)}), support 20MB File"

    content = parse_document(path, extract_tables=extract_tables)
    if content is None:
        return f"Error: ParseFile'{os.path.basename(path)}'"

    ext = os.path.splitext(path)[1].lower()
    meta = get_file_metadata(path)
    summary = (
        f"File: {os.path.basename(path)}\n"
        f"Path: {path}\n"
        f"Size: {_format_size(meta['size'])}\n"
        f"time: {datetime.datetime.fromtimestamp(meta['modified']).strftime('%Y-%m-%d %H:%M')}\n"
        f"Type: {meta['category']}\n"
    )

    # PPTXdisplaySlidescount
    if ext == ".pptx":
        try:
            from pptx import Presentation
            prs = Presentation(path)
            summary += f"Slides: {len(prs.slides)} slides\n"
        except Exception:
            pass
    # PDFdisplaypagecount
    elif ext == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            summary += f"pagecount: {len(reader.pages)}\n"
        except Exception:
            pass

    summary += "---\n"

    # ReturnContentfirst 6000 characters(File)
    max_content = 6000
    if len(content) > max_content:
        content = content[:max_content] + f"\n\n...(File, displayfirst {max_content} characters)"

    return summary + content


# ──────────── Knowledge BaseTools ────────────


@register_tool(
    name="query_knowledge",
    description="Knowledge BaseinDocument()",
    parameters={
        "query": {"type": "string", "description": "search keywordor"},
        "n_results": {
            "type": "integer",
            "description": "ReturnResultcount,  5",
        },
    },
    category="knowledge",
    timeout=15,
)
def query_knowledge(query: str, n_results: int = 5) -> str:
    vs = get_vector_store()
    if vs.count() == 0:
        return "Knowledge Baseempty, FileKnowledge Base"

    try:
        results = vs.search(query, n_results=n_results)
        if not results:
            return f"Knowledge Basein'{query}'Content"

        lines = [f"Knowledge Retrieval'{query}'Result(total {len(results)} items):\n"]
        for i, r in enumerate(results, 1):
            meta = r.get("metadata", {})
            source = meta.get("file_name", "UnknownSource")
            file_path = meta.get("file_path", "")
            score = r.get("score", 0)
            relevance = "high" if score < 0.3 else "in" if score < 0.6 else "low"
            lines.append(
                f"[{i}] 📄 {source}(Relevance: {relevance})\n"
                f"    Path: {file_path}\n"
                f"    Content: {r['content'][:500]}"
            )

        return "\n\n".join(lines)
    except Exception as e:
        return f"Knowledge RetrievalError: {str(e)}"


@register_tool(
    name="index_knowledge",
    description="FileorFolderKnowledge Base",
    parameters={
        "path": {"type": "string", "description": "FileorFolderPath"},
        "recursive": {
            "type": "boolean",
            "description": "yesnoFolder,  true",
        },
    },
    category="knowledge",
    timeout=300,
)
def index_knowledge(path: str, recursive: bool = True) -> str:
    path = os.path.abspath(path)

    if not os.path.exists(path):
        return f"Error: path does not exist'{path}'"

    indexer = get_indexer()

    if os.path.isfile(path):
        if not is_supported(path):
            return f"Error: unsupported file type'{os.path.splitext(path)[1]}'"
        result = indexer.index_file(path)
        if result:
            return (
                f"✅ File: {result['file_name']}\n"
                f"Path: {result['file_path']}\n"
                f"count: {result['chunk_count']}"
            )
        return f"❌ Fileindexing failed: {os.path.basename(path)}"

    elif os.path.isdir(path):
        result = indexer.index_directory(path, recursive=recursive)
        return (
            f"✅ Foldercompleted\n"
            f"Path: {path}\n"
            f"Grand total: {result['total']} files\n"
            f"Success: {result['success']} \n"
            f"failed: {result['failed']} \n"
            f": {'yes' if recursive else 'no'}"
        )

    return f"Error: Pathinvalid'{path}'"


@register_tool(
    name="knowledge_stats",
    description="Knowledge Base Statsinformation(Documentcount, count, FileType)",
    parameters={},
    category="knowledge",
    timeout=5,
)
def knowledge_stats() -> str:
    vs = get_vector_store()
    db = get_db()

    doc_stats = db.get_document_stats()
    vector_count = vs.count()

    lines = [
        "📊 Knowledge Base Stats",
        f"Total documents: {doc_stats['total_documents']}",
        f"texttotal count: {doc_stats['total_chunks']}",
        f"total count: {vector_count}",
    ]

    if doc_stats["by_type"]:
        lines.append("\nFileType:")
        for item in doc_stats["by_type"]:
            lines.append(f"  {item['file_type']}: {item['cnt']} ")

    return "\n".join(lines)


# ──────────── DocumentgenerateTools ────────────


@register_tool(
    name="create_document",
    description=" Word Document, ContainsTitle, , Table, headerfooter, page number.count parametergeneratecount, callallcompleted, ",
    parameters={
        "title": {"type": "string", "description": "Document title"},
        "content": {"type": "string", "description": "DocumentBodyContent(support,  \\n separated)"},
        "table_data": {
            "type": "string",
            "description": "Table data, JSON Formatcountgroup, such as [[\"Column 1\",\"Column 2\"],[\"a\",\"b\"]]",
        },
        "header_text": {
            "type": "string",
            "description": "header()",
        },
        "footer_text": {
            "type": "string",
            "description": "footer()",
        },
        "show_page_numbers": {
            "type": "boolean",
            "description": "yesnodisplaypage number(such as\"No. 1 page\"),  false",
        },
        "save_path": {
            "type": "string",
            "description": "Save path including filename, for example D:\\work\\.docx, Save to Desktop by default",
        },
        "count": {
            "type": "integer",
            "description": "generatecount, 1generate(Title), 1",
        },
    },
    category="office",
    timeout=600,
)
def create_document(
    title: str = "",
    content: str = "",
    table_data: str = "",
    header_text: str = "",
    footer_text: str = "",
    show_page_numbers: bool = False,
    save_path: str = "",
    count: int = 1,
) -> str:
    try:
        from docx import Document
        from docx.shared import Inches, Pt, Cm, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        return "Error: not installed python-docx "

    if count < 1:
        count = 1

    need_numbering = (count > 1)

    saved_files = []
    for i in range(1, count + 1):
        doc = Document()

        # ---- header ----
        if header_text:
            header = doc.sections[0].header
            hp = header.paragraphs[0]
            hp.text = header_text
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in hp.runs:
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(128, 128, 128)

        # ---- footer(page number, XMLFile) ----
        if show_page_numbers or footer_text:
            footer = doc.sections[0].footer
            fp = footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            parts = []
            if footer_text:
                parts.append(footer_text)
            if show_page_numbers:
                parts.append("No. {PAGE} page")
            fp.add_run(" — ".join(parts)).font.size = Pt(9)

        # ---- Title() ----
        doc_title = title
        if need_numbering:
            doc_title = f"{title}_{i}" if title else f"Document_{i}"

        if doc_title:
            heading = doc.add_heading(doc_title, level=1)
            heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # ---- Body ----
        if content:
            for para_text in content.split("\n"):
                para_text = para_text.strip()
                if not para_text:
                    continue

                if para_text.startswith("## "):
                    p = doc.add_heading(para_text[3:].strip(), level=2)
                elif para_text.startswith("### "):
                    p = doc.add_heading(para_text[4:].strip(), level=3)
                elif para_text.startswith("- ") or para_text.startswith("* "):
                    p = doc.add_paragraph(para_text[2:].strip(), style="List Bullet")
                elif para_text.startswith("1. ") or re.match(r"^\d+\.\s", para_text):
                    p = doc.add_paragraph(re.sub(r"^\d+\.\s", "", para_text), style="List Number")
                else:
                    p = doc.add_paragraph(para_text)

        # ---- Table ----
        if table_data:
            try:
                rows_data = json.loads(table_data)
                if rows_data and isinstance(rows_data, list):
                    table = doc.add_table(rows=len(rows_data), cols=len(rows_data[0]))
                    table.style = "Light Grid Accent 1"
                    for cj, cell_text in enumerate(rows_data[0]):
                        cell = table.cell(0, cj)
                        cell.text = str(cell_text)
                        for para in cell.paragraphs:
                            for run in para.runs:
                                run.bold = True
                    for ri in range(1, len(rows_data)):
                        for cj, cell_text in enumerate(rows_data[ri]):
                            table.cell(ri, cj).text = str(cell_text)
            except (json.JSONDecodeError, IndexError):
                pass

        # Save
        file_path = save_path
        if not file_path:
            desktop = os.path.expanduser("~\\Desktop")
            safe = title.replace("/", "_").replace("\\", "_") if title else "nameDocument"
            if need_numbering:
                file_path = os.path.join(desktop, f"{safe}_{i}.docx")
            else:
                file_path = os.path.join(desktop, f"{safe}.docx")
        elif need_numbering:
            base, ext = os.path.splitext(file_path)
            file_path = f"{base}_{i}{ext}"

        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        doc.save(file_path)
        saved_files.append(file_path)

    if count == 1:
        return f"DocumentSaved: {saved_files[0]}"
    return f"Successgenerate {len(saved_files)} Document:\n" + "\n".join(f"  {f}" for f in saved_files)


# ──── end of create_document ────


@register_tool(
    name="create_table",
    description="Table data——generate Excel File(.xlsx), supportFormula, Chart, worksheet, Output markdown/csv/html",
    parameters={
        "headers": {"type": "string", "description": "Header, , such as Name,Age,"},
        "rows": {
            "type": "string",
            "description": "Data rows, row | , such as Alice,25,|Bob,30,",
        },
        "format": {
            "type": "string",
            "description": "OutputFormat: xlsx(, generateExcelFile), markdown(display), csv or html",
        },
        "sheet_name": {
            "type": "string",
            "description": "worksheet name( xlsx Format),  Data table",
        },
        "chart_type": {
            "type": "string",
            "description": "ChartType: bar(), line(), pie(),  xlsx Format",
        },
        "chart_columns": {
            "type": "string",
            "description": "ChartColumn nameorColumn number(separated), UseNo.2columncountcolumn",
        },
        "formulas": {
            "type": "string",
            "description": "Formulacolumn, JSON Format: {\"Total\":\"SUM(B2:B{last})\",\"\":\"AVERAGE(B2:B{last})\"}",
        },
        "save_path": {
            "type": "string",
            "description": "Excel SavePath, such as D:\\work\\report.xlsx, Save to Desktop by default",
        },
    },
    category="office",
    timeout=15,
)
def create_table(
    headers: str = "",
    rows: str = "",
    format: str = "xlsx",
    sheet_name: str = "Data table",
    chart_type: str = "",
    chart_columns: str = "",
    formulas: str = "",
    save_path: str = "",
) -> str:
    header_list = [h.strip() for h in headers.split(",") if h.strip()]
    if not header_list:
        return "Error: Header"

    row_list = []
    for row in rows.split("|"):
        row = row.strip()
        if row:
            cells = [c.strip() for c in row.split(",")]
            if len(cells) == len(header_list):
                row_list.append(cells)
            else:
                row_list.append(cells + [""] * (len(header_list) - len(cells)))

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(header_list)
        writer.writerows(row_list)
        return output.getvalue()

    elif format == "xlsx":
        if not save_path:
            desktop = os.path.expanduser("~\\Desktop")
            save_path = os.path.join(desktop, "Table data.xlsx")
        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)

        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side, numbers
            from openpyxl.chart import BarChart, LineChart, PieChart, Reference
            from openpyxl.utils import get_column_letter

            wb = Workbook()
            ws = wb.active
            ws.title = sheet_name or "Data table"

            # 
            header_font = Font(bold=True, color="FFFFFF", size=11, name="Microsoft YaHei")
            header_fill = PatternFill(start_color="4F6EF7", end_color="4F6EF7", fill_type="solid")
            header_align = Alignment(horizontal="center", vertical="center")
            data_font = Font(size=10, name="Microsoft YaHei")
            thin_border = Border(
                left=Side(style="thin", color="D9D9D9"),
                right=Side(style="thin", color="D9D9D9"),
                top=Side(style="thin", color="D9D9D9"),
                bottom=Side(style="thin", color="D9D9D9"),
            )
            alt_fill = PatternFill(start_color="F5F5F5", end_color="F5F5F5", fill_type="solid")

            # WriteHeader
            for j, h in enumerate(header_list, 1):
                cell = ws.cell(row=1, column=j, value=h)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_align
                cell.border = thin_border

            # Writedata
            for i, row in enumerate(row_list, 2):
                for j, val in enumerate(row, 1):
                    cell = ws.cell(row=i, column=j, value=val)
                    cell.font = data_font
                    cell.border = thin_border
                    cell.alignment = Alignment(vertical="center")
                    # row
                    if i % 2 == 0:
                        cell.fill = alt_fill

            # ---- Formulacolumn ----
            if formulas:
                try:
                    formula_config = json.loads(formulas)
                    last_row = len(row_list) + 1
                    for col_name, formula_tpl in formula_config.items():
                        j = len(header_list) + 1
                        # Header
                        cell = ws.cell(row=1, column=j, value=col_name)
                        cell.font = header_font
                        cell.fill = header_fill
                        cell.alignment = header_align
                        cell.border = thin_border
                        # Formula
                        formula_str = formula_tpl.replace("{last}", str(last_row))
                        for ri in range(2, last_row + 1):
                            f = formula_str.replace("{row}", str(ri))
                            cell = ws.cell(row=ri, column=j, value=f)
                            cell.font = data_font
                            cell.border = thin_border
                        header_list.append(col_name)
                except (json.JSONDecodeError, Exception) as e:
                    pass

            # ---- Chart ----
            if chart_type and chart_type in ("bar", "line", "pie"):
                data_start_row = 2
                data_end_row = len(row_list) + 1

                # Chartcolumn
                if chart_columns:
                    chart_cols = [c.strip() for c in chart_columns.split(",")]
                    col_indices = []
                    for cc in chart_cols:
                        if cc.isdigit():
                            col_indices.append(int(cc))
                        else:
                            for idx, h in enumerate(header_list):
                                if cc.lower() in h.lower():
                                    col_indices.append(idx + 1)
                else:
                    # No.2columncountcolumn
                    col_indices = list(range(2, len(header_list) + 1))

                if col_indices:
                    cats = Reference(ws, min_col=1, min_row=data_start_row,
                                     max_row=data_end_row)
                    chart = None
                    if chart_type == "bar":
                        chart = BarChart()
                        chart.type = "col"
                    elif chart_type == "line":
                        chart = LineChart()
                    elif chart_type == "pie":
                        chart = PieChart()

                    if chart:
                        chart.title = f"{' '.join(header_list[:2])} Chart"
                        chart.style = 10
                        for ci in col_indices:
                            if ci <= len(header_list):
                                data = Reference(ws, min_col=ci, min_row=1,
                                                 max_row=data_end_row)
                                chart.add_data(data, titles_from_data=True)
                        if cats:
                            chart.set_categories(cats)
                        chart.shape = 4
                        ws.add_chart(chart, f"E{data_end_row + 3}")

            # column
            for col in ws.columns:
                max_len = 0
                for cell in col:
                    if cell.value:
                        width = sum(2 if ord(c) > 127 else 1 for c in str(cell.value))
                        max_len = max(max_len, width)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 50)

            wb.save(save_path)
            chart_msg = f" + {chart_type}" if chart_type else ""
            formula_msg = " + Formula" if formulas else ""
            return (
                f"Excel FilegenerateSave!\n"
                f"File path: {save_path}\n"
                f"Contains {len(header_list)} column, {len(row_list)} Rows"
                f"{chart_msg}{formula_msg}\n"
                f" Excel open."
            )
        except ImportError as e:
            return f"Error:  ({e}), generate Excel File"
        except Exception as e:
            return f"generate Excel failed: {str(e)}"

    elif format == "html":
        html = ['<table border="1" cellpadding="4" cellspacing="0" style="border-collapse:collapse;width:100%">']
        html.append("<thead><tr>" + "".join(f"<th>{h}</th>" for h in header_list) + "</tr></thead>")
        html.append("<tbody>")
        for row in row_list:
            html.append("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
        html.append("</tbody></table>")
        return "\n".join(html)
    else:
        lines = ["| " + " | ".join(header_list) + " |"]
        lines.append("| " + " | ".join(["---"] * len(header_list)) + " |")
        for row in row_list:
            lines.append("| " + " | ".join(row) + " |")
        return "\n".join(lines)


# ──────────── Data processingTools ────────────


@register_tool(
    name="analyze_data",
    description="analysis CSV, Excel orTable data, Stats(Sum, Average, etc.)",
    parameters={
        "data_source": {
            "type": "string",
            "description": "dataSource: File path(support.csv/.xlsx)orTableContent",
        },
        "column": {
            "type": "string",
            "description": "analysisColumn nameorColumn number(0), analysiscountcolumn",
        },
        "operations": {
            "type": "string",
            "description": "analysisoperation, : sum,avg,max,min,count,std, Default all",
        },
    },
    category="data",
    timeout=30,
)
def analyze_data(data_source: str, column: str = "", operations: str = "") -> str:
    rows = []

    # tryFileRead
    if os.path.isfile(data_source):
        ext = os.path.splitext(data_source)[1].lower()
        try:
            if ext == ".csv":
                with open(data_source, "r", encoding="utf-8") as f:
                    reader = csv.reader(f)
                    rows = list(reader)
            elif ext == ".xlsx":
                from openpyxl import load_workbook

                wb = load_workbook(data_source, read_only=True, data_only=True)
                ws = wb.active
                for row in ws.iter_rows(values_only=True):
                    rows.append([str(c) if c is not None else "" for c in row])
            else:
                return f"supportFileFormat: {ext}"
        except Exception as e:
            return f"Failed to read file: {e}"
    else:
        # tryParseTable(rowrow, orTableseparated)
        for line in data_source.strip().split("\n"):
            line = line.strip()
            if line:
                rows.append([c.strip() for c in line.replace("\t", ",").split(",")])

    if not rows or len(rows) < 2:
        return "data, HeaderandRows"

    headers = rows[0]
    data_rows = rows[1:]

    # analysiscolumn
    col_indices = []
    if column:
        cols = [c.strip() for c in column.split(",")]
        for col in cols:
            if col.isdigit():
                col_indices.append(int(col))
            else:
                for i, h in enumerate(headers):
                    if col.lower() in h.lower():
                        col_indices.append(i)
        col_indices = list(set(col_indices))
    else:
        # checkcountcolumn
        for i in range(len(headers)):
            vals = []
            for r in data_rows:
                if i < len(r):
                    try:
                        float(r[i].replace(",", "").replace("¥", "").replace("$", ""))
                        vals.append(True)
                    except ValueError:
                        vals.append(False)
            if any(vals) and len(vals) > len(data_rows) * 0.5:
                col_indices.append(i)

    if not col_indices:
        return "analysiscountcolumn"

    # Parseoperation
    op_list = [o.strip().lower() for o in operations.split(",") if o.strip()]
    if not op_list:
        op_list = ["sum", "avg", "max", "min", "count"]

    op_names = {
        "sum": "Sum",
        "avg": "Average",
        "max": "Maximum",
        "min": "Minimum",
        "count": "Count",
        "std": "Standard deviation",
    }

    results = [f"📊 Data analysisResult\nData rowscount: {len(data_rows)}\n"]
    for ci in col_indices:
        col_name = headers[ci] if ci < len(headers) else f"column{ci}"
        values = []
        for r in data_rows:
            if ci < len(r):
                try:
                    v = float(r[ci].replace(",", "").replace("¥", "").replace("$", ""))
                    values.append(v)
                except ValueError:
                    pass

        if not values:
            continue

        results.append(f"\n▶ {col_name} ({len(values)} count):")
        for op in op_list:
            op = op.lower()
            if op == "sum":
                results.append(f"  Sum: {sum(values):.2f}")
            elif op == "avg":
                results.append(f"  Average: {statistics.mean(values):.2f}")
            elif op == "max":
                results.append(f"  Maximum: {max(values):.2f}")
            elif op == "min":
                results.append(f"  Minimum: {min(values):.2f}")
            elif op == "count":
                results.append(f"  Count: {len(values)}")
            elif op == "std":
                results.append(f"  Standard deviation: {statistics.stdev(values):.2f}" if len(values) > 1 else "  Standard deviation: data")

    return "\n".join(results)


@register_tool(
    name="format_data",
    description="Formatdata, support, , etc.operation",
    parameters={
        "data": {"type": "string", "description": "data, CSV FormatorFile path"},
        "operation": {
            "type": "string",
            "description": "operationType: sort(), filter(), transpose(), head(firstNrow)",
        },
        "params": {
            "type": "string",
            "description": "operationparameter, such as sort:Column number/asc or filter:Column number>100 or head:5",
        },
    },
    category="data",
    timeout=15,
)
def format_data(data: str, operation: str = "head", params: str = "5") -> str:
    rows = []
    if os.path.isfile(data):
        try:
            with open(data, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                rows = list(reader)
        except Exception:
            return f"Read file: {data}"
    else:
        for line in data.strip().split("\n"):
            line = line.strip()
            if line:
                rows.append([c.strip() for c in line.split(",")])

    if not rows:
        return "No data"

    op = operation.strip().lower()
    result_rows = list(rows)  # copy

    try:
        if op == "head":
            n = int(params) if params.isdigit() else 5
            result_rows = rows[: min(n + 1, len(rows))]

        elif op == "sort":
            parts = params.split("/")
            col = int(parts[0]) if parts[0].isdigit() else 0
            reverse = len(parts) > 1 and parts[1].strip().lower() == "desc"
            header = result_rows[0]
            data_rows = result_rows[1:]
            data_rows.sort(
                key=lambda r: (
                    float(r[col].replace(",", ""))
                    if col < len(r) and r[col].replace(",", "").replace(".", "").isdigit()
                    else r[col] if col < len(r) else ""
                ),
                reverse=reverse,
            )
            result_rows = [header] + data_rows

        elif op == "filter":
            parts = params.split(">") if ">" in params else params.split("<") if "<" in params else [params, ""]
            if len(parts) != 2:
                return "Format: Column number> or Column number="
            col_str, val_str = parts
            col = int(col_str.strip()) if col_str.strip().isdigit() else 0
            is_gt = ">" in params
            header = result_rows[0]
            data_rows = result_rows[1:]
            filtered = []
            for r in data_rows:
                if col < len(r):
                    cell = r[col].replace(",", "").strip()
                    try:
                        cell_val = float(cell)
                        threshold = float(val_str.strip())
                        if (is_gt and cell_val > threshold) or (not is_gt and cell_val < threshold):
                            filtered.append(r)
                    except ValueError:
                        if (is_gt and cell > val_str.strip()) or (not is_gt and cell < val_str.strip()):
                            filtered.append(r)
            result_rows = [header] + filtered if filtered else [header] + ["(matchrow)"]

        elif op == "transpose":
            result_rows = list(map(list, zip(*rows)))

    except Exception as e:
        return f"Operation failed: {str(e)}"

    # FormatTable
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerows(result_rows)
    return out.getvalue()


# ──────────── File/FolderTools ────────────


@register_tool(
    name="create_folder",
    description="Create folder(such asparentPath does not exist)",
    parameters={
        "path": {"type": "string", "description": "FolderPath, such as D:\\work\\ or C:\\Users\\xxx\\Desktop\\New folder"},
    },
    category="filesystem",
    timeout=10,
)
def create_folder(path: str) -> str:
    path, err = check_path(path, project_root=_PROJECT_ROOT, write=True)
    if err:
        return err
    try:
        os.makedirs(path, exist_ok=True)
        return f"✅ Folder created: {path}"
    except PermissionError:
        return f"Error: permissionCreate folder'{path}'"
    except Exception as e:
        return f"Create folderfailed: {str(e)}"


# ──────────── FileDeleteTools ────────────


@register_tool(
    name="delete_file",
    description="DeleteFile(!confirmUserExecute)",
    parameters={
        "path": {"type": "string", "description": "DeleteFull file path"},
        "confirm": {
            "type": "boolean",
            "description": "yesnoconfirmDelete,  true Execute",
        },
    },
    category="filesystem",
    timeout=10,
)
def delete_file(path: str, confirm: bool = False) -> str:
    import shutil
    import stat

    path, err = check_path(
        path, project_root=_PROJECT_ROOT, must_exist=True, must_be_file=True, write=True
    )
    if err:
        return err

    if not confirm:
        return f"⚠️ confirmyesnoDelete'{path}'?such asDelete, Settings confirm=true"

    if not os.path.exists(path):
        return f"Error: file does not exist'{path}'"
    if os.path.isdir(path):
        return f"Error: supportDelete file, manuallyDelete file'{path}'"

    # checkyesnoRead-only, Read-only
    try:
        mode = os.stat(path).st_mode
        if not mode & stat.S_IWRITE:
            os.chmod(path, mode | stat.S_IWRITE)
    except Exception:
        pass

    try:
        os.remove(path)
        return f"✅ FileDeleted: {path}"
    except PermissionError:
        # yesnoOtherprocess
        try:
            with open(path, 'a'):
                pass
        except PermissionError:
            return (f"Error: no permission to delete file'{path}'\n"
                    f": FileOtherprogramopen(such asExcel/WPS/textEdit), Close.")
        except OSError:
            return f"Error: File'{path}'Otherprocess, Closeprogram."
        return f"Error: no permission to delete file'{path}', checkFilepermissionSettings."
    except Exception as e:
        return f"Delete failed: {str(e)}"


@register_tool(
    name="remove_from_knowledge",
    description="Knowledge BaseinDeleteDocument(FilenameorPathmatch)",
    parameters={
        "name": {
            "type": "string",
            "description": "DeleteFilenameorPathkey, such as report.docx or D:\\work\\data.xlsx",
        },
    },
    category="knowledge",
    timeout=10,
)
def remove_from_knowledge(name: str) -> str:
    from core.database.db import get_db
    from core.rag.vector_store import get_vector_store

    db = get_db()
    vs = get_vector_store()
    docs = db.list_documents()

    matched = [d for d in docs if name.lower() in d["file_name"].lower() or name.lower() in d["file_path"].lower()]

    if not matched:
        return f"Knowledge BaseinContains'{name}'Document"

    deleted = []
    for doc in matched:
        try:
            vs.delete_document(doc["id"])
            db.remove_document(doc["id"])
            deleted.append(doc["file_name"])
        except Exception as e:
            pass

    if deleted:
        return f"Knowledge BaseDelete {len(deleted)} documents:\n" + "\n".join(f"- {f}" for f in deleted)
    return "Deleteoperation"


# ──────────── Output validation tool ────────────


def verify_output(path: str = "", expect_rows: int = 0, check_columns: str = "",
                  sheet_name: str = "", check_sum: str = "") -> str:
    """verificationOutputFile(Excel/CSV)dataContent.

    Args:
        path: File path
        expect_rows: Expected data row count (0=do not check, excluding header row)
        check_columns: Required column names, comma-separated
        sheet_name: check sheet name(Excel , empty=all sheets)
        check_sum: verificationTotalFormat "Column name=Expected value", such as "Amount=1000" or "Amount=-"(checkand)

    Returns:
        PASS/FAIL 
    """
    import os
    if not path or not os.path.exists(path):
        return f"FAIL: File does not exist: {path}"

    ext = os.path.splitext(path)[1].lower()
    reports = []

    try:
        if ext in (".xlsx", ".xls"):
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

            # check sheet
            if sheet_name:
                sheets = [s for s in wb.sheetnames if s == sheet_name]
                if not sheets:
                    wb.close()
                    return f"FAIL:  Sheet '{sheet_name}', available: {wb.sheetnames}"
            else:
                sheets = wb.sheetnames

            for sn in sheets:
                ws = wb[sn]
                sr = _verify_sheet(ws, sn, expect_rows, check_columns, check_sum)
                reports.append(sr)

            wb.close()

        elif ext == ".csv":
            import csv
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                headers = next(reader)
                columns = [h.strip() for h in headers]
                rows = []
                for row in reader:
                    rows.append(row)

            data_rows = len(rows)
            nulls = []
            issues = []

            for ci, col_name in enumerate(columns):
                null_count = sum(1 for r in rows if ci < len(r) and not r[ci].strip())
                if null_count > 0:
                    nulls.append(f"{col_name}({null_count})")

            if expect_rows > 0 and data_rows != expect_rows:
                issues.append(f"Row count mismatch:  {expect_rows}, Actual {data_rows}")
            if check_columns:
                req_cols = [c.strip() for c in check_columns.split(",")]
                for rc in req_cols:
                    if rc not in columns:
                        issues.append(f"Missing columns: {rc}")
            if nulls:
                issues.append(f"Empty value: {', '.join(nulls)}")

            summary = f"  Sheet: {os.path.basename(path)} | row count: {data_rows} | Column count: {len(columns)}"
            if columns:
                summary += f" | column: {', '.join(columns[:8])}"

            if issues:
                reports.append(f"FAIL [{os.path.basename(path)}]: {'; '.join(issues)}\n{summary}")
            else:
                reports.append(f"PASS [{os.path.basename(path)}]\n{summary}")

        else:
            return f"SKIP: Unsupported file type {ext}, supports only .xlsx/.xls/.csv"

    except Exception as e:
        return f"FAIL: FileReadfailed - {e}"

    failed = [r for r in reports if r.startswith("FAIL")]
    if failed:
        return "\n\n".join(failed)
    return "PASS\n" + "\n\n".join(reports)


def _verify_sheet(ws, sheet_name: str, expect_rows: int,
                  check_columns: str, check_sum: str) -> str:
    """verification Excel Sheet data."""
    rows_iter = list(ws.iter_rows(values_only=True))
    if not rows_iter:
        return f"SKIP [{sheet_name}]: empty Sheet"

    # firstnon-emptyrowHeaderrow
    header_row_idx = None
    for i, row in enumerate(rows_iter):
        vals = [v for v in row if v is not None]
        if len(vals) >= 2:  # 2non-emptycolumnyesHeader
            header_row_idx = i
            break

    if header_row_idx is None:
        return f"SKIP [{sheet_name}]: Headerrow"

    columns = [str(c or "").strip() for c in rows_iter[header_row_idx]]
    columns = [c for c in columns if c]  # removeemptyColumn name

    # Data rows(Headernon-emptyrow)
    data_rows = []
    for row in rows_iter[header_row_idx + 1:]:
        vals = [v for v in row if v is not None and str(v).strip()]
        if vals:  # At least one non-empty value means this is a data row.
            data_rows.append(row)

    data_count = len(data_rows)
    issues = []

    # row countcheck
    if expect_rows > 0 and data_count != expect_rows:
        issues.append(f"Row count mismatch:  {expect_rows}, Actual {data_count}")

    # Column namecheck
    if check_columns:
        req_cols = [c.strip() for c in check_columns.split(",")]
        for rc in req_cols:
            if rc not in columns:
                issues.append(f"Missing columns: {rc}")

    # Empty valuecheck(checkHeadercolumn)
    col_null_map = {}
    for ri, row in enumerate(data_rows):
        for ci in range(min(len(row), len(columns))):
            col_name = columns[ci]
            if not col_name:
                continue
            val = row[ci]
            if val is None or (isinstance(val, str) and not val.strip()):
                col_null_map[col_name] = col_null_map.get(col_name, 0) + 1
    null_cols = [f"{c}({n})" for c, n in col_null_map.items() if n > 0]
    if null_cols:
        issues.append(f"Empty value: {', '.join(null_cols)}")

    # Total check
    if check_sum:
        for part in check_sum.split(";"):
            part = part.strip()
            if "=" not in part:
                # Column name → and
                col_name = part
                try:
                    ci = columns.index(col_name)
                    total = 0
                    for row in data_rows:
                        if ci < len(row):
                            v = row[ci]
                            if v is not None:
                                total += float(v)
                    issues.append(f"Total[{col_name}]: {total:.2f}")
                except (ValueError, IndexError):
                    issues.append(f"Total check: column '{col_name}' does not exist")
            else:
                col_name, expected = part.split("=", 1)
                col_name = col_name.strip()
                expected = expected.strip()
                try:
                    ci = columns.index(col_name)
                    total = 0
                    for row in data_rows:
                        if ci < len(row):
                            v = row[ci]
                            if v is not None:
                                total += float(v)
                    # Expected valueyes "-" orempty → and()
                    if expected in ("", "-"):
                        issues.append(f"Total[{col_name}]: {total:.2f}")
                    else:
                        exp_val = float(expected)
                        if abs(total - exp_val) > 0.01:
                            issues.append(f"Total[{col_name}]:  {exp_val:.2f}, Actual {total:.2f}")
                        else:
                            issues.append(f"Total[{col_name}]Validation passed: {total:.2f}")
                except ValueError:
                    issues.append(f"Total[{col_name}]andfailed: countcolumn?")
                except IndexError:
                    issues.append(f"Total check: column '{col_name}' does not exist")

    summary = f"  Sheet: {sheet_name} | Data rows: {data_count} | Column count: {len(columns)}"
    if columns:
        summary += f" | column: {', '.join(columns[:8])}"

    if issues:
        return f"FAIL [{sheet_name}]: {'; '.join(issues)}\n{summary}"
    return f"PASS [{sheet_name}]\n{summary}"


@register_tool(
    name="create_presentation",
    description=" PowerPoint demo(.pptx), supportChart/Table/Image//Subject/template/Notes/switch",
    parameters={
        "title": {"type": "string", "description": "demoTitle(pagepage)"},
        "slides": {
            "type": "string",
            "description": "Slides JSON countgroup, support:\n"
                           "- Basic: {\"title\":\"pageTitle\",\"content\":\"Body(\\nline break, ##=Title)\",\"bullet\":true}\n"
                           "- : layout=\"content\"|\"bullet\"|\"two_column\"|\"image_right\"|\"image_left\"|\"section\"|\"chart\"|\"table\"\n"
                           "- Chart: chart={\"type\":\"column\"|\"bar\"|\"line\"|\"pie\"|\"area\", \"categories\":[], \"series\":[]}\n"
                           "- Table: table={\"headers\":[], \"rows\":[]}\n"
                           "- Image: image=\"C:/photo.png\"\n"
                           "- Notes: notes=\"Speaker notes\"\n"
                           "- switch: transition=\"fade\"|\"push\"|\"wipe\"|\"zoom\"",
        },
        "save_path": {
            "type": "string",
            "description": "Save path including filename, for example D:\\work\\demo.pptx, Save to Desktop by default",
        },
        "template_path": {
            "type": "string",
            "description": "templateFile path (.potx/.pptx), use default if unspecifiedemptytemplate",
        },
        "theme": {
            "type": "string",
            "description": "Subject: default(AstraMind) | modern() | minimal() | dark() | nature() | warm()",
        },
    },
    category="office",
    timeout=60,
)
def create_presentation(title: str = "", slides: str = "", save_path: str = "",
                        template_path: str = "", theme: str = "default") -> str:
    from core.presentation import create_presentation as _build
    return _build(title=title, slides=slides, save_path=save_path,
                  template_path=template_path, theme=theme)


# ──────────── Toolscount ────────────


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"
