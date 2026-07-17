from collections import deque
from core.logger import setup_logger

logger = setup_logger("astramind.memory")


class ConversationMemory:
    """multi-chat memory store —— each chat has its own sliding window"""

    def __init__(self, max_messages: int = 40):
        self.max_messages = max_messages
        self._stores: dict[str, deque] = {}

    def get_all(self, conv_id: str) -> list[dict]:
        """get all messages for a chat"""
        store = self._stores.get(conv_id)
        return list(store) if store else []

    def add(self, conv_id: str, role: str, content: str):
        """append message to a chat"""
        if conv_id not in self._stores:
            self._stores[conv_id] = deque(maxlen=self.max_messages)
        self._stores[conv_id].append({"role": role, "content": content})

    def clear(self, conv_id: str):
        """clear chat memory"""
        if conv_id in self._stores:
            self._stores[conv_id].clear()
            logger.debug("Memory cleared: conv=%s", conv_id)

    def drop(self, conv_id: str):
        """delete chat memory completely"""
        self._stores.pop(conv_id, None)

    def load_from_list(self, conv_id: str, messages: list[dict]):
        """messagelistChat(used to restore history)"""
        if not messages:
            return
        store = deque(maxlen=self.max_messages)
        for m in messages:
            store.append({"role": m["role"], "content": m["content"]})
        self._stores[conv_id] = store
        logger.debug("Memory loaded: conv=%s (%d messages)", conv_id, len(store))

    def __len__(self):
        return len(self._stores)


class SummaryMemory:
    """long-chat summary compaction memory

    keep the latest k full chat turns + summaries of earlier chat turns, avoid token overflow.
    """

    def __init__(self, recent_rounds: int = 4, max_summary_chars: int = 2000):
        self.recent_rounds = recent_rounds
        self.max_summary_chars = max_summary_chars
        self.full_history: list[dict] = []
        self.summary: str = ""

    def add(self, role: str, content: str):
        self.full_history.append({"role": role, "content": content})

    def get_all(self) -> list[dict]:
        return self.full_history

    def get_compressed(self) -> list[dict]:
        """Returnmessagelist: Summary + recent turns"""
        result = []
        if self.summary:
            result.append({
                "role": "system",
                "content": f"[HistoryChatSummary]\n{self.summary}",
            })
        recent = self.full_history[-(self.recent_rounds * 2):]
        result.extend(recent)
        return result

    def compress(self, model_adapter, prompt: str = ""):
        """callmodelChatrunSummary"""
        if len(self.full_history) <= self.recent_rounds * 2:
            return

        old = self.full_history[: -(self.recent_rounds * 2)]
        if not old:
            return

        old_text = "\n".join(
            f"{m['role']}: {m['content'][:300]}" for m in old
        )
        sys_prompt = prompt or "use one paragraph(no more than 300 words)summarize the key content and facts of this chat: "
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"Conversation records: \n{old_text}\n\nplease summarize: "},
        ]

        try:
            self.summary = model_adapter.chat(messages)[: self.max_summary_chars]
            logger.info("Memory compressed: %d messages -> %d chars summary",
                         len(old), len(self.summary))
        except Exception as e:
            logger.warning("Memory compression failed: %s", e)

    def clear(self):
        self.full_history.clear()
        self.summary = ""

    def __len__(self):
        return len(self.full_history)
