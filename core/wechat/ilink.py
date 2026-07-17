"""iLink Bot API client —— WeChat ClawBot 

API Basicaddress: https://ilinkai.weixin.qq.com
: HTTP/JSON, message
"""

import base64
import json
import os
import random
import time
import threading
import logging
from typing import Optional, Callable
from dataclasses import dataclass, field
from pathlib import Path

import requests

try:
    import qrcode
    from qrcode.image.pil import PilImage
    HAS_QR = True
except ImportError:
    HAS_QR = False

logger = logging.getLogger("astramind.wechat.ilink")

# ---------------------------------------------------------------------------
# 
# ---------------------------------------------------------------------------

BASE_URL = "https://ilinkai.weixin.qq.com"
CDN_URL = "https://novac2c.cdn.weixin.qq.com/c2c"
CHANNEL_VERSION = "1.0.2"
LONGPOLL_TIMEOUT = 35  # getupdates timeout()
BOT_TYPE = 3  # Type

# messageType
MSG_TYPE_USER = 1       # Usersent message
MSG_TYPE_BOT = 2        # Bot sent message

MSG_STATE_NEW = 0       # message
MSG_STATE_GENERATING = 1  # ingenerate
MSG_STATE_FINISH = 2    # generatecompleted

# item_list in type
ITEM_TEXT = 1
ITEM_IMAGE = 2
ITEM_VOICE = 3
ITEM_FILE = 4
ITEM_VIDEO = 5

# Error
ERR_SESSION_EXPIRED = -14  # bot_token , Sign in

# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

@dataclass
class BotSession:
    """ Bot Sign insession"""
    bot_token: str = ""
    base_url: str = BASE_URL
    bot_id: str = ""        # ilink_bot_id
    user_id: str = ""       # ilink_user_id
    updates_buf: str = ""   # getupdates 

    def is_valid(self) -> bool:
        return bool(self.bot_token)


@dataclass
class WeChatMessage:
    """ParseWeChatmessage"""
    from_user: str = ""
    to_user: str = ""
    text: str = ""
    msg_type: int = 0       #  message_type
    context_token: str = ""
    group_id: str = ""
    items: list = field(default_factory=list)  #  item_list

    def is_text(self) -> bool:
        return any(it.get("type") == ITEM_TEXT for it in self.items)

    def get_text(self) -> str:
        for it in self.items:
            if it.get("type") == ITEM_TEXT:
                return it.get("text_item", {}).get("text", "")
        return ""


# ---------------------------------------------------------------------------
# UIN generate()
# ---------------------------------------------------------------------------

def _make_uin() -> str:
    """generate X-WECHAT-UIN """
    uin = random.getrandbits(32)
    return base64.b64encode(str(uin).encode()).decode()


def _make_headers(bot_token: str) -> dict:
    return {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "X-WECHAT-UIN": _make_uin(),
        "Authorization": f"Bearer {bot_token}",
    }


# ---------------------------------------------------------------------------
# iLink Bot API client
# ---------------------------------------------------------------------------

class ILinkClient:
    """iLink Bot API client — Sign in / message / message / Fileupload"""

    def __init__(self, session_path: str = "data/wechat_session.json"):
        self.session_path = Path(session_path)
        self.session = BotSession()
        self._running = False
        self._poll_thread: Optional[threading.Thread] = None
        self._on_message: Optional[Callable] = None
        self._on_error: Optional[Callable] = None
        self._load_session()

    # ──── session ────

    def _load_session(self):
        """ Bot session"""
        if self.session_path.exists():
            try:
                data = json.loads(self.session_path.read_text(encoding="utf-8"))
                self.session = BotSession(**data)
                logger.info("Session loaded: bot_id=%s", self.session.bot_id)
            except Exception as e:
                logger.warning("Failed to load session: %s", e)

    def _save_session(self):
        """session"""
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "bot_token": self.session.bot_token,
            "base_url": self.session.base_url,
            "bot_id": self.session.bot_id,
            "user_id": self.session.user_id,
            "updates_buf": self.session.updates_buf,
        }
        self.session_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        logger.info("Session saved: bot_id=%s", self.session.bot_id)

    # ──── Sign inFlow ────

    def _get_qrcode(self) -> Optional[dict]:
        """Sign in, Return {qrcode, qrcode_img_content}"""
        try:
            resp = requests.get(
                f"{BASE_URL}/ilink/bot/get_bot_qrcode",
                params={"bot_type": BOT_TYPE},
                timeout=15,
            )
            data = resp.json()
            if data.get("ret") == 0:
                qrcode = data.get("qrcode", "")
                img_url = data.get("qrcode_img_content", "")
                logger.info("QR code obtained: %s...", qrcode[:20] if qrcode else "empty")
                return {"qrcode": qrcode, "img_url": img_url}
            else:
                logger.error("Get QR code failed: %s", data)
                return None
        except Exception as e:
            logger.error("Get QR code error: %s", e)
            return None

    def _poll_qrcode(self, qrcode: str) -> Optional[dict]:
        """Status, ReturnSign inResult"""
        url = f"{BASE_URL}/ilink/bot/get_qrcode_status"
        for attempt in range(60):  # etc. 60 
            try:
                resp = requests.get(url, params={"qrcode": qrcode}, timeout=35)
                data = resp.json()
                status = data.get("status", "")
                if status == "confirmed":
                    logger.info("QR code confirmed! Login success.")
                    return data  # { bot_token, baseurl, ilink_bot_id, ilink_user_id, ... }
                elif status == "expired":
                    logger.warning("QR code expired")
                    return None
                elif status == "scaned":
                    logger.info("QR code scanned, waiting for confirm...")
                # status == "wait" 
            except Exception as e:
                logger.warning("QR poll error: %s", e)
            time.sleep(1)
        logger.warning("QR poll timeout")
        return None

    def login(self) -> bool:
        """Sign inFlow:  →  → Result"""
        if self.session.is_valid():
            logger.info("Already logged in: bot_id=%s", self.session.bot_id)
            return True

        logger.info("=" * 50)
        logger.info("  WeChatSign in")
        logger.info("  scan the QR code below with WeChat")
        logger.info("=" * 50)

        qr_data = self._get_qrcode()
        if not qr_data:
            return False
        qrcode_id = qr_data["qrcode"]
        qr_url = qr_data["img_url"]

        logger.info("QR Code URL: %s", qr_url)
        print(f"\n  {'=' * 46}")
        print(f"  scan the QR code below with WeChat")
        print(f"  {'=' * 46}\n")
        if HAS_QR:
            try:
                qr = qrcode.QRCode(border=2, box_size=1)
                qr.add_data(qr_url)
                qr.print_ascii(tty=True)
                print()
            except Exception as e:
                logger.debug("QR ascii failed: %s", e)
                print(f"  URL: {qr_url}\n")
        else:
            print(f"  URL: {qr_url}\n")

        result = self._poll_qrcode(qrcode_id)
        if not result:
            logger.error("Login failed or timeout")
            return False

        self.session.bot_token = result.get("bot_token", "")
        self.session.base_url = result.get("baseurl", BASE_URL)
        self.session.bot_id = result.get("ilink_bot_id", "")
        self.session.user_id = result.get("ilink_user_id", "")
        self.session.updates_buf = ""
        self._save_session()
        logger.info("Login success! bot_id=%s", self.session.bot_id)
        return True

    def logout(self):
        """Sign inStatus"""
        self.session = BotSession()
        if self.session_path.exists():
            self.session_path.unlink()
        logger.info("Logged out")

    # ──── message()────

    def get_updates(self) -> list[WeChatMessage]:
        """message, Returnmessagelist"""
        if not self.session.is_valid():
            logger.error("Not logged in")
            return []

        url = f"{self.session.base_url}/ilink/bot/getupdates"
        payload = {
            "get_updates_buf": self.session.updates_buf,
            "base_info": {"channel_version": CHANNEL_VERSION},
        }

        try:
            resp = requests.post(
                url,
                headers=_make_headers(self.session.bot_token),
                json=payload,
                timeout=LONGPOLL_TIMEOUT + 5,
            )
            data = resp.json()
        except requests.Timeout:
            # timeoutyesnormal
            return []
        except Exception as e:
            logger.warning("get_updates error: %s", e)
            return []

        # check session 
        ret = data.get("ret", 0)
        if ret == ERR_SESSION_EXPIRED:
            logger.error("Session expired, need re-login")
            self.session = BotSession()
            self._save_session()
            if self._on_error:
                self._on_error("session_expired")
            return []

        if ret != 0:
            logger.warning("get_updates ret=%d: %s", ret, data.get("errmsg", ""))
            return []

        # 
        buf = data.get("get_updates_buf", "")
        if buf:
            self.session.updates_buf = buf
            self._save_session()

        # Parsemessage
        raw_msgs = data.get("msgs", [])
        result = []
        for raw in raw_msgs:
            msg = WeChatMessage(
                from_user=raw.get("from_user_id", ""),
                to_user=raw.get("to_user_id", ""),
                msg_type=raw.get("message_type", 0),
                context_token=raw.get("context_token", ""),
                group_id=raw.get("group_id", ""),
                items=raw.get("item_list", []),
            )
            msg.text = msg.get_text()
            result.append(msg)

        return result

    # ──── messageSend ────

    def send_message(
        self,
        to_user: str,
        text: str,
        context_token: str = "",
    ) -> bool:
        """SendtextmessageWeChat"""
        if not self.session.is_valid():
            return False

        url = f"{self.session.base_url}/ilink/bot/sendmessage"
        payload = {
            "msg": {
                "to_user_id": to_user,
                "message_type": MSG_TYPE_BOT,
                "message_state": MSG_STATE_FINISH,
                "context_token": context_token,
                "item_list": [
                    {"type": ITEM_TEXT, "text_item": {"text": text}}
                ],
            },
            "base_info": {"channel_version": CHANNEL_VERSION},
        }

        try:
            resp = requests.post(
                url,
                headers=_make_headers(self.session.bot_token),
                json=payload,
                timeout=15,
            )
            data = resp.json()
            # Successyesempty {} orContains ret=0
            if data.get("ret") == 0 or data == {}:
                if data == {}:
                    logger.info("send_message success (empty response)")
                return True
            else:
                logger.warning("send_message failed: status=%d body=%s headers=%s",
                    resp.status_code, resp.text[:500], dict(resp.headers))
                return False
        except Exception as e:
            logger.warning("send_message error: %s", e)
            return False

    def send_typing(self, to_user: str):
        """Send"typing"Status"""
        if not self.session.is_valid():
            return

        url = f"{self.session.base_url}/ilink/bot/sendtyping"
        payload = {
            "to_user_id": to_user,
            "base_info": {"channel_version": CHANNEL_VERSION},
        }
        try:
            requests.post(
                url,
                headers=_make_headers(self.session.bot_token),
                json=payload,
                timeout=10,
            )
        except Exception:
            pass

    # ──── Fileupload(SendFile)────

    def get_upload_url(self) -> Optional[dict]:
        """ CDN nameuploadparameter"""
        if not self.session.is_valid():
            return None

        url = f"{self.session.base_url}/ilink/bot/getuploadurl"
        payload = {"base_info": {"channel_version": CHANNEL_VERSION}}

        try:
            resp = requests.post(
                url,
                headers=_make_headers(self.session.bot_token),
                json=payload,
                timeout=15,
            )
            data = resp.json()
            if data.get("ret") == 0:
                return data.get("upload_param")  # Containsupload URL andTableFields
        except Exception as e:
            logger.warning("get_upload_url error: %s", e)
        return None

    # ──── message ────

    def set_on_message(self, callback: Callable[[WeChatMessage], None]):
        """Settingsmessageprocess"""
        self._on_message = callback

    def set_on_error(self, callback: Callable[[str], None]):
        """SettingsError"""
        self._on_error = callback

    # ────  ────

    def start_polling(self):
        """startbackground message polling"""
        if self._running:
            return
        self._running = True
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()
        logger.info("Polling started")

    def stop_polling(self):
        """Stopbackground message polling"""
        self._running = False
        logger.info("Polling stopped")

    def _poll_loop(self):
        """background"""
        while self._running:
            if not self.session.is_valid():
                logger.warning("Session invalid in poll loop")
                time.sleep(5)
                continue

            try:
                msgs = self.get_updates()
                for msg in msgs:
                    if self._on_message:
                        try:
                            self._on_message(msg)
                        except Exception as e:
                            logger.error("Message handler error: %s", e)
            except Exception as e:
                logger.error("Poll loop error: %s", e)
                time.sleep(3)
