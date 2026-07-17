"""Feishu/Lark bridge for AstraMindAdapter.

Feishu inbound messages are forwarded to AstraMindAdapter chat streams, and
streamed replies are sent back through the Feishu channel.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

from loguru import logger

from nanobot.bus.events import InboundMessage, OutboundMessage
from nanobot.bus.queue import MessageBus

if TYPE_CHECKING:
    from nanobot.adapter import AstraMindAdapter


class FeishuBridge:
    """Forward Feishu messages to AstraMindAdapter and return replies."""

    def __init__(self, adapter: AstraMindAdapter) -> None:
        self.adapter = adapter
        self.bus = MessageBus()
        self.channel: Any = None
        self._running = False
        self._feishu_task: asyncio.Task | None = None
        self._inbound_task: asyncio.Task | None = None
        self._session_locks: dict[str, asyncio.Lock] = {}

    async def start(self) -> None:
        """Start the Feishu bridge from channels.feishu configuration."""
        feishu_cfg = self.adapter.config.get("channels", {}).get("feishu", {})
        if not feishu_cfg.get("enabled"):
            logger.info("Feishu bridge disabled: channels.feishu.enabled=false")
            return

        from nanobot.channels.feishu import FeishuChannel

        app_id = feishu_cfg.get("app_id", "")
        app_secret = feishu_cfg.get("app_secret", "")
        if not app_id or not app_secret:
            logger.error(
                "Feishu bridge requires channels.feishu.app_id and app_secret in config.yaml"
            )
            return

        self._running = True

        self.channel = FeishuChannel(feishu_cfg, self.bus)

        # Start the Feishu WebSocket connection in the background.
        self._feishu_task = asyncio.create_task(self.channel.start())

        self._inbound_task = asyncio.create_task(self._inbound_loop())

        logger.info("Feishu bridge started; waiting for WebSocket messages")

    async def stop(self) -> None:
        """Stop the Feishu bridge."""
        self._running = False
        if self.channel:
            await self.channel.stop()
        for task in (self._feishu_task, self._inbound_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        logger.info("Feishu bridge stopped")

    async def _inbound_loop(self) -> None:
        """Consume Feishu messages from the message bus."""
        while self._running:
            try:
                msg = await asyncio.wait_for(
                    self.bus.consume_inbound(), timeout=1.0
                )
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

            if msg.channel != "feishu":
                continue

            asyncio.create_task(self._process_message(msg))

    async def _process_message(self, msg: InboundMessage) -> None:
        """Process one Feishu message."""
        chat_id = msg.chat_id
        sid = msg.session_key
        content = msg.content or ""
        message_id = msg.metadata.get("message_id", "") if msg.metadata else ""

        # Serialize messages by session to preserve chat history order.
        lock = self._session_locks.setdefault(sid, asyncio.Lock())
        async with lock:
            try:
                await self._handle_with_stream(chat_id, sid, content, message_id, msg.media)
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.exception("Feishu message processing failed (chat_id={}): {}", chat_id, e)
                await self._send_error(chat_id, f"Message processing error: {str(e)[:100]}")

    async def _handle_with_stream(
        self,
        chat_id: str,
        sid: str,
        content: str,
        message_id: str,
        media: list[str] | None = None,
    ) -> None:
        """Stream chat output to Feishu."""
        has_any_output = False

        async for event_str in self.adapter.chat_stream(
            query=content, sid=sid, files=media or None
        ):
            try:
                event = json.loads(event_str)
            except json.JSONDecodeError:
                continue

            phase = event.get("phase", "")

            if phase == "think_token":
                token = event.get("token", "")
                if token:
                    has_any_output = True
                    await self._send_tool_hint(chat_id, token)

            elif phase == "answer":
                token = event.get("token", "")
                if token:
                    has_any_output = True
                    await self._send_delta(chat_id, token, message_id)

            elif phase == "error":
                err = event.get("message", "Unknown error")
                await self._send_error(chat_id, err)
                await self._send_stream_end(chat_id, message_id)
                return

            elif phase == "done":
                if not has_any_output:
                    # No text was streamed; usually the model only used tools.
                    await self._send_delta(chat_id, "completed ✅", message_id)
                await self._send_stream_end(chat_id, message_id)
                return

        await self._send_stream_end(chat_id, message_id)

    # ── Feishu message sending ──

    async def _send_delta(self, chat_id: str, text: str, message_id: str = "") -> None:
        """Send a streamed text delta."""
        if not self.channel:
            return
        meta: dict[str, Any] = {}
        if message_id:
            meta["message_id"] = message_id
        try:
            await self.channel.send_delta(chat_id, text, meta)
        except Exception as e:
            logger.warning("Feishu send_delta failed: {}", e)

    async def _send_tool_hint(self, chat_id: str, text: str) -> None:
        """Send a tool-call hint."""
        if not self.channel:
            return
        try:
            await self.channel.send_delta(chat_id, text, {"_tool_hint": True})
        except Exception as e:
            logger.warning("Feishu tool hint send failed: {}", e)

    async def _send_stream_end(self, chat_id: str, message_id: str = "") -> None:
        """"""
        if not self.channel:
            return
        meta: dict[str, Any] = {"_stream_end": True}
        if message_id:
            meta["message_id"] = message_id
        try:
            await self.channel.send_delta(chat_id, "", meta)
        except Exception as e:
            logger.warning("Feishu stream end send failed: {}", e)

    async def _send_error(self, chat_id: str, err_msg: str) -> None:
        """Send an error message."""
        if not self.channel:
            return
        try:
            await self.channel.send(
                OutboundMessage(
                    channel="feishu",
                    chat_id=chat_id,
                    content=f"❌ {err_msg}",
                )
            )
        except Exception as e:
            logger.warning("Feishu error message send failed: {}", e)
