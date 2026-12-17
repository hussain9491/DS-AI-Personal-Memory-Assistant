"""AI Personal Memory Assistant - local memories, Trie search, Gemini AI."""

from .ai_assistant import AIAssistant
from .memory_store import MemoryStore
from .models import Memory
from .supabase_store import SupabaseMemoryStore
from .trie import Trie

__all__ = ["AIAssistant", "Memory", "MemoryStore", "SupabaseMemoryStore", "Trie"]
__version__ = "1.0.0"
