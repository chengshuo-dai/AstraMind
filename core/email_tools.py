"""EmailprocessTools —— Parse .eml / .msg EmailFile, extractBodyandAttachment"""

import os
import email
import re
from email import policy
from email.utils import parsedate_to_datetime
from typing import Optional

from core.tools import register_tool


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def _decode_header_value(value) -> str:
    """EmailFields(process =?UTF-8?B? etc.)"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        decoded = email.header.decode_header(value)
        parts = []
        for part, charset in decoded:
            if isinstance(part, bytes):
                try:
                    parts.append(part.decode(charset or "utf-8", errors="replace"))
                except (LookupError, UnicodeDecodeError):
                    parts.append(part.decode("utf-8", errors="replace"))
            else:
                parts.append(str(part))
        return " ".join(parts)
    except Exception:
        return str(value)


def _parse_email_address(address_str: str) -> str:
    """Parse emailaddressFieldsFormat"""
    if not address_str:
        return ""
    try:
        addrs = email.utils.getaddresses([address_str])
        return "; ".join(f"{name} <{addr}>" if name else addr for name, addr in addrs)
    except Exception:
        return address_str


# ═══════════════════════════════════════════════════════════════
# Tools: Parse emailFile
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="parse_email",
    description="Parse emailFile(support .eml and .msg Format), Sender, Recipient, Subject, Body, Attachmentlist",
    parameters={
        "path": {"type": "string", "description": "EmailFull file path(.eml or .msg)"},
        "extract_body": {
            "type": "boolean",
            "description": "yesnoextractEmailBody,  true",
        },
        "max_body_length": {
            "type": "integer",
            "description": "Bodycharacterscount,  3000",
        },
    },
    category="utility",
    timeout=30,
)
def parse_email(path: str, extract_body: bool = True, max_body_length: int = 3000) -> str:
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"

    ext = os.path.splitext(path)[1].lower()
    if ext == ".eml":
        return _parse_eml(path, extract_body, max_body_length)
    elif ext == ".msg":
        return _parse_msg(path, extract_body, max_body_length)
    else:
        return "Error: supports only .eml and .msg FormatEmailFile"


def _parse_eml(path: str, extract_body: bool, max_body_length: int) -> str:
    try:
        with open(path, "rb") as f:
            msg = email.message_from_binary_file(f, policy=policy.default)
    except Exception as e:
        return f"ReadEmailfailed: {str(e)[:200]}"

    # information
    subject = _decode_header_value(msg.get("Subject", ""))
    sender = _parse_email_address(str(msg.get("From", "")))
    to = _parse_email_address(str(msg.get("To", "")))
    cc = _parse_email_address(str(msg.get("Cc", "")))
    date = msg.get("Date", "")

    # ParseDate
    date_str = date
    try:
        dt = parsedate_to_datetime(date)
        if dt:
            date_str = dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    lines = [
        f"📧 EmailParseResult",
        f"{'═' * 40}",
        f"Subject: {subject or '(No subject)'}",
        f"Sender: {sender or '(Unknown)'}",
        f"Recipient: {to or '(Unknown)'}",
    ]
    if cc:
        lines.append(f"Cc: {cc}")
    lines.append(f"Date: {date_str}")

    # Attachmentlist
    attachments = []
    body_text = ""
    body_html = ""

    for part in msg.walk():
        content_disposition = str(part.get("Content-Disposition", ""))
        content_type = part.get_content_type()

        # Attachment
        if "attachment" in content_disposition.lower():
            filename = part.get_filename()
            if filename:
                filename = _decode_header_value(filename)
                size = len(part.get_payload(decode=True) or b"")
                attachments.append(f"{filename} ({_format_size(size)})")

        # Body(prefer plain text)
        if extract_body and part.get_content_type() == "text/plain":
            try:
                payload = part.get_content()
                if payload:
                    body_text = payload
            except Exception:
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        body_text = payload.decode("utf-8", errors="replace")
                except Exception:
                    pass

        if extract_body and part.get_content_type() == "text/html" and not body_text:
            try:
                payload = part.get_content()
                if payload:
                    body_html = payload
            except Exception:
                pass

    if attachments:
        lines.append(f"\n📎 Attachment ({len(attachments)} ):")
        for a in attachments:
            lines.append(f"  - {a}")
    else:
        lines.append("\n📎 Attachment: ")

    # Body
    if extract_body:
        body = body_text or body_html
        if body:
            #  HTML
            if body_html and not body_text:
                body = re.sub(r"<[^>]+>", "", body_html)
                body = re.sub(r"\s+", " ", body).strip()

            if len(body) > max_body_length:
                body = body[:max_body_length] + f"\n\n...(Bodytoo long; showing first {max_body_length} characters)"
            lines.append(f"\n{'─' * 40}\n📝 Body:\n{body}")
        else:
            lines.append(f"\n{'─' * 40}\n📝 Body: (BodyContent)")

    return "\n".join(lines)


def _parse_msg(path: str, extract_body: bool, max_body_length: int) -> str:
    """Parse .msg FormatEmail(Outlook)"""
    try:
        import extract_msg
    except ImportError:
        return (
            "Error:  extract-msg support .msg Format: \n"
            "  pip install extract-msg"
        )

    try:
        msg = extract_msg.Message(path)
        msg.getMessage()  # Parsefull content

        lines = [
            f"📧 EmailParseResult (.msg)",
            f"{'═' * 40}",
            f"Subject: {msg.subject or '(No subject)'}",
            f"Sender: {msg.sender or '(Unknown)'}",
            f"Recipient: {msg.to or '(Unknown)'}",
        ]
        if msg.cc:
            lines.append(f"Cc: {msg.cc}")
        if msg.date:
            lines.append(f"Date: {msg.date}")

        # Attachment
        attachments = []
        for att in msg.attachments:
            attachments.append(f"{att.longFilename or att.shortFilename} ({_format_size(att.dataSize)})" if hasattr(att, 'dataSize') else f"{att.longFilename or att.shortFilename}")

        if attachments:
            lines.append(f"\n📎 Attachment ({len(attachments)} ):")
            for a in attachments:
                lines.append(f"  - {a}")
        else:
            lines.append("\n📎 Attachment: ")

        # Body
        if extract_body:
            body = msg.body or msg.getHtmlBody() or ""
            if body:
                # HTML 
                if msg.getHtmlBody() and not msg.body:
                    body = re.sub(r"<[^>]+>", "", body)
                    body = re.sub(r"\s+", " ", body).strip()

                if len(body) > max_body_length:
                    body = body[:max_body_length] + f"\n\n...(Bodytoo long; showing first {max_body_length} characters)"
                lines.append(f"\n{'─' * 40}\n📝 Body:\n{body}")
            else:
                lines.append(f"\n{'─' * 40}\n📝 Body: (BodyContent)")

        return "\n".join(lines)

    except Exception as e:
        return f"Parse .msg Filefailed: {str(e)[:300]}"


# ═══════════════════════════════════════════════════════════════
# Tools: extract email attachment
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="extract_email_attachments",
    description="extractEmailFileinAttachment",
    parameters={
        "path": {"type": "string", "description": "EmailFull file path(.eml or .msg)"},
        "output_dir": {
            "type": "string",
            "description": "AttachmentSave, SaveEmailin'Attachment'Folder",
        },
    },
    category="utility",
    timeout=60,
)
def extract_email_attachments(path: str, output_dir: str = "") -> str:
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"

    ext = os.path.splitext(path)[1].lower()
    if ext == ".eml":
        return _extract_eml_attachments(path, output_dir)
    elif ext == ".msg":
        return _extract_msg_attachments(path, output_dir)
    else:
        return "Error: supports only .eml and .msg Format"


def _extract_eml_attachments(path: str, output_dir: str) -> str:
    try:
        with open(path, "rb") as f:
            msg = email.message_from_binary_file(f, policy=policy.default)
    except Exception as e:
        return f"ReadEmailfailed: {str(e)[:200]}"

    if not output_dir:
        base_dir = os.path.dirname(path)
        output_dir = os.path.join(base_dir, "Attachment")
    os.makedirs(output_dir, exist_ok=True)

    saved = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        filename = part.get_filename()
        if not filename:
            continue
        filename = _decode_header_value(filename)
        if not filename:
            continue

        payload = part.get_payload(decode=True)
        if payload is None:
            continue

        # Path
        safe_name = os.path.basename(filename)
        target = os.path.join(output_dir, safe_name)

        # duplicate-name handling
        if os.path.exists(target):
            base, ext = os.path.splitext(safe_name)
            counter = 1
            while os.path.exists(os.path.join(output_dir, f"{base}_{counter}{ext}")):
                counter += 1
            target = os.path.join(output_dir, f"{base}_{counter}{ext}")

        try:
            with open(target, "wb") as f:
                f.write(payload)
            saved.append(f"  ✅ {safe_name} ({_format_size(len(payload))})")
        except Exception as e:
            saved.append(f"  ❌ {safe_name}: {str(e)[:60]}")

    if not saved:
        return "No attachments found"

    return (
        f"📎 Attachmentextraction completed\n"
        f"Source: {os.path.basename(path)}\n"
        f"Save: {output_dir}\n"
        f"total {len(saved)} Attachment:\n" + "\n".join(saved)
    )


def _extract_msg_attachments(path: str, output_dir: str) -> str:
    try:
        import extract_msg
    except ImportError:
        return "Error:  extract-msg (pip install extract-msg)"

    try:
        msg = extract_msg.Message(path)
        msg.getMessage()

        if not output_dir:
            base_dir = os.path.dirname(path)
            output_dir = os.path.join(base_dir, "Attachment")
        os.makedirs(output_dir, exist_ok=True)

        saved = []
        for att in msg.attachments:
            filename = att.longFilename or att.shortFilename
            if not filename:
                continue

            safe_name = os.path.basename(filename)
            target = os.path.join(output_dir, safe_name)

            if os.path.exists(target):
                base, ext = os.path.splitext(safe_name)
                counter = 1
                while os.path.exists(os.path.join(output_dir, f"{base}_{counter}{ext}")):
                    counter += 1
                target = os.path.join(output_dir, f"{base}_{counter}{ext}")

            try:
                data = att.data
                with open(target, "wb") as f:
                    f.write(data)
                saved.append(f"  ✅ {safe_name} ({_format_size(len(data))})")
            except Exception as e:
                saved.append(f"  ❌ {safe_name}: {str(e)[:60]}")

        if not saved:
            return "No attachments found"
        return (
            f"📎 Attachmentextraction completed\n"
            f"Source: {os.path.basename(path)}\n"
            f"Save: {output_dir}\n"
            f"total {len(saved)} Attachment:\n" + "\n".join(saved)
        )
    except Exception as e:
        return f"extract .msg Attachmentfailed: {str(e)[:300]}"


# ═══════════════════════════════════════════════════════════════
# Tools: batch parse emails
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="batch_parse_emails",
    description="ParseFolderin .eml/.msg EmailFile",
    parameters={
        "directory": {"type": "string", "description": "ContainsEmailFileFolderPath"},
        "recursive": {
            "type": "boolean",
            "description": "Whether to scan subfolders recursively, default false",
        },
    },
    category="utility",
    timeout=120,
)
def batch_parse_emails(directory: str, recursive: bool = False) -> str:
    directory = os.path.abspath(directory)
    if not os.path.isdir(directory):
        return f"Error: folder does not exist'{directory}'"

    # EmailFile
    email_files = []
    if recursive:
        for root, dirs, files in os.walk(directory):
            for fn in files:
                if fn.lower().endswith((".eml", ".msg")):
                    email_files.append(os.path.join(root, fn))
    else:
        for fn in os.listdir(directory):
            full = os.path.join(directory, fn)
            if os.path.isfile(full) and fn.lower().endswith((".eml", ".msg")):
                email_files.append(full)

    if not email_files:
        return f"in'{directory}'inEmailFile(.eml / .msg)"

    email_files.sort()
    results = []
    success = 0
    failed = 0

    for ef in email_files:
        try:
            result = parse_email(ef, extract_body=False)
            # extractkeyinformation
            lines = result.split("\n")
            subject = ""
            sender = ""
            date = ""
            attachments = 0
            for line in lines:
                if line.startswith("Subject:"):
                    subject = line[3:].strip()
                elif line.startswith("Sender:"):
                    sender = line[4:].strip()
                elif line.startswith("Date:"):
                    date = line[3:].strip()
                elif "Attachment" in line and ")" in line:
                    import re
                    m = re.search(r"(\d+)", line)
                    if m:
                        attachments = int(m.group(1))

            results.append(
                f"  ✅ {os.path.basename(ef)}\n"
                f"     Subject: {subject[:50]}\n"
                f"     Sender: {sender[:30]} | Date: {date[:16]} | Attachment: {attachments}"
            )
            success += 1
        except Exception as e:
            results.append(f"  ❌ {os.path.basename(ef)}: {str(e)[:60]}")
            failed += 1

    header = (
        f"📧 EmailParseResult\n"
        f"Scan directory: {directory}\n"
        f"Grand total: {len(email_files)}  | Success: {success} | failed: {failed}\n"
        f"{'═' * 40}\n"
    )
    return header + "\n\n".join(results)
