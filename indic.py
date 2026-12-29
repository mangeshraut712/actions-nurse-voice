"""Local Indic transliteration that keeps Latin technical identifiers intact."""
import re

from copybook import LANGUAGE_CODES, LANGUAGES

TECH_TOKEN = re.compile(
    r"`[^`]+`"
    r"|'[A-Za-z_][\w./:-]*'"
    r'|"[A-Za-z_][\w./:-]*"'
    r"|\b(?:TS\d+|ENOSPC|EUSAGE|ERR!)\b"
    r"|\b(?:package\.json|package-lock\.json)\b"
    r"|(?:[A-Za-z]:)?(?:\./|\../|/)?(?:[\w.-]+/)+[\w.-]+"
    r"|\b[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)+\b"
    r"|\b[A-Za-z_][\w]*[A-Z][\w]*\b"
    r"|\b[a-z]+(?:_[a-z0-9]+)+\b"
    r"|\b(?:httpx|lodash|pytest|npm|tsc)\b"
)

# Independent vowels, consonants and dependent signs for the nine Indic scripts
# used by CI Readback. Latin identifiers are restored after conversion.
SCRIPTS = {
    "hi": {
        "vowels": {
            "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu",
            "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
            "ऑ": "o", "ऍ": "e",
        },
        "consonants": {
            "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
            "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
            "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
            "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
            "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
            "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
            "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क्ष": "ksh",
            "ज्ञ": "gy",
        },
        "matras": {
            "ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri",
            "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
        },
        "virama": "्",
        "marks": {"ं": "n", "ँ": "n", "ः": "h", "़": ""},
    },
}
SCRIPTS["mr"] = SCRIPTS["hi"]

SCRIPTS["bn"] = {
    "vowels": {
        "অ": "o", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u",
        "ঋ": "ri", "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
    },
    "consonants": {
        "ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng",
        "চ": "ch", "ছ": "chh", "জ": "j", "ঝ": "jh", "ঞ": "n",
        "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh", "ণ": "n",
        "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n",
        "প": "p", "ফ": "ph", "ব": "b", "ভ": "bh", "ম": "m",
        "য": "j", "র": "r", "ল": "l", "শ": "sh", "ষ": "sh",
        "স": "s", "হ": "h", "ড়": "r", "ঢ়": "rh", "য়": "y",
    },
    "matras": {
        "া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri",
        "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou",
    },
    "virama": "্",
    "marks": {"ং": "ng", "ঁ": "n", "ঃ": "h", "়": ""},
}

SCRIPTS["gu"] = {
    "vowels": {
        "અ": "a", "આ": "aa", "ઇ": "i", "ઈ": "ii", "ઉ": "u", "ઊ": "uu",
        "ઋ": "ri", "એ": "e", "ઐ": "ai", "ઓ": "o", "ઔ": "au",
    },
    "consonants": {
        "ક": "k", "ખ": "kh", "ગ": "g", "ઘ": "gh", "ઙ": "n",
        "ચ": "ch", "છ": "chh", "જ": "j", "ઝ": "jh", "ઞ": "n",
        "ટ": "t", "ઠ": "th", "ડ": "d", "ઢ": "dh", "ણ": "n",
        "ત": "t", "થ": "th", "દ": "d", "ધ": "dh", "ન": "n",
        "પ": "p", "ફ": "ph", "બ": "b", "ભ": "bh", "મ": "m",
        "ય": "y", "ર": "r", "લ": "l", "વ": "v", "શ": "sh",
        "ષ": "sh", "સ": "s", "હ": "h", "ળ": "l",
    },
    "matras": {
        "ા": "aa", "િ": "i", "ી": "ii", "ુ": "u", "ૂ": "uu", "ૃ": "ri",
        "ે": "e", "ૈ": "ai", "ો": "o", "ૌ": "au",
    },
    "virama": "્",
    "marks": {"ં": "n", "ઁ": "n", "ઃ": "h", "઼": ""},
}

SCRIPTS["pa"] = {
    "vowels": {
        "ਅ": "a", "ਆ": "aa", "ਇ": "i", "ਈ": "ii", "ਉ": "u", "ਊ": "uu",
        "ਏ": "e", "ਐ": "ai", "ਓ": "o", "ਔ": "au",
    },
    "consonants": {
        "ਕ": "k", "ਖ": "kh", "ਗ": "g", "ਘ": "gh", "ਙ": "n",
        "ਚ": "ch", "ਛ": "chh", "ਜ": "j", "ਝ": "jh", "ਞ": "n",
        "ਟ": "t", "ਠ": "th", "ਡ": "d", "ਢ": "dh", "ਣ": "n",
        "ਤ": "t", "ਥ": "th", "ਦ": "d", "ਧ": "dh", "ਨ": "n",
        "ਪ": "p", "ਫ": "ph", "ਬ": "b", "ਭ": "bh", "ਮ": "m",
        "ਯ": "y", "ਰ": "r", "ਲ": "l", "ਵ": "v", "ਸ": "s", "ਹ": "h",
        "ਸ਼": "sh", "ਖ਼": "kh", "ਗ਼": "gh", "ਜ਼": "z", "ਫ਼": "f", "ੲ": "",
    },
    "matras": {
        "ਾ": "aa", "ਿ": "i", "ੀ": "ii", "ੁ": "u", "ੂ": "uu",
        "ੇ": "e", "ੈ": "ai", "ੋ": "o", "ੌ": "au",
    },
    "virama": "੍",
    "marks": {"ਂ": "n", "ੰ": "n", "ੱ": "", "ਃ": "h", "਼": ""},
}

SCRIPTS["ta"] = {
    "vowels": {
        "அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ii", "உ": "u", "ஊ": "uu",
        "எ": "e", "ஏ": "ee", "ஐ": "ai", "ஒ": "o", "ஓ": "oo", "ஔ": "au",
    },
    "consonants": {
        "க": "k", "ங": "ng", "ச": "ch", "ஞ": "ny", "ட": "t", "ண": "n",
        "த": "th", "ந": "n", "ப": "p", "ம": "m", "ய": "y", "ர": "r",
        "ல": "l", "வ": "v", "ழ": "zh", "ள": "l", "ற": "r", "ன": "n",
        "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h",
    },
    "matras": {
        "ா": "aa", "ி": "i", "ீ": "ii", "ு": "u", "ூ": "uu",
        "ெ": "e", "ே": "ee", "ை": "ai", "ொ": "o", "ோ": "oo", "ௌ": "au",
    },
    "virama": "்",
    "marks": {"ஂ": "m", "ஃ": "h"},
}

SCRIPTS["te"] = {
    "vowels": {
        "అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ii", "ఉ": "u", "ఊ": "uu",
        "ఋ": "ru", "ఎ": "e", "ఏ": "ee", "ఐ": "ai", "ఒ": "o", "ఓ": "oo", "ఔ": "au",
    },
    "consonants": {
        "క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh", "ఙ": "n",
        "చ": "ch", "ఛ": "chh", "జ": "j", "ఝ": "jh", "ఞ": "n",
        "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n",
        "త": "t", "థ": "th", "ద": "d", "ధ": "dh", "న": "n",
        "ప": "p", "ఫ": "ph", "బ": "b", "భ": "bh", "మ": "m",
        "య": "y", "ర": "r", "ల": "l", "వ": "v", "శ": "sh",
        "ష": "sh", "స": "s", "హ": "h", "ళ": "l",
    },
    "matras": {
        "ా": "aa", "ి": "i", "ీ": "ii", "ు": "u", "ూ": "uu", "ృ": "ru",
        "ె": "e", "ే": "ee", "ై": "ai", "ొ": "o", "ో": "oo", "ౌ": "au",
    },
    "virama": "్",
    "marks": {"ం": "m", "ఁ": "n", "ః": "h"},
}

SCRIPTS["kn"] = {
    "vowels": {
        "ಅ": "a", "ಆ": "aa", "ಇ": "i", "ಈ": "ii", "ಉ": "u", "ಊ": "uu",
        "ಋ": "ru", "ಎ": "e", "ಏ": "ee", "ಐ": "ai", "ಒ": "o", "ಓ": "oo", "ಔ": "au",
    },
    "consonants": {
        "ಕ": "k", "ಖ": "kh", "ಗ": "g", "ಘ": "gh", "ಙ": "n",
        "ಚ": "ch", "ಛ": "chh", "ಜ": "j", "ಝ": "jh", "ಞ": "n",
        "ಟ": "t", "ಠ": "th", "ಡ": "d", "ಢ": "dh", "ಣ": "n",
        "ತ": "t", "ಥ": "th", "ದ": "d", "ಧ": "dh", "ನ": "n",
        "ಪ": "p", "ಫ": "ph", "ಬ": "b", "ಭ": "bh", "ಮ": "m",
        "ಯ": "y", "ರ": "r", "ಲ": "l", "ವ": "v", "ಶ": "sh",
        "ಷ": "sh", "ಸ": "s", "ಹ": "h", "ಳ": "l",
    },
    "matras": {
        "ಾ": "aa", "ಿ": "i", "ೀ": "ii", "ು": "u", "ೂ": "uu", "ೃ": "ru",
        "ೆ": "e", "ೇ": "ee", "ೈ": "ai", "ೊ": "o", "ೋ": "oo", "ೌ": "au",
    },
    "virama": "್",
    "marks": {"ಂ": "m", "ಃ": "h"},
}

SCRIPTS["ml"] = {
    "vowels": {
        "അ": "a", "ആ": "aa", "ഇ": "i", "ഈ": "ii", "ഉ": "u", "ഊ": "uu",
        "ഋ": "ru", "എ": "e", "ഏ": "ee", "ഐ": "ai", "ഒ": "o", "ഓ": "oo", "ഔ": "au",
    },
    "consonants": {
        "ക": "k", "ഖ": "kh", "ഗ": "g", "ഘ": "gh", "ങ": "ng",
        "ച": "ch", "ഛ": "chh", "ജ": "j", "ഝ": "jh", "ഞ": "nj",
        "ട": "t", "ഠ": "th", "ഡ": "d", "ഢ": "dh", "ണ": "n",
        "ത": "th", "ഥ": "th", "ദ": "d", "ധ": "dh", "ന": "n",
        "പ": "p", "ഫ": "ph", "ബ": "b", "ഭ": "bh", "മ": "m",
        "യ": "y", "ര": "r", "ല": "l", "വ": "v", "ശ": "sh",
        "ഷ": "sh", "സ": "s", "ഹ": "h", "ള": "l", "ഴ": "zh", "റ": "r",
    },
    "matras": {
        "ാ": "aa", "ി": "i", "ീ": "ii", "ു": "u", "ൂ": "uu", "ൃ": "ru",
        "െ": "e", "േ": "ee", "ൈ": "ai", "ൊ": "o", "ോ": "oo", "ൌ": "au",
    },
    "virama": "്",
    "marks": {"ം": "m", "ഃ": "h"},
}


PLACEHOLDER_LEAK = re.compile(
    r"(?:TKN|tkn)\s*\d+\s*(?:TKN|tkn)"
    r"|टी\.?\s*के\.?\s*(?:ए|एन)\.?\s*\d*\.?\s*ट[ीि]?\.?\s*के\.?\s*(?:ए|एन)"
    r"|टी\s*के\s*ए\s*\d*\s*ट\s*के\s*एन"
    r"|टीके[एन]\d*टके[एन]"
    r"|टीकेए\d*टकेएन"
    r"|டி\.?\s*கே\.?\s*என்\.?\s*\d*\.?\s*டி\.?\s*கே\.?\s*என்"
    r"|టి\.?\s*కె\.?\s*ఎన్\.?\s*\d*\.?\s*టి\.?\s*కె\.?\s*ఎన్"
    r"|ಟಿ\.?\s*ಕೆ\.?\s*ಎನ್\.?\s*\d*\.?\s*ಟಿ\.?\s*ಕೆ\.?\s*ಎನ್"
    r"|ടി\.?\s*കെ\.?\s*എൻ\.?\s*\d*\.?\s*ടി\.?\s*കെ\.?\s*എൻ"
    r"|ટી\.?\s*કે\.?\s*એન\.?\s*\d*\.?\s*ટી\.?\s*કે\.?\s*એન"
    r"|টি\.?\s*কে\.?\s*এন\.?\s*\d*\.?\s*টি\.?\s*কে\.?\s*এন"
    r"|ਟੀ\.?\s*ਕੇ\.?\s*ਐਨ\.?\s*\d*\.?\s*ਟੀ\.?\s*ਕੇ\.?\s*ਐਨ",
    re.I,
)

REDACTION_MARKER = re.compile(r"\[(?:REDACTED|redacted)\]")
# Limit bare words such as "rich" to explicit Python diagnostics. Match the
# separating space but keep it in the prose so the original spacing survives.
# Require a clause boundary to avoid treating "the" in "cannot import the
# required library" or "name" in "cannot import name 'x'" as a package.
IMPORT_TOKEN = (
    r"(?i:(?<=\bno module named)|(?<=\bpython could not import)"
    r"|(?<=\bpython cannot import)|(?<=\bpython couldn't find the module))"
    r"[ \t]+(?P<module>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)"
    # A closing parenthesis is literal punctuation in a parenthesized error.
    r"(?=[ \t]*"
    r"(?:$|[\r\n,;:!?]|\)|\.(?!\S))"
    r")"
)
MODULE_PUNCTUATION = re.compile(r"[ \t]*[.,;:!?)]+")
HOLD_TOKEN = re.compile(REDACTION_MARKER.pattern + r"|" + TECH_TOKEN.pattern + r"|" + IMPORT_TOKEN)


def protect_tokens(text):
    held = []

    def stash(match):
        held.append(match.group(0))
        return f" TKN{len(held) - 1}TKN "

    return TECH_TOKEN.sub(stash, text), held


def split_identifiers(text):
    """Split prose from Latin identifiers so Sarvam never sees placeholder tokens."""
    return _split_held(text, TECH_TOKEN)


def split_translate_tokens(text):
    """Split prose from identifiers and redaction markers before Mayura translation."""
    return _split_held(text, HOLD_TOKEN)


def _split_held(text, pattern):
    parts = []
    held = []
    last = 0
    after_module = False

    def append_prose(chunk):
        # A translator can drop leading punctuation and join a module name
        # to the next sentence. Only split inside prose, never inside a path.
        if after_module:
            boundary = MODULE_PUNCTUATION.match(chunk)
            if boundary:
                parts.append(("text", boundary.group()))
                chunk = chunk[boundary.end():]
        if chunk:
            parts.append(("text", chunk))

    for match in pattern.finditer(text):
        start = match.start(match.lastgroup or 0)
        append_prose(text[last:start])
        token = match.group(match.lastgroup or 0)
        held.append(token)
        parts.append(("id", token))
        last = match.end()
        after_module = match.lastgroup == "module"
    append_prose(text[last:])
    if not parts:
        parts.append(("text", text))
    return parts, held


def placeholder_leaked(text):
    return bool(text) and bool(PLACEHOLDER_LEAK.search(text))


def restore_tokens(text, held, collapse=True):
    for index, token in enumerate(held):
        restored = False
        for marker in (f"TKN{index}TKN", f"TKN {index} TKN", f"tkn{index}tkn"):
            if marker in text:
                text = text.replace(marker, token)
                restored = True
                break
        if restored:
            continue
        leak = PLACEHOLDER_LEAK.search(text)
        if leak and token not in text:
            text = text[:leak.start()] + token + text[leak.end():]
            continue
        if token not in text:
            text = text.rstrip() + " " + token
    text = PLACEHOLDER_LEAK.sub("", text)
    if collapse:
        return re.sub(r"\s+", " ", text).strip()
    return text


def _script_for(lang, text):
    if lang in SCRIPTS:
        return SCRIPTS[lang]
    for code, table in SCRIPTS.items():
        sample = next(iter(table["vowels"]))
        if sample in text or next(iter(table["consonants"])) in text:
            return table
    return SCRIPTS["hi"]


def indic_to_latin(text, lang="hi"):
    table = _script_for(lang, text)
    vowels, consonants = table["vowels"], table["consonants"]
    matras, marks, virama = table["matras"], table["marks"], table["virama"]
    out = []
    i = 0
    while i < len(text):
        pair = text[i:i + 2]
        ch = text[i]
        if pair in consonants:
            base = consonants[pair]
            i += 2
        elif ch in consonants:
            base = consonants[ch]
            i += 1
        elif ch in vowels:
            out.append(vowels[ch])
            i += 1
            continue
        elif ch in marks:
            out.append(marks[ch])
            i += 1
            continue
        else:
            out.append({"।": ".", "॥": "."}.get(ch, ch))
            i += 1
            continue
        if i < len(text) and text[i] == virama:
            out.append(base)
            i += 1
            continue
        if i < len(text) and text[i] in matras:
            out.append(base + matras[text[i]])
            i += 1
            continue
        out.append(base + "a")
    return "".join(out)


def latin_to_indic(text, lang):
    if lang == "en" or lang not in SCRIPTS:
        return text
    table = SCRIPTS[lang]
    reverse_cons = {}
    for glyph, latin in table["consonants"].items():
        if latin:
            reverse_cons.setdefault(latin, glyph)
    reverse_vowels = {}
    for glyph, latin in table["vowels"].items():
        if latin:
            reverse_vowels.setdefault(latin, glyph)
    reverse_matras = {}
    for glyph, latin in table["matras"].items():
        if latin:
            reverse_matras.setdefault(latin, glyph)
    virama = table["virama"]
    tokens = re.findall(r"TKN\d+TKN|[A-Za-z]+|[^A-Za-z]+", text)
    out = []
    latin_vowels = ("aa", "ai", "au", "ii", "uu", "ee", "oo", "ri", "ru",
                    "a", "i", "u", "e", "o")
    latin_cons = sorted((item for item in reverse_cons if item), key=len, reverse=True)
    for token in tokens:
        if re.fullmatch(r"TKN\d+TKN", token) or not token.isalpha() or not token.isascii():
            out.append(token)
            continue
        word = token.lower()
        built = []
        i = 0
        while i < len(word):
            matched = False
            for cons in latin_cons:
                if word.startswith(cons, i):
                    i += len(cons)
                    vowel = ""
                    for candidate in latin_vowels:
                        if word.startswith(candidate, i):
                            vowel = candidate
                            i += len(candidate)
                            break
                    glyph = reverse_cons[cons]
                    if not vowel:
                        built.append(glyph + virama)
                    elif vowel == "a":
                        built.append(glyph)
                    else:
                        built.append(glyph + reverse_matras.get(vowel, ""))
                    matched = True
                    break
            if matched:
                continue
            for candidate in latin_vowels:
                if word.startswith(candidate, i):
                    built.append(reverse_vowels.get(candidate, candidate))
                    i += len(candidate)
                    matched = True
                    break
            if not matched:
                built.append(word[i])
                i += 1
        converted = "".join(built)
        out.append(converted[:1].upper() + converted[1:] if token[0].isupper() else converted)
    return "".join(out)


def local_transliterate(text, source, target):
    if source not in LANGUAGES or target not in LANGUAGES:
        raise ValueError
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError
    parts, held = split_identifiers(text.strip())
    converted_parts = []
    for kind, chunk in parts:
        if kind == "id" or not chunk.strip():
            converted_parts.append(chunk)
            continue
        lead = chunk[:len(chunk) - len(chunk.lstrip())]
        trail = chunk[len(chunk.rstrip()):]
        core = chunk.strip()
        if source == target:
            converted = core
        elif target == "en":
            converted = indic_to_latin(core, source if source != "en" else "hi")
        elif source == "en":
            converted = latin_to_indic(core, target)
        else:
            converted = latin_to_indic(indic_to_latin(core, source), target)
        converted_parts.append(lead + converted + trail)
    restored = restore_tokens("".join(converted_parts), held)
    return {
        "transliterated_text": restored,
        "source_language_code": LANGUAGE_CODES[source],
        "target_language_code": LANGUAGE_CODES[target],
        "mode": "local",
        "preserved": held,
    }
