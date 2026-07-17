"""WeComclient —— custom appmessage

Send: HTTP API()
: supportMode
  1. WebSocket connection(,  URL)
  2. HTTP Callback(custom app,  URL/HTTPS)
"""

import json
import logging
import time
import threading
from typing import Optional, Callable
from dataclasses import dataclass, field

import requests

logger = logging.getLogger("astramind.wechat.work")

API_BASE = "https://qyapi.weixin.qq.com/cgi-bin"
TOKEN_EXPIRE_BUFFER = 300  # first 5 Refresh Token


@dataclass
class WorkConfig:
    """WeComconfiguration"""
    corp_id: str = ""
    agent_id: str = ""
    corp_secret: str = ""


@dataclass
class WorkMessage:
    """WeCommessage"""
    from_user: str = ""
    content: str = ""
    msg_type: str = "text"
    msg_id: str = ""
    chat_type: str = "single"  # single / group


class WorkClient:
    """WeCom API client"""

    def __init__(self, config: WorkConfig = None):
        self.config = config or WorkConfig()
        self._token = ""
        self._token_expires = 0

    def is_configured(self) -> bool:
        return bool(self.config.corp_id and self.config.corp_secret)

    # ──── Token Admin ────

    def _get_token(self) -> str:
        """ access_token(cacheRefresh)"""
        if self._token and time.time() < self._token_expires:
            return self._token

        url = f"{API_BASE}/gettoken"
        params = {
            "corpid": self.config.corp_id,
            "corpsecret": self.config.corp_secret,
        }
        try:
            resp = requests.get(url, params=params, timeout=10)
            data = resp.json()
            if data.get("errcode") == 0:
                self._token = data["access_token"]
                self._token_expires = time.time() + data["expires_in"] - TOKEN_EXPIRE_BUFFER
                logger.info("Token refreshed, expires in %ds", data["expires_in"])
                return self._token
            else:
                logger.error("Get token failed: %s", data)
                return ""
        except Exception as e:
            logger.error("Get token error: %s", e)
            return ""

    # ──── Sendmessage ────

    def send_text(self, to_user: str, content: str, agent_id: str = "") -> bool:
        """SendtextmessageWeCom"""
        token = self._get_token()
        if not token:
            return False

        url = f"{API_BASE}/message/send?access_token={token}"
        payload = {
            "touser": to_user,
            "msgtype": "text",
            "agentid": int(agent_id or self.config.agent_id),
            "text": {"content": content},
        }

        try:
            resp = requests.post(url, json=payload, timeout=15)
            data = resp.json()
            if data.get("errcode") == 0:
                logger.info("Sendmessage %s: %.60s", to_user, content)
                return True
            else:
                logger.error("Send message failed: %s", data)
                return False
        except Exception as e:
            logger.error("Send message error: %s", e)
            return False

    def send_markdown(self, to_user: str, content: str, agent_id: str = "") -> bool:
        """Send Markdown message"""
        token = self._get_token()
        if not token:
            return False

        url = f"{API_BASE}/message/send?access_token={token}"
        payload = {
            "touser": to_user,
            "msgtype": "markdown",
            "agentid": int(agent_id or self.config.agent_id),
            "markdown": {"content": content},
        }

        try:
            resp = requests.post(url, json=payload, timeout=15)
            data = resp.json()
            return data.get("errcode") == 0
        except Exception as e:
            logger.error("Send markdown error: %s", e)
            return False

    # ──── connection ────

    def test_connection(self) -> tuple[bool, str]:
        """WeComconnectionyesnonormal"""
        token = self._get_token()
        if not token:
            return False, " Token failed, check CorpID and Secret"

        # : information
        url = f"{API_BASE}/agent/get?access_token={token}&agentid={self.config.agent_id}"
        try:
            resp = requests.get(url, timeout=10)
            data = resp.json()
            if data.get("errcode") == 0:
                name = data.get("name", "Unknown")
                return True, f"connection succeeded!: {name}"
            else:
                return False, data.get("errmsg", "Unknown error")
        except Exception as e:
            return False, str(e)


# ──── WebSocket message(Mode)────

class WorkWSReceiver:
    """WeCom WebSocket message

    allowconnectionWeCommessage,  URL.
    WeCombackground''.
    """

    WS_URL = "wss://openws.work.weixin.qq.com"

    def __init__(self, bot_id: str = "", secret: str = ""):
        self.bot_id = bot_id
        self.secret = secret
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self.on_message: Optional[Callable] = None

    def start(self):
        """start WebSocket (,  websocket )"""
        logger.info("WebSocket receiver:  websocket-client ")
        logger.info("pip install websocket-client")
        # TODO:  WebSocket connection

    def stop(self):
        self._running = False
