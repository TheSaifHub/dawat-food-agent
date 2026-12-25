"""The sentences code writes itself, in the app's own languages: English, Hinglish, Telugu, Hindi (D-126).

    style(history, message, known_words) → "en" | "hinglish" | "te" | "te-latin" | "hi"
    say(style, text, **values)           → the sentence in that language (the English text is the key; no translation = the English)

app/lang/__init__.py does the same for the EXTRA languages (Tamil, Kannada) and is asked first; this file is only used when none of
them applies. A message that says nothing about the language ("Yes", "2", "Madhapur") keeps the language of the message before it.
Only wording lives here: nothing in this file decides what a message means or what may be done."""

from app.lang import NEUTRAL
from app.text import tokens

# Words in English letters that belong to one language only. A word both use ("lo", "sari") or English uses ("me", "to", "do") is not here.
HINGLISH = {"hai", "hain", "mein", "chahiye", "chaiye", "karo", "kardo", "kar", "karna", "haan", "haa", "nahi", "nahin", "bhai", "bhaiya", "yaar", "wala", "wali",
            "wale", "dikhao", "dikha", "daal", "daalo", "sabse", "sasta", "sasti", "ek", "aur", "kitna", "kitne", "kya", "mujhe", "mere", "mera", "meri", "ke",
            "ki", "ka", "se", "ko", "andar", "jaldi", "bhej", "bhejo", "bhejdo", "theek", "thik", "accha", "acha", "yeh", "ye", "woh", "liye", "dost", "hatao",
            "hata", "ruko", "milega", "milegi", "batao", "kuch", "khana", "mangao", "mangwa", "do", "abhi", "ji"}
TELUGU = {"kavali", "kaavali", "kavala", "undi", "unda", "unnai", "andi", "avunu", "avnu", "aunu", "sare", "cheyyi", "cheyandi", "chey", "pettu", "pettandi", "naaku",
          "naku", "chupinchu", "chupinchandi", "veyyi", "veyyandi", "inko", "inkoti", "inkokati", "okati", "vaddu", "voddu", "enti", "ippudu", "kosam", "ledu",
          "oka", "manchi", "ivvu", "ivvandi", "ivi", "nenu", "cheppu", "cheppandi", "entha", "teseyi", "teeseyi", "kaadu", "annam", "koncham", "konchem", "na"}
HINGLISH -= {"do"}
TELUGU -= {"na", "annam"}

STEP_CAP = "That took more steps than I can manage in one go. Could you say it again, a bit more simply?"
ASK_ORDER = "Shall I place it?"
ASK_CARD = "Please check the card below and reply yes or no."
ASK_PAY = "Tap Pay to finish your order."
QTY_CHANGED = "Quantity changed in your cart: {item} is now ×{now} (it was ×{was})."

SAY = {
    STEP_CAP: {"hinglish": "Isme ek baar mein meri limit se zyada steps lag gaye. Kya aap ise thoda simple karke phir se bolenge?",
               "te": "ఒకేసారి నేను చేయగలిగిన దానికంటే ఎక్కువ స్టెప్స్ పట్టాయి. దయచేసి కొంచెం సింపుల్‌గా మళ్ళీ చెప్పగలరా?",
               "te-latin": "Okesari nenu cheyagaligina daanikante ekkuva steps pattayi. Konchem simple ga malli cheppagalara?",
               "hi": "इसमें एक बार में मेरी सीमा से ज़्यादा स्टेप लग गए। क्या आप इसे थोड़ा आसान करके फिर से कहेंगे?"},
    ASK_ORDER: {"hinglish": "Kya main yeh order place kar doon?", "te": "ఈ ఆర్డర్ పెట్టమంటారా?", "te-latin": "Ee order pettamantara?",
                "hi": "क्या मैं यह ऑर्डर कर दूँ?"},
    ASK_CARD: {"hinglish": "Neeche wala card dekhiye aur haan ya nahi boliye.", "te": "దయచేసి కింద ఉన్న కార్డ్ చూసి అవును లేదా వద్దు అని చెప్పండి.",
               "te-latin": "Kinda unna card chusi avunu leda vaddu ani cheppandi.", "hi": "नीचे वाला कार्ड देखकर हाँ या नहीं कहिए।"},
    ASK_PAY: {"hinglish": "Order poora karne ke liye Pay par tap kijiye.", "te": "మీ ఆర్డర్ పూర్తి చేయడానికి Pay నొక్కండి.",
              "te-latin": "Mee order poorthi cheyadaniki Pay nokkandi.", "hi": "ऑर्डर पूरा करने के लिए Pay दबाइए।"},
    QTY_CHANGED: {"hinglish": "Aapke cart mein quantity badli hai: {item} ab ×{now} hai (pehle ×{was} tha).",
                  "te": "మీ కార్ట్‌లో క్వాంటిటీ మారింది: {item} ఇప్పుడు ×{now} (ముందు ×{was}).",
                  "te-latin": "Mee cart lo quantity maarindi: {item} ippudu ×{now} (mundu ×{was}).",
                  "hi": "आपके कार्ट में मात्रा बदली है: {item} अब ×{now} है (पहले ×{was} था)।"},
}


_LEADS = tuple({t.split("{", 1)[0].strip().lower() for t in (QTY_CHANGED, *SAY[QTY_CHANGED].values())})


def without_code_lines(text: str | None) -> str:
    """The model has seen code's "Quantity changed …" lines in the chat and could write one itself. Only code may: such a line is dropped."""
    if not isinstance(text, str) or not any(lead in text.lower() for lead in _LEADS):
        return text or ""
    return "\n".join(ln for ln in text.splitlines() if not ln.strip().lower().startswith(_LEADS)).strip()


def _of(text) -> str | None:
    """The language of one message; None when it says nothing about it."""
    if not isinstance(text, str):
        return None
    if any("\u0c00" <= c <= "\u0c7f" for c in text):
        return "te"
    if any("\u0900" <= c <= "\u097f" for c in text):
        return "hi"
    words = tokens(text)
    te, hi = sum(w in TELUGU for w in words), sum(w in HINGLISH for w in words)
    return None if not te and not hi else "te-latin" if te >= hi else "hinglish"


def style(history: list[dict], message: str | None, known_words=frozenset()) -> str:
    said = [m.get("content") for m in history if isinstance(m, dict) and m.get("role") == "user"]
    for text in [message, *reversed(said)]:
        if found := _of(text):
            return found
        if isinstance(text, str) and not all(w.isdigit() or w in NEUTRAL or w in known_words for w in tokens(text)):
            return "en"                                  # a real sentence, and in none of them
    return "en"


def say(how: str, text: str, **values) -> str:
    text = SAY.get(text, {}).get(how, text)
    return text.format(**values) if values else text
