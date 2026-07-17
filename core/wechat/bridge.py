"""WeChat ↔ AstraMind Agent bridge

WeChatmessage → call CoreAgent process → replyWeChat
"""

import logging
import threading
import time
from typing import Optional

from nanobot.adapter import AstraMindAdapter
from core.wechat.ilink import ILinkClient, WeChatMessage

logger = logging.getLogger("astramind.wechat.bridge")


class WeChatBridge:
    """WeChatbridge: WeChatmessageAstraMind Agent"""

    def __init__(self, session_path: str = "data/wechat_session.json"):
        self.client = ILinkClient(session_path=session_path)
        self.adapter: Optional[AstraMindAdapter] = None
        self._conv_map: dict[str, str] = {}  # wechat_user_id → astramind_conv_id

        # 
        self.client.set_on_message(self._handle_message)
        self.client.set_on_error(self._handle_error)

    # ────  ────

    def start(self):
        """startWeChatbridge(Sign in + start pollingmessage)"""
        logger.info("Starting WeChat Bridge...")

        #  Agent
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.adapter = AstraMindAdapter()
        loop.close()
        logger.info("AstraMindAdapter initialized")

        # Sign in
        if not self.client.login():
            logger.error("WeChat login failed")
            return False

        # start pollingmessage
        self.client.start_polling()
        logger.info("WeChat Bridge started")
        return True

    def stop(self):
        """Stopbridge"""
        self.client.stop_polling()
        logger.info("WeChat Bridge stopped")

    # ──── messageprocess ────

    def _get_conv_id(self, wechat_user: str) -> str:
        """orAstraMindChat ID"""
        if wechat_user not in self._conv_map:
            import uuid
            conv_id = f"wx_{uuid.uuid4().hex[:12]}"
            self._conv_map[wechat_user] = conv_id
            logger.info("New conversation for %s: %s", wechat_user, conv_id)
        return self._conv_map[wechat_user]

    def _handle_message(self, msg: WeChatMessage):
        """processWeChatmessage"""
        if not self.adapter:
            return

        # processtextmessage
        text = msg.get_text()
        if not text:
            logger.debug("Skipping non-text message from %s", msg.from_user)
            return

        logger.info("WeChat << %s: %s", msg.from_user, text[:80])

        # Send"typing"Status
        self.client.send_typing(msg.from_user)

        # Settingssession ID, AstraMindChat
        conv_id = self._get_conv_id(msg.from_user)

        # callAstraMind Agent process(, WeChatsupport)
        try:
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            reply = loop.run_until_complete(self.adapter.chat(text, session_id=conv_id))
            loop.close()
        except Exception as e:
            logger.error("Agent chat error: %s", e)
            reply = f"Sorry, processing failed:{str(e)[:100]}"

        if not reply:
            reply = ", ."

        # SendreplyWeChat
        success = self.client.send_message(
            to_user=msg.from_user,
            text=reply,
            context_token=msg.context_token,
        )

        if success:
            logger.info("WeChat >> %s: %s", msg.from_user, reply[:80])
        else:
            logger.error("Failed to send reply to %s", msg.from_user)

    def _handle_error(self, error: str):
        """processError"""
        if error == "session_expired":
            logger.warning("Session expired, attempting re-login...")
            # try
            if self.client.login():
                logger.info("Re-login success")
            else:
                logger.error("Re-login failed, please restart")
