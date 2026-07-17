"""ArchiveTools —— //browse zip/7z/tar/rar"""

import os
import json
import zipfile
import tarfile
import tempfile
from typing import Optional

from core.tools import register_tool


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def _ensure_output_dir(path: str) -> str:
    """Outputin, does not exist"""
    from core.path_policy import check_path
    path, err = check_path(path)
    if err:
        raise ValueError(err.replace("Error: ", ""))
    os.makedirs(path, exist_ok=True)
    return path


def _detect_format(path: str) -> str:
    """FilenamecheckFormat"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".zip":
        return "zip"
    if ext in (".tar", ".gz", ".tgz", ".bz2", ".xz"):
        return "tar"
    if ext == ".7z":
        return "7z"
    if ext in (".rar", ".cbr"):
        return "rar"
    return "zip"


def _list_zip(zf: zipfile.ZipFile) -> str:
    items = []
    for info in zf.infolist():
        is_dir = info.filename.endswith("/")
        size = _format_size(info.file_size) if not is_dir else "-"
        compress = _format_size(info.compress_size) if not is_dir else "-"
        ratio = f"{info.compress_size / info.file_size * 100:.0f}%" if info.file_size > 0 else "-"
        items.append(f"  {'📁' if is_dir else '📄'} {info.filename}  ({size} → {compress}, {ratio})")
    return "\n".join(items)


def _list_tar(tf: tarfile.TarFile) -> str:
    items = []
    for info in tf.getmembers():
        is_dir = info.isdir()
        size = _format_size(info.size) if not is_dir else "-"
        items.append(f"  {'📁' if is_dir else '📄'} {info.name}  ({size})")
    return "\n".join(items)


# ═══════════════════════════════════════════════════════════════
# Tools: browse archive content
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="browse_archive",
    description="browse archive content(column zip/7z/tar/rar Filelist), ",
    parameters={
        "path": {"type": "string", "description": "ArchiveFull file path"},
    },
    category="filesystem",
    timeout=15,
)
def browse_archive(path: str) -> str:
    from core.path_policy import check_path
    path, err = check_path(path, must_exist=True, must_be_file=True)
    if err:
        return err
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"

    fmt = _detect_format(path)
    size = _format_size(os.path.getsize(path))
    try:
        if fmt == "zip":
            with zipfile.ZipFile(path, "r") as zf:
                items = _list_zip(zf)
                total = len(zf.infolist())
                dirs = sum(1 for i in zf.infolist() if i.filename.endswith("/"))
                return (
                    f"📦 Archive: {os.path.basename(path)}\n"
                    f"Format: ZIP | Size: {size} | Contains: {total} items ({dirs} folders)\n\n{items}"
                )
        elif fmt == "tar":
            with tarfile.open(path, "r") as tf:
                items = _list_tar(tf)
                total = len(tf.getmembers())
                dirs = sum(1 for m in tf.getmembers() if m.isdir())
                return (
                    f"📦 Archive: {os.path.basename(path)}\n"
                    f"Format: TAR | Size: {size} | Contains: {total} items ({dirs} folders)\n\n{items}"
                )
        elif fmt == "7z":
            return _browse_7z(path, size)
        elif fmt == "rar":
            return _browse_rar(path, size)
        else:
            return f"Error: unsupported archive format'{fmt}'"
    except zipfile.BadZipFile:
        return f"Error: invalid ZIP File'{path}'"
    except tarfile.ReadError:
        return f"Error: invalid TAR File'{path}'"
    except Exception as e:
        return f"ReadArchivefailed: {str(e)[:200]}"


def _browse_7z(path: str, size_str: str) -> str:
    try:
        import py7zr
    except ImportError:
        return f"Error: install py7zr first (pip install py7zr) to support 7z archives"

    with py7zr.SevenZipFile(path, "r") as szf:
        all_info = szf.list()
        items = []
        for info in all_info:
            is_dir = info.is_directory
            sz = _format_size(info.uncompressed) if not is_dir else "-"
            items.append(f"  {'📁' if is_dir else '📄'} {info.filename}  ({sz})")
        total = len(all_info)
    return (
        f"📦 Archive: {os.path.basename(path)}\n"
        f"Format: 7z | Size: {size_str} | Contains: {total} items\n\n" + "\n".join(items)
    )


def _browse_rar(path: str, size_str: str) -> str:
    try:
        import rarfile
    except ImportError:
        return f"Error:  rarfile (pip install rarfile)support RAR Format"

    with rarfile.RarFile(path, "r") as rf:
        items = []
        for info in rf.infolist():
            is_dir = info.isdir()
            sz = _format_size(info.file_size) if not is_dir else "-"
            items.append(f"  {'📁' if is_dir else '📄'} {info.filename}  ({sz})")
        total = len(rf.infolist())
    return (
        f"📦 Archive: {os.path.basename(path)}\n"
        f"Format: RAR | Size: {size_str} | Contains: {total} items\n\n" + "\n".join(items)
    )


# ═══════════════════════════════════════════════════════════════
# Tools: extract archive
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="extract_archive",
    description="extract archive(support zip/7z/tar/tar.gz/tar.bz2/rar), Password",
    parameters={
        "path": {"type": "string", "description": "ArchiveFull file path"},
        "output_dir": {
            "type": "string",
            "description": "Target, ArchiveinFilenamenameFolder",
        },
        "password": {
            "type": "string",
            "description": "Password(), supports only ZIP ",
        },
    },
    category="filesystem",
    timeout=120,
)
def extract_archive(path: str, output_dir: str = "", password: str = "") -> str:
    from core.path_policy import check_path
    path, err = check_path(path, must_exist=True, must_be_file=True)
    if err:
        return err
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"

    if not output_dir:
        base = os.path.splitext(os.path.basename(path))[0]
        output_dir = os.path.join(os.path.dirname(path), base)
    try:
        output_dir = _ensure_output_dir(output_dir)
    except ValueError as e:
        return f"Error: {e}"

    fmt = _detect_format(path)
    try:
        if fmt == "zip":
            return _extract_zip(path, output_dir, password)
        elif fmt == "tar":
            return _extract_tar(path, output_dir)
        elif fmt == "7z":
            return _extract_7z(path, output_dir, password)
        elif fmt == "rar":
            return _extract_rar(path, output_dir)
        else:
            return f"Error: unsupported archive format'{fmt}'"
    except Exception as e:
        return f"failed: {str(e)[:300]}"


def _extract_zip(path: str, output_dir: str, password: str = "") -> str:
    with zipfile.ZipFile(path, "r") as zf:
        pwd = password.encode("utf-8") if password else None
        try:
            zf.extractall(output_dir, pwd=pwd)
        except RuntimeError as e:
            if "password" in str(e).lower() or "encrypted" in str(e).lower():
                return f"Error: FilePassword, Password"
            raise
        total = len(zf.infolist())
        dirs = sum(1 for i in zf.infolist() if i.filename.endswith("/"))
    return f"✅ Extraction complete!\nFile: {path}\nTarget: {output_dir}\ntotal {total} items ({dirs} folders)"


def _extract_tar(path: str, output_dir: str) -> str:
    with tarfile.open(path, "r") as tf:
        tf.extractall(output_dir)
        total = len(tf.getmembers())
    return f"✅ Extraction complete!\nFile: {path}\nTarget: {output_dir}\ntotal {total} items"


def _extract_7z(path: str, output_dir: str, password: str = "") -> str:
    try:
        import py7zr
    except ImportError:
        return f"Error: install py7zr first (pip install py7zr) to support 7z archives"

    with py7zr.SevenZipFile(path, "r", password=password) as szf:
        szf.extractall(output_dir)
        total = len(szf.list())
    return f"✅ Extraction complete!\nFile: {path}\nTarget: {output_dir}\ntotal {total} items"


def _extract_rar(path: str, output_dir: str) -> str:
    try:
        import rarfile
    except ImportError:
        return f"Error:  rarfile (pip install rarfile)support RAR Format"

    with rarfile.RarFile(path, "r") as rf:
        rf.extractall(output_dir)
        total = len(rf.infolist())
    return f"✅ Extraction complete!\nFile: {path}\nTarget: {output_dir}\ntotal {total} items"


# ═══════════════════════════════════════════════════════════════
# Tools: create archive
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="create_archive",
    description="create archive(support zip/tar.gz/tar.bz2/7z), filesorFolder",
    parameters={
        "sources": {
            "type": "string",
            "description": "FileorFolderPath,  | , such as D:\\doc\\a.txt|D:\\doc\\folder",
        },
        "output_path": {
            "type": "string",
            "description": "OutputArchivePath(includingFilenameandname), such as D:\\backup\\Archive.zip",
        },
        "format": {
            "type": "string",
            "description": "Format: zip(), tar.gz, tar.bz2, 7z",
        },
        "password": {
            "type": "string",
            "description": "Password( ZIP/7z support), ",
        },
    },
    category="filesystem",
    timeout=120,
)
def create_archive(sources: str, output_path: str = "", format: str = "zip") -> str:
    source_list = [s.strip() for s in sources.split("|") if s.strip()]
    if not source_list:
        return "Error: FileorFolderPath"

    from core.path_policy import check_path
    valid_sources = []
    for s in source_list:
        resolved, err = check_path(s, must_exist=True)
        if err:
            return err
        valid_sources.append(resolved)

    return _do_create_archive(valid_sources, output_path, format)


def _do_create_archive(sources: list, output_path: str, fmt: str) -> str:
    fmt = fmt.lower().strip()
    if fmt not in ("zip", "tar.gz", "tar.bz2", "7z"):
        fmt = "zip"

    # name
    from core.path_policy import check_path, default_browse_path
    if not output_path:
        base_dir = default_browse_path()
        ext_map = {"zip": ".zip", "tar.gz": ".tar.gz", "tar.bz2": ".tar.bz2", "7z": ".7z"}
        output_path = os.path.join(base_dir, f"Archive{ext_map[fmt]}")
    else:
        output_path, err = check_path(output_path)
        if err:
            return err

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    try:
        if fmt == "zip":
            return _create_zip(sources, output_path)
        elif fmt in ("tar.gz", "tar.bz2"):
            return _create_tar(sources, output_path, fmt)
        elif fmt == "7z":
            return _create_7z(sources, output_path)
    except Exception as e:
        return f"create archivefailed: {str(e)[:300]}"
    return f"Error: supportFormat'{fmt}'"


def _create_zip(sources: list, output_path: str) -> str:
    count = 0
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for src in sources:
            if os.path.isdir(src):
                for root, dirs, files in os.walk(src):
                    for fn in files:
                        full = os.path.join(root, fn)
                        arcname = os.path.relpath(full, os.path.dirname(src))
                        zf.write(full, arcname)
                        count += 1
            else:
                zf.write(src, os.path.basename(src))
                count += 1
    size = _format_size(os.path.getsize(output_path))
    return f"✅ Archive created!\nPath: {output_path}\nSize: {size}\nContains: {count} files\nFormat: ZIP"


def _create_tar(sources: list, output_path: str, fmt: str) -> str:
    mode = "w:gz" if fmt == "tar.gz" else "w:bz2"
    count = 0
    with tarfile.open(output_path, mode) as tf:
        for src in sources:
            if os.path.isdir(src):
                tf.add(src, arcname=os.path.basename(src))
                for root, dirs, files in os.walk(src):
                    count += len(files)
            else:
                tf.add(src, arcname=os.path.basename(src))
                count += 1
    size = _format_size(os.path.getsize(output_path))
    return f"✅ Archive created!\nPath: {output_path}\nSize: {size}\nContains: {count} files\nFormat: {fmt}"


def _create_7z(sources: list, output_path: str) -> str:
    try:
        import py7zr
    except ImportError:
        return f"Error: install py7zr first (pip install py7zr) to support 7z archives"

    count = 0
    with py7zr.SevenZipFile(output_path, "w") as szf:
        for src in sources:
            if os.path.isdir(src):
                szf.write(src, arcname=os.path.basename(src))
                for root, dirs, files in os.walk(src):
                    count += len(files)
            else:
                szf.write(src, arcname=os.path.basename(src))
                count += 1
    size = _format_size(os.path.getsize(output_path))
    return f"✅ Archive created!\nPath: {output_path}\nSize: {size}\nContains: {count} files\nFormat: 7z"
