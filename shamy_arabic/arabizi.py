"""Arabizi (Latin-script chat Arabic) to Arabic script.

Rule based, tuned for Egyptian/Levantine/Gulf chat. It is a baseline: Arabizi is
ambiguous (short vowels are not written), so a small lexicon of very common words
is applied first, then letter rules.
"""
import re

from .normalize import _check_text

# Digits used as letters
_DIGIT_MAP = {"2": "ء", "3": "ع", "4": "ش", "5": "خ", "6": "ط", "7": "ح", "8": "غ", "9": "ق"}
_DIGRAPHS = [  # longest first
    ("sh", "ش"), ("kh", "خ"), ("gh", "غ"), ("th", "ث"), ("dh", "ذ"), ("ch", "تش"),
    ("ee", "ي"), ("oo", "و"), ("aa", "ا"), ("ou", "و"), ("ei", "ي"), ("ai", "ي"), ("ay", "ي"),
    ("3'", "غ"), ("7'", "خ"), ("6'", "ظ"), ("9'", "ض"), ("2'", "ء"),
]
_LETTERS = {
    "b": "ب", "t": "ت", "g": "ج", "j": "ج", "d": "د", "r": "ر", "z": "ز", "s": "س",
    "f": "ف", "q": "ق", "k": "ك", "l": "ل", "m": "م", "n": "ن", "h": "ه", "w": "و",
    "y": "ي", "p": "ب", "v": "ف", "x": "كس", "c": "ك",
}
_VOWELS_INITIAL = {"a": "ا", "e": "ا", "i": "ا", "o": "ا", "u": "ا"}
_VOWELS_FINAL = {"a": "ا", "e": "ه", "i": "ي", "o": "و", "u": "و"}

LEXICON = {
    "ana": "انا", "enta": "انت", "enty": "انتي", "inta": "انت", "inti": "انتي", "ya": "يا",
    "ahlan": "اهلا", "ahla": "اهلا", "marhaba": "مرحبا", "salam": "سلام", "shukran": "شكرا",
    "shokran": "شكرا", "habibi": "حبيبي", "habibti": "حبيبتي", "inshallah": "ان شاء الله",
    "insha2allah": "ان شاء الله", "inshaallah": "ان شاء الله", "mashallah": "ما شاء الله",
    "alhamdulillah": "الحمد لله", "el7amdulillah": "الحمد لله", "al7amdulillah": "الحمد لله",
    "el7amdulellah": "الحمد لله", "hamdella": "الحمد لله", "wallah": "والله", "wallahi": "والله", "yalla": "يلا",
    # Issue #363: "aiwa" is a spelling of Egyptian "aywa" (ايوه, "yes"). Source for the meaning:
    # Talk in Arabic, "How To Say Yes In Arabic (Egyptian Dialect)" (talkinarabic.com/egyptian/phrases/yes),
    # which gives aywa (أيوة) as the everyday Egyptian "yes". That page does not discuss the spelling "aiwa".
    "yala": "يلا", "ezayak": "ازيك", "ezzayak": "ازيك", "ezayek": "ازيك", "kifak": "كيفك",
    "kifek": "كيفك", "shlonak": "شلونك", "shlonek": "شلونك", "eh": "ايه", "ayh": "ايه", "saad": "سعد",
    "leh": "ليه", "ezay": "ازاي", "feen": "فين", "fen": "فين", "emta": "امتى", "ma3lesh": "معلش",
    "maaleesh": "معلش", "la2": "لا", "aywa": "ايوه", "aiwa": "ايوه", "tab3an": "طبعا",
    "kteer": "كتير", "kter": "كتير", "awi": "اوي", "awy": "اوي", "awiy": "اوي", "gedan": "جدا", "gdn": "جدا",
    "el": "ال", "fi": "في", "fe": "في", "min": "من", "ma3": "مع", "ala": "على", "3ala": "على", "wa": "و", "soad": "سعاد",
    "da": "ده", "dah": "ده", "di": "دي", "dy": "دي", "mesh": "مش", "msh": "مش", "bas": "بس",
    "kda": "كده", "keda": "كده", "ya3ni": "يعني", "ba2a": "بقى", "baa": "بقى",
    # Issue #385: Lexicon batch 6 — six everyday Egyptian words whose long vowels or emphatic
    # letters are mangled by the letter rules. Source: the standard Egyptian Arabic spellings
    # given in the issue (معلش, هي, انسى, صعبان, رخيص, فتة).
    "maalesh": "معلش", "hya": "هي", "ensa": "انسى", "so3ban": "صعبان", "rekhis": "رخيص", "fatta": "فتة",
    "kitab": "كتاب", "7abibi": "حبيبي", "7abibti": "حبيبتي", "7abeby": "حبيبي", "kebir": "كبير", "kabir": "كبير", "salah": "صلاح", "mohamed": "محمد", "muhammad": "محمد", "ahmed": "احمد", "omar": "عمر", "ali": "علي",
    "allah": "الله", "rabbena": "ربنا", "sah": "صح", "sa7": "صح", "tamam": "تمام",
    "mabrouk": "مبروك", "mabrook": "مبروك", "sabah": "صباح", "masa": "مساء", "masaa": "مساء", "el5eer": "الخير",
    "elkheir": "الخير", "elkhair": "الخير", "nour": "نور", "bokra": "بكرة", "bukra": "بكرة",
    "enharda": "النهاردة", "inaharda": "النهاردة", "lesa": "لسه", "ta3ala": "تعالى", "ta3al": "تعال","ta5asous": "تخصص",
    # Issue #357: Lexicon batch 32 — five everyday Arabic/Egyptian words whose qaf (2),
    # emphatic sad (s), or long vowels are mangled by the letter rules. Source: the
    # standard Arabic spellings given in the issue (قريب, ورقة, مقفول, عصير, تفاح).
    "2areb": "قريب", "wara2a": "ورقة", "ma2fool": "مقفول", "3asir": "عصير", "tofa7": "تفاح",

    # Egyptian words the letter rules get wrong: 2 for qaf, and nouns ending in -a
    # that are written with ta marbuta.
    "3ayez": "عايز", "3ayza": "عايزة", "3ayz": "عايز", "3ayzin": "عايزين", "3ayezin": "عايزين",
    "3awez": "عاوز", "3awza": "عاوزة", "3awzin": "عاوزين",
    # Issue #372: six everyday Egyptian words. Spellings are the standard Arabic forms of the
    # Egyptian words (ممكن, لازم, لسه, جامد, صحبة, زهقان); the letter rules cannot tell the
    # long alef, the qaf written as 2, or the ta marbuta apart.
    "mumkin": "ممكن", "lezim": "لازم", "lessa": "لسه", "gamed": "جامد", "so7ba": "صحبة", "zah2an": "زهقان",
    "a2ol": "اقول", "a2olak": "اقولك", "a2olk": "اقولك", "a2olo": "اقوله", "a2olha": "اقولها",
    "7aga": "حاجة", "7agat": "حاجات", "7agteen": "حاجتين",
    "3ashan": "عشان", "3ala4an": "عشان", "ma3a": "مع", "ma3aya": "معايا", "ma3ak": "معاك", "estethmar": "استثمار", "ta3weed": "تعويض",
    "hona": "هنا", "hena": "هنا", "hayda": "هيدا", "bara": "برا", "gowa": "جوه",
    # Issue #386: Lexicon batch 7 — six everyday Egyptian words whose long vowels or emphatic
    # letters are dropped by the letter rules. Source: the standard Egyptian Arabic spellings
    # given in the issue (داخل, تعبان, شمال, صعب, ساخن, قدام).
    "dakhel": "داخل", "ta3ban": "تعبان", "shemal": "شمال", "sa3b": "صعب", "sakhn": "ساخن", "qaddam": "قدام",
    "awwy": "اوي", "khales": "خالص",
    # Issue #387: Lexicon batch 8 — four everyday Egyptian words whose glottal stop or long
    # alef is mangled by the letter rules. Source: the standard Egyptian Arabic spellings
    # given in the issue (انا, جاي, جامدة, هناك).
    "2ana": "انا", "gai": "جاي", "gamda": "جامدة", "hnak": "هناك",
    # pronouns, common verbs and nouns the letter rules mangle
    "howa": "هو", "howwa": "هو", "heya": "هي", "heia": "هي", "homa": "هم", "hom": "هم",
    # Issue #376: Cairo, and the common words fahem (understands), rayeh (going) and shoghl
    # (work). Source: the expected spellings given in the issue (القاهرة, فاهم, رايح, شغل).
    # The letter rules turned the q into ق with no alef, the h into ه, and the gh into غ.
    "qahera": "القاهرة", "el qahera": "القاهرة", "fahem": "فاهم", "rayeh": "رايح",
    "shoghl": "شغل",
    "e7na": "احنا", "ehna": "احنا", "2ahwa": "قهوة", "2alb": "قلب", "2alby": "قلبي",
    "raye7": "رايح", "ray7": "رايح", "rayha": "رايحة", "gay": "جاي", "gayya": "جاية",
    "y2ol": "يقول", "t2ol": "تقول", "n2ol": "نقول", "2ol": "قول", "2olt": "قلت",
    "by2ol": "بيقول", "bet2ol": "بتقول",
    "7ob": "حب", "7obi": "حبي", "7obak": "حبك",
    # 4 is sh (see _DIGIT_MAP); these need the long vowel or tanwin the letter rules omit
    "m4": "مش", "4ams": "شمس", "4okran": "شكراً", "4ab": "شاب",
    # Everyday Egyptian/MSA Arabizi spellings (issue #374; 2 -> ق, 3 -> ع, vowel elision)
    "2areeb": "قريب", "2awi": "قوي", "mo3allem": "معلم", "3afwan": "عفوا", "3azeem": "عظيم",
    "4waya": "شوية", "4wayya": "شوية",
    # Lexicon batch 27
    "mo7tram": "محترم", "kebdet": "كبدة", "el7amdolellah": "الحمدلله", "3a4an": "عشان",
    "2a7mar": "أحمر", "fo2": "فوق",
    # Lexicon batch 26
    "beta3t": "بتاعت", "ma4oftsh": "ماشفتش", "fo2eer": "فقير", "tab2a": "طبقة", "ta2reban": "تقريبا", "ba2olak": "بقولك",
    "iskandariya": "اسكندرية",
    "gay3an": "جعان", "wi7sha": "وحشة",
    # Issue #245: Egyptian qaf-word corrections.
    # Source: Egyptian Arabic dictionary spelling for قديم (old).
    "2adeem": "قديم",
    # Source: Egyptian Arabic dictionary spelling for وقت (time).
    "wa2t": "وقت",
    # Source: Loai's published "Ah ya sho2" transliteration uses sho2 for شوق.
    "sho2": "شوق",
    # Source: Learn Egyptian, Lesson 44 lists قوي as 2awy (very).
    "2awy": "قوي",
    # Source: Spiro dictionary gives qadar (قدر); 2 follows the issue's qaf convention.
    "2adar": "قدر",
    # Source: Learn Egyptian, Lesson 47 lists قبل as 2abl (before).
    "2abl": "قبل",

    # Issue #246: Common Egyptian Arabizi words.
    # Source: Expected Arabic spellings provided in issue #246.
    "3arf": "عارف",
    "3aref": "عارف",
    "saba7": "صباح",
    "3amel": "عامل",

    # Issue #258: Egyptian "also". Source: Talk in Arabic, "How to say also and too in
    # Egyptian Arabic" (talkinarabic.com/egyptian/grammar/also/), which uses برضو.
    "bardo": "برضو",
    # Issue #373: Lexicon batch 4 — everyday Egyptian/MSA words whose long vowels or hamza
    # are dropped by the letter rules. Source: the standard Arabic and Egyptian spellings
    # given in the issue (احلى, رائع, ساعة, واحد, دلوقتي).
    "a7la": "احلى", "ra2i3": "رائع", "sa3a": "ساعة", "wa7ed": "واحد", "delwa2ty": "دلوقتي",
    # Issue #297: everyday feeling words. The letter rules drop the long alef of -an endings.
    # Spellings are the standard Arabic forms of these words (za3lan = angry, farhan = happy,
    # 3atshan = thirsty, ga3an = hungry, na3san = sleepy, mabsoot = happy/glad).
    "za3lan": "زعلان", "farhan": "فرحان", "3atshan": "عطشان",
    "ga3an": "جعان", "na3san": "نعسان", "mabsoot": "مبسوط",
    # Issue #288: common Arabizi spellings of religious phrases. The letter rules turn the
    # doubled l and the 2 in these words into broken letters. Spellings and expected forms
    # are the standard Arabic ones given in the issue.
    "inshalla": "ان شاء الله", "enshalla": "ان شاء الله", "enshallah": "ان شاء الله",
    "mashalla": "ما شاء الله", "masha2allah": "ما شاء الله", "subhanallah": "سبحان الله",
    "walahi": "والله", "wallahy": "والله", "yarab": "يا رب", "elhamdulella": "الحمد لله",
    # Issue #364: the same formula written with 7 for ح, and with the two words apart. The
    # joined spelling "subhanallah" came in with #288. Source: the standard written form
    # سبحان الله, the spelling the issue gives for the phrase.
    "sub7anallah": "سبحان الله", "sub7an allah": "سبحان الله", "subhan allah": "سبحان الله",
    # Issue #239: "bismillah". Source: the standard written form of the formula بسم الله
    # (the basmala that opens the Quran), which is the spelling used for this phrase.
    "bismillah": "بسم الله",
    # Issue #366: the title of address (professor, or Mr. before a name). Source: the standard
    # Arabic spelling أستاذ, written here without the hamza as in the other entries. The
    # letter rules turn the final -az into ز, so these need entries.
    "ustaz": "استاذ", "ostaz": "استاذ",
    # Lexicon batch 3
    "3shan": "عشان", "khalas": "خلاص", "ezzay": "ازاي", "ta7iya": "تحية", "salama": "سلامة", "sha3er": "شاعر",
    # Issue #290: holiday and wish words. Source: the standard Arabic spellings of these
    # greetings (كل سنة وانت طيب, رمضان كريم, حمدلله على السلامة, تحياتي), as given in the issue.
    # Phrase keys (with a space) are matched as whole phrases before word conversion.
    "kol": "كل", "sana": "سنة", "tayeb": "طيب", "ramadan": "رمضان", "ta7iyati": "تحياتي",
    "ramadan kareem": "رمضان كريم", "el salama": "السلامة",
    # Issue #257: Egyptian "how". Source: the same word as the existing ezay and ezzay
    # entries (ازاي), which the issue gives as the expected spelling of this variant.
    "azay": "ازاي",
    # Issue #235: the accusative (-an) forms of two greeting/thanks words. Source: the standard
    # Arabic phrases أهلاً وسهلاً and شكراً جزيلاً, where these words take the ا ending. The letter
    # rules write the final -an as ن, which is wrong here. Do not generalise to a -an rule.
    "sahlan": "سهلا", "jazilan": "جزيلا",
    # Issue #375: everyday greeting phrases. Source: the standard Arabic greetings صباح الخير,
    # مساء الخير and تصبح على خير, as given in the issue. The letter rules split the el article
    # and turn the 2 and 5 digits into broken letters.
    "sabah el kheir": "صباح الخير", "masa2 el kheir": "مساء الخير",
    "tesbah 3ala 5er": "تصبح على خير",
    # Issue #243: "3arabiyya" and "3arabiya" mean عربية (Arabic). Source: the expected
    # spelling given in the issue. The letter rules turned the doubled yy and final a into
    # extra ي and ي-ة letters.
    "3arabiyya": "عربية", "3arabiya": "عربية",
    # Issue #354: common food and animal words. Source: the standard Arabic spellings given
    # in the issue (رز rice, سكر sugar, قطة cat, سمك fish, سلطة salad, برتقال orange).
    "roz": "رز", "sokkar": "سكر", "qotta": "قطة", "sammak": "سمك", "salata": "سلطة",
    "borto2al": "برتقال",
    # Lexicon batch 30: everyday feeling and state words. Source: the expected spellings
    # given in issue #355 (standard Arabic forms: تعبانة, جعان, كسلان, مبسوط, زعلان, ممكن).
    # The letter rules drop the long alef of -an endings and turn the 3 and the ma- prefix
    # into broken letters.
    "ta3bana": "تعبانة", "ge3an": "جعان", "kasalan": "كسلان", "mabsout": "مبسوط",
    "z3lan": "زعلان", "momken": "ممكن",
    # Issue #367: "kitaab" (book) and "fatoora" (invoice) spell a long vowel by doubling
    # it. Source: the expected spellings given in the issue (كتاب, فاتورة). The letter
    # rules read the i and the oo as ي and و, so the long alef these two words carry is
    # lost.
    "kitaab": "كتاب", "fatoora": "فاتورة",
    # Issue #365: the country name Egypt. Source: the standard Arabic spelling مصر, as given
    # in the issue. The letter rules write s as س, so the spellings without a 9 marker
    # gave مسر and ميسر.
    "masr": "مصر", "misr": "مصر",
    # Issue #395: everyday Egyptian words the letter rules get wrong. Source: the standard
    # Arabic spellings given in the issue (صحيح, ساعات, شوكولاتة, مخ, كوباية). The letter
    # rules mis-spell the doubled vowels and the final -a of these words, and the ee of sa7eeh.
    "sa7eeh": "صحيح", "sa3at": "ساعات", "shokolata": "شوكولاتة", "mo5": "مخ",
    "kobbaya": "كوباية",
    # Issue #402 (Lexicon batch 9): Egyptian place names and "streets". Source: the standard
    # Arabic spellings given in the issue (أسوان Aswan, أسيوط Asyut, طنطا Tanta,
    # المنصورة Mansoura, الإسكندرية Alexandria, شوارع streets).
    "aswan": "أسوان", "asyut": "أسيوط", "tanta": "طنطا", "mansoura": "المنصورة",
    "alexandria": "الإسكندرية", "shaware3": "شوارع",
}

# Multi-word LEXICON keys. They are replaced before the text is split into tokens, so the
# word rules cannot change them first. A phrase is not matched inside a URL, handle or
# email address, or inside a longer word.
_PHRASE_RE = re.compile(
    r"(?<![A-Za-z0-9'@#_./:-])("
    + "|".join(re.escape(p) for p in sorted((k for k in LEXICON if " " in k), key=len, reverse=True))
    + r")(?![A-Za-z0-9'_/])",
    re.I,
)

# Words ending in -a that keep a plain alef (greetings, adverbs and particles).
_KEEP_FINAL_A = {"mar7aba", "hona", "hena", "bara", "gowa", "wara", "fo2", "ta7t"}

_TOKEN = re.compile(r"[A-Za-z0-9']+")
# Tokens starting with @ or # are usernames or hashtags. They must pass through
# unchanged: converting their letters would break the mention or tag where the text
# was typed.
_HANDLE = r"[@#][A-Za-z0-9_]+"
_TOKEN_OR_HANDLE = re.compile(_HANDLE + "|[A-Za-z0-9']+")
# Match links and common email addresses before words, handles or punctuation.
# URL queries and fragments may contain literal commas and question marks.
_URL = r'(?i:https?://|www\.)[^\s<>"،؟]+'
_EMAIL = (
    r"(?<![A-Za-z0-9_.%+'@-])"
    r"[A-Za-z0-9_%+'-]+(?:\.[A-Za-z0-9_%+'-]+)*@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,}(?![A-Za-z0-9_-])"
)
_CONVERSION_TOKEN = re.compile(
    r"(?P<url>" + _URL + r")|(?P<email>" + _EMAIL + r")|"
    + _HANDLE + r"|[A-Za-z0-9']+|[?,]"
)
_PREFIX_AL = re.compile(r"^(el|al)(?=[a-z0-9']{2,})", re.I)
# Spellings that Arabizi does not use but ordinary English does: "ph", "ck", and vowel pairs
# other than the ones in _DIGRAPHS (ee oo aa ou ei ai ay). If the part after el/al contains
# one, the word is treated as English and the article is not split off. This is a spelling
# heuristic, not a word list, so some English words (e.g. "alert") are still read as Arabizi.
_ARABIZI_VOWEL_PAIRS = {"ee", "oo", "aa", "ou", "ei", "ai", "ay"}


def _looks_english(rest: str) -> bool:
    if "ph" in rest or "ck" in rest:
        return True
    # overlapping lookahead: findall alone would skip "ua" inside "oua"
    for pair in re.findall(r"(?=([aeiou]{2}))", rest):
        if pair not in _ARABIZI_VOWEL_PAIRS:
            return True
    return False


def _convert_word(w: str) -> str:
    lw = w.lower()
    if lw in LEXICON:
        return LEXICON[lw]
    # definite article
    m = _PREFIX_AL.match(lw)
    if m and not _looks_english(lw[m.end():]):
        rest = lw[m.end():]
        return "ال" + _convert_word(rest)
    out = []
    i, n = 0, len(lw)
    while i < n:
        for dg, ar in _DIGRAPHS:
            if lw.startswith(dg, i):
                out.append(ar); i += len(dg); break
        else:
            c = lw[i]
            if c in _DIGIT_MAP:
                out.append(_DIGIT_MAP[c])
            elif c in _LETTERS:
                out.append(_LETTERS[c])
            elif c in "aeiou":
                if i == 0:
                    out.append(_VOWELS_INITIAL[c])
                elif i == n - 1:
                    if c == "a" and n >= 4 and lw not in _KEEP_FINAL_A:
                        out.append("ة")  # word-final -a is usually ta marbuta (madrasa -> مدرسة)
                    else:
                        out.append(_VOWELS_FINAL[c])
                elif c in "ou" and out and out[-1] != "و":
                    out.append("و")      # long o/u is usually written
                elif c == "i" and i + 1 < n and out and out[-1] != "ي":
                    out.append("ي")      # medial i is often a long vowel in chat spelling
                # short a/e inside a word: omitted (not written in Arabic)
            elif c == "'":
                pass
            i += 1
    return "".join(out)


def is_arabizi(text: str) -> bool:
    """True if at least one in four tokens looks like Latin-script Arabic.

    A token counts when it is a known lexicon word, or has at least three
    letters and an Arabizi digit next to a letter. Empty text and any text
    containing Arabic-script letters return ``False``.
    """
    _check_text(text, "is_arabizi")
    toks = [t.lower() for t in _TOKEN.findall(text)]
    if not toks or re.search("[\u0600-\u06FF]", text):
        return False
    hits = sum(
        1
        for t in toks
        if t in LEXICON
        or (
            sum(c.isalpha() for c in t) >= 3
            and re.search(r"[a-z][2356789]|[2356789][a-z]", t)
        )
    )
    return hits / len(toks) >= 0.25


def arabizi_to_arabic(text: str) -> str:
    """Convert Arabizi words to Arabic script, preserving spaces and Arabic text.

    Numbers, mentions, hashtags, HTTP(S)/www links and common email addresses
    stay unchanged. Outside links, commas and question marks become Arabic
    punctuation. A trailing comma or question mark on a URL without a query
    or fragment is treated as sentence punctuation.
    """
    _check_text(text, "arabizi_to_arabic")
    text = _PHRASE_RE.sub(lambda m: LEXICON[m.group(1).lower()], text)
    if not _TOKEN_OR_HANDLE.search(text):
        return text

    def repl(m):
        tok = m.group(0)
        if m.lastgroup == "url":
            bare = tok.rstrip(",?")
            if "?" not in bare and "#" not in bare:
                return bare + tok[len(bare):].replace("?", "؟").replace(",", "،")
            return tok
        if m.lastgroup == "email" or tok[0] in "@#" or tok.isdigit():
            return tok
        if tok == "?":
            return "؟"
        if tok == ",":
            return "،"
        return _convert_word(tok)

    return _CONVERSION_TOKEN.sub(repl, text)
