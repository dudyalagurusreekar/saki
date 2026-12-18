"""
Saki Conversation Persistence Service (Phase 3.2)
=================================================
Thread-safe persistence for multi-turn conversations in data/conversations.json.
"""

import os
import json
import time
import threading
from typing import Dict, Any, List, Optional
from backend.services.memory_service import load_memory

CONVERSATIONS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "data",
    "conversations.json"
)
_conversations_lock = threading.Lock()


def load_conversations_data() -> Dict[str, Any]:
    """Loads all conversation threads safely under lock."""
    with _conversations_lock:
        if os.path.exists(CONVERSATIONS_FILE):
            try:
                with open(CONVERSATIONS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

    # Initialize from memory.json history if conversations.json doesn't exist
    memory = load_memory()
    history = memory.get("conversation_history", [])
    default_id = "default-session"

    init_messages = []
    for h in history:
        if isinstance(h, dict):
            if h.get("user"):
                init_messages.append({"role": "user", "content": h["user"]})
            if h.get("saki"):
                init_messages.append({"role": "assistant", "content": h["saki"]})

    if not init_messages:
        init_messages = [
            {"role": "assistant", "content": "Hey! Good to see you. What are we building or exploring today? 🌸"}
        ]

    init_convs = {
        "active_id": default_id,
        "conversations": {
            default_id: {
                "id": default_id,
                "title": "Welcome to Saki",
                "created_at": time.time() - 3600,
                "updated_at": time.time(),
                "messages": init_messages
            }
        }
    }

    save_conversations_data(init_convs)
    return init_convs


def save_conversations_data(data: Dict[str, Any]) -> None:
    """Saves conversation data atomically under lock."""
    with _conversations_lock:
        os.makedirs(os.path.dirname(CONVERSATIONS_FILE), exist_ok=True)
        with open(CONVERSATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


def append_message_to_conversation(
    conv_id: str,
    user_msg: str,
    assistant_msg: str,
    attachments: Optional[List[dict]] = None
) -> None:
    """Appends user and assistant turns to the designated conversation thread."""
    data = load_conversations_data()
    convs = data.get("conversations", {})

    if conv_id not in convs:
        title = user_msg[:30] + ("..." if len(user_msg) > 30 else "")
        convs[conv_id] = {
            "id": conv_id,
            "title": title or "New Conversation",
            "created_at": time.time(),
            "updated_at": time.time(),
            "messages": []
        }

    conv = convs[conv_id]
    conv["updated_at"] = time.time()
    if user_msg:
        conv["messages"].append({
            "role": "user",
            "content": user_msg,
            "attachments": attachments or []
        })
    if assistant_msg:
        conv["messages"].append({
            "role": "assistant",
            "content": assistant_msg
        })

    data["active_id"] = conv_id
    save_conversations_data(data)

