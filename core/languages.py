from typing import Optional

from config.settings import Settings, settings

SUPPORTED_LANGUAGES = [
    "python",
    "javascript",
    "typescript",
    "go",
    "rust",
    "java",
    "c++",
    "c#",
    "kotlin",
    "swift",
]


def get_active_languages(cfg: Optional[Settings] = None) -> list[str]:
    """The configured `LANGUAGES`, lower-cased, in order (default: the app's settings)."""
    value = (cfg or settings).languages
    return [lang.strip().lower() for lang in value.split(",") if lang.strip()]
