"""Small, deterministic Arabic-first conversation title generation."""
from __future__ import annotations
import re
import unicodedata


def build_conversation_title(message: str) -> str:
    """Build a concise topic title from a user's message; greetings remain untitled."""
    text = unicodedata.normalize("NFKC", str(message or ""))
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[*_#>]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .،؛:!?؟-")
    folded = text.casefold()

    if re.fullmatch(r"(?:مرحبا|مرحباً|اهلا|أهلاً|السلام عليكم|صباح الخير|مساء الخير|hi|hello|hey)", folded):
        return "محادثة جديدة"

    rules = (
        ((r"نسم|نختار لك اسماً|اختيار اسم|اسم.*مساعد|name.*assistant|name you",), "اختيار اسم للمساعد المحلي"),
        ((r"\bidentity\b|\bnot deyaa\b|هوية المساعد|تصحيح الهوية",), "تصحيح هوية المساعد"),
        ((r"جرد|استعرض|اعرض|كل.*الذاكر|محتويات الذاكر|memory inventory|list.*memories",), "جرد الذاكرة الدائمة"),
        ((r"ذاكر|memory",), "مراجعة الذاكرة الدائمة"),
        ((r"mariadb|mysql|قاعدة البيانات|قواعد البيانات",), "تطوير قاعدة البيانات"),
        ((r"github|مستودع|مستودعات",), "مراجعة مستودعات GitHub"),
        ((r"كريم|توصيل|هودي|زي السائق|كابتن",), "تصميم زي كابتن التوصيل"),
        ((r"ماذا تعرف عن|معلومات عن|who is|tell me about",), "معلومات عن ضياء"),
        ((r"مساعد شخصي|المساعد الشخصي|personal assistant|qwen",), "تطوير المساعد الشخصي"),
        ((r"ريلز|reels|محتوى",), "صناعة المحتوى والريلز"),
        ((r"سبح|أحجار|احجار|كريمة|تحف",), "تجارة الأحجار والسبح"),
    )
    for patterns, title in rules:
        if any(re.search(pattern, folded) for pattern in patterns):
            return title

    prefixes = (
        r"^(?:لو سمحت|من فضلك|ممكن|بدي|اريد|أريد|أحتاج|احتاج|ساعدني|خلينا|خلّينا|احكيلي|اسمع|طيب|تمام|please|can you|could you|i want to|i need you to|help me)\s*",
    )
    for pattern in prefixes:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()
    stop = {
        "من","في","على","عن","الى","إلى","هذا","هذه","الان","الآن","اللي","الذي","التي",
        "انا","أنا","انت","أنت","هو","هي","هم","مع","لي","عندي","عنا","عندك","هل","كيف",
        "شو","ما","ماذا","لماذا","بدي","اريد","أريد","ممكن","لو","سمحت","فضلا","فضلاً",
        "the","a","an","to","for","of","and","or","is","are","do","does","please","you",
        "i","my","me","we","our","can","could","would","want","need",
    }
    words = re.findall(r"[\w]+(?:[-'][\w]+)*", text, flags=re.UNICODE)
    meaningful = [word for word in words if word.casefold() not in stop]
    if not meaningful:
        meaningful = words
    title = " ".join(meaningful[:5]).strip()
    if len(title) > 52:
        title = title[:52].rsplit(" ", 1)[0]
    return title or "محادثة جديدة"


def normalize_generated_title(value: str, fallback: str) -> str:
    """Validate a local-model title and fall back safely when its output is noisy."""
    title = unicodedata.normalize("NFKC", str(value or "")).strip()
    title = re.sub(r"^(?:العنوان|عنوان المحادثة|title)\s*[:：-]\s*", "", title, flags=re.IGNORECASE)
    title = title.strip(" \"'«»“”*_#`.,،؛:!?؟-")
    title = re.sub(r"\s+", " ", title.splitlines()[0] if title else "")
    words = title.split()
    if not 2 <= len(words) <= 7 or len(title) > 64:
        return fallback
    if re.search(r"(?:لا أستطيع|لا يمكنني|إليك|بالطبع|عنوان مقترح)", title):
        return fallback
    return title
