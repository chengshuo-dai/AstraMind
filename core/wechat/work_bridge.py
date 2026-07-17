"""WeCombridge —— connectionAstraMindWeComcustom app

: 
  WeComservice → HTTP/Callback → AstraMindFastAPI → CoreAgentprocess → replySend
                                                                       ↓
                                                          WeComHTTP API

firstitems: 
  1. WeCombackgroundcustom app,  CorpID / AgentID / Secret
  2. configurationURLAstraMindservice(, orUsefrp/ngrok)
  3. AstraMindservicerowbridge
"""

import logging
import time
import hashlib
import xml.etree.ElementTree as ET
from typing import Optional

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from nanobot.adapter import AstraMindAdapter
from core.wechat.work import WorkClient, WorkConfig, WorkMessage

logger = logging.getLogger("astramind.wechat.work_bridge")

# 
_bridge: Optional["WorkBridge"] = None


class WorkBridge:
    """WeCombridge"""

    def __init__(self):
        self.client = WorkClient()
        self.adapter: Optional[AstraMindAdapter] = None
        self._conv_map: dict[str, str] = {}
        self._conv_lock = threading.Lock()

    def configure(self, corp_id: str, agent_id: str, corp_secret: str):
        """configure WeCom parameters"""
        self.client.config = WorkConfig(
            corp_id=corp_id,
            agent_id=agent_id,
            corp_secret=corp_secret,
        )
        logger.info("Work WeChat configured")

    def is_ready(self) -> bool:
        return self.client.is_configured()

    def _get_conv_id(self, user_id: str) -> str:
        with self._conv_lock:
            if user_id not in self._conv_map:
                import uuid
                self._conv_map[user_id] = f"ww_{uuid.uuid4().hex[:12]}"
            return self._conv_map[user_id]

    def handle_message(self, msg: WorkMessage) -> Optional[str]:
        """processitemsWeCommessage, ReturnreplyContent"""
        import asyncio
        if not self.adapter:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self.adapter = AstraMindAdapter()
            loop.close()

        logger.info(" << %s: %.60s", msg.from_user, msg.content)

        conv_id = self._get_conv_id(msg.from_user)

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            reply = loop.run_until_complete(self.adapter.chat(msg.content, session_id=conv_id))
            loop.close()
            return reply
        except Exception as e:
            logger.error("Agent error: %s", e)
            return f"Sorry, processing failed:{str(e)[:100]}"

    def send_reply(self, to_user: str, text: str) -> bool:
        """SendreplyWeCom"""
        return self.client.send_text(to_user, text)

    def test(self) -> tuple[bool, str]:
        """Test connection"""
        return self.client.test_connection()


import threading

# ──── FastAPI  ────

router = APIRouter(prefix="/api/work", tags=["WeCom"])


class WorkConfigForm(BaseModel):
    corp_id: str
    agent_id: str
    corp_secret: str


@router.post("/configure")
def configure_work(req: WorkConfigForm):
    """configure WeCom parameters"""
    global _bridge
    if not _bridge:
        _bridge = WorkBridge()
    _bridge.configure(req.corp_id, req.agent_id, req.corp_secret)
    return {"status": "ok", "message": "configuration saved"}


@router.get("/status")
def work_status():
    """WeComconnectionStatus"""
    global _bridge
    if not _bridge or not _bridge.is_ready():
        return {"configured": False}
    ok, msg = _bridge.test()
    return {"configured": True, "connected": ok, "message": msg}


@router.post("/callback")
async def work_callback(request: Request):
    """WeCommessage(XMLFormat)"""
    global _bridge
    if not _bridge or not _bridge.is_ready():
        return Response(content="not configured", status_code=200)

    body = await request.body()
    xml_text = body.decode("utf-8")

    try:
        root = ET.fromstring(xml_text)
        msg_type = root.findtext("MsgType", "")
        content = root.findtext("Content", "")
        from_user = root.findtext("FromUserName", "")
        msg_id = root.findtext("MsgId", "")
    except Exception as e:
        logger.warning("Parse callback XML error: %s", e)
        return Response(content="ok")

    if msg_type != "text" or not content:
        return Response(content="ok")

    msg = WorkMessage(
        from_user=from_user,
        content=content,
        msg_type=msg_type,
        msg_id=msg_id,
    )

    reply = _bridge.handle_message(msg)
    if reply:
        _bridge.send_reply(from_user, reply)

    return Response(content="ok")


@router.get("/callback")
async def work_callback_verify(
    msg_signature: str = "",
    timestamp: str = "",
    nonce: str = "",
    echostr: str = "",
):
    """WeComURLverification"""
    return Response(content=echostr)
