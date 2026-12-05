import doctest
import pathlib
import re
import json
import os
import subprocess
import sys
import pytest
import shamy_arabic
from shamy_arabic import (normalize, strip_diacritics, to_ascii_digits, squeeze_repeats,
                          arabizi_to_arabic, is_arabizi, DialectClassifier, predict_dialect, DIALECTS)
from shamy_arabic._corpus import TRAIN, TEST


def test_public_names_and_dialect_order():
    assert all(hasattr(shamy_arabic, name) for name in shamy_arabic.__all__)
    assert DIALECTS == ("MSA", "EGY", "GLF", "LEV", "MAG")


def test_strip_diacritics():
    assert strip_diacritics("مُحَمَّدٌ") == "محمد"
    assert strip_diacritics("كـــتاب") == "كتاب"

def test_digits_and_repeats():
    assert to_ascii_digits("٢٠٢٤ و۱۲") == "2024 و12"
    assert squeeze_repeats("جداااا", 1) == "جدا"
    assert squeeze_repeats("هههه", 2) == "هه"

def test_strip_diacritics_edge_cases():
    assert strip_diacritics("") == ""
    assert strip_diacritics("hello") == "hello"
    assert strip_diacritics("ـــ") == ""
    assert strip_diacritics("hello مُحَمَّد 123") == "hello محمد 123"

def test_squeeze_repeats_edge_cases():
    assert squeeze_repeats("", 1) == ""
    assert squeeze_repeats("hello", 1) == "hello"
    assert squeeze_repeats("هههههه", 1) == "ه"
    assert squeeze_repeats("هههههه", 3) == "ههه"
    assert squeeze_repeats("كـــــتاب", 2) == "كــتاب"
    assert squeeze_repeats("هههههه hello coool", 2) == "هه hello cool"

def test_normalize_arabic_number_separators():
    assert normalize("٣٫١٤ و ١٬٢٣٤") == "3.14 و 1,234"
    assert normalize("٣٫١٤", digits=False) == "٣٫١٤"
    assert to_ascii_digits("٣٫١٤") == "3٫14"

def test_normalize_punctuation_and_digit_switches():
    assert normalize("٣ ؟", digits=False, punct=False) == "٣ ؟"
    assert normalize("٣ ؟") == "3 ?"

def test_normalize_defaults():
    assert normalize("أَحْمَد  إبراهيم آمن؟") == "احمد ابراهيم امن?"
    assert normalize("مصرررر ٣") == "مصر 3"
    assert normalize("على", ya=True) == "علي"
    assert normalize("مدرسة", ta_marbuta=True) == "مدرسه"
    assert normalize("مدرسة") == "مدرسة"

@pytest.mark.parametrize("src,expected", [
    ("کتاب", "كتاب"),
    ("علی", "علي"),
    ("ھذا", "هذا"),
    ("پگچڤ", "پگچڤ"),
    ("كتاب علي هذا", "كتاب علي هذا"),
])
def test_normalize_persian_urdu_lookalikes(src, expected):
    assert normalize(src) == expected

@pytest.mark.parametrize("options,src,expected", [
    ({"alef": False}, "أحمد", "أحمد"),
    ({"digits": False}, "٣", "٣"),
    ({"punct": False}, "متى؟", "متى؟"),
    ({"repeats": 0}, "جدااااا", "جدااااا"),
    ({"diacritics": False}, "كِــتاب", "كِتاب"),
])
def test_normalize_disabled_steps(options, src, expected):
    assert normalize(src, **options) == expected

_NON_ARABIC_AND_BLANK = [
    ("Hello 😀 World", "Hello 😀 World"),
    ("Hello مُحَمَّد 😀", "Hello محمد 😀"),
    ("", ""),
    ("   ", ""),
    ("\n\t", ""),
    ("\u00a0", ""),
]


@pytest.mark.parametrize("src,expected", _NON_ARABIC_AND_BLANK)
def test_normalize_non_arabic_and_blank_input(src, expected):
    assert normalize(src) == expected


@pytest.mark.parametrize("src", [
    *(src for src, _ in _NON_ARABIC_AND_BLANK),
    "مصرررر ٣",
    "٣٫١٤ و ١٬٢٣٤",
    "كِــتاب",
    "سعر 1000 جنيهههه",
    "مَمَمَم",
])
def test_normalize_is_idempotent(src):
    once = normalize(src)
    assert normalize(once) == once


@pytest.mark.parametrize("src,expected", [
    ("😀", "😀"),
    ("😀😀", "😀😀"),
    ("😀😀😀", "😀"),
    ("wow 😀😀😀 nice", "wow 😀 nice"),
    ("😀😁😀", "😀😁😀"),
])
def test_normalize_collapses_runs_of_repeated_emoji(src, expected):
    assert normalize(src) == expected


@pytest.mark.parametrize("src,expected", [
    ("\ufeffHello", "Hello"),
    ("a\ufeffb", "ab"),
    ("\ufeff   ", ""),
])
def test_normalize_strips_byte_order_mark(src, expected):
    assert normalize(src) == expected

@pytest.mark.parametrize("src,exp", [
    ("ana", "انا"),
    ("ezayak ya habibi", "ازيك يا حبيبي"),
    ("3arabi", "عربي"),
    ("7abibi", "حبيبي"),
    ("shukran", "شكرا"),
    ("sa7 w mesh kteer", "صح و مش كتير"),
    ("ma3lesh", "معلش"),
    ("el kitab", "ال كتاب"),
    ("elkitab", "الكتاب"),
    ("2ahwa", "قهوة"),
    ("mohamed 2024", "محمد 2024"),
    ("7ob", "حب"),
    ("el7ob", "الحب"),
    ("mo7tram", "محترم"),
    ("kebdet", "كبدة"),
    ("el7amdolellah", "الحمدلله"),
    ("3a4an", "عشان"),
    ("2a7mar", "أحمر"),
    ("fo2", "فوق"),
    ("beta3t", "بتاعت"),
    ("ma4oftsh", "ماشفتش"),
    ("fo2eer", "فقير"),
    ("tab2a", "طبقة"),
    ("ta2reban", "تقريبا"),
    ("ba2olak", "بقولك"),
])
def test_arabizi_cases(src, exp):
    assert arabizi_to_arabic(src) == exp

@pytest.mark.parametrize("src,exp", [
    ("nour", "نور"),
    ("ya nour", "يا نور"),
    ("nour nour", "نور نور"),
    ("elnour", "النور"),
])
def test_arabizi_nour_has_no_article(src, exp):
    assert arabizi_to_arabic(src) == exp

@pytest.mark.parametrize("src,exp", [
    ("m4", "مش"),
    ("4ams", "شمس"),
    ("4okran", "شكراً"),
    ("4ab", "شاب"),
    ("4waya", "شوية"),
    ("4wayya", "شوية"),
    ("3a4an", "عشان"),
    ("3ala4an", "عشان"),
    ("ka4f", "كشف"),  # digit 4 outside the lexicon goes through the letter rules
    ("4", "4"),
    ("2024", "2024"),
])
def test_arabizi_digit_4_is_sheen(src, exp):
    assert arabizi_to_arabic(src) == exp


def test_arabizi_digits_letters_and_digraphs():
    out = arabizi_to_arabic("sh5s")
    assert out.startswith("ش") and "خ" in out
    assert "غ" in arabizi_to_arabic("8ali") and "ق" in arabizi_to_arabic("9alb")
    assert "ط" in arabizi_to_arabic("6ayyib")

@pytest.mark.parametrize("src,exp", [
    ("ana 3ayez a2ol 7aga", "انا عايز اقول حاجة"),
    ("3ayez 7aga", "عايز حاجة"),
    ("a2olak", "اقولك"),
    ("howa 3ayez y2ol 7aga", "هو عايز يقول حاجة"),
    ("e7na 3ayezin n2ol 7aga", "احنا عايزين نقول حاجة"),
    ("ana raye7 el madrasa", "انا رايح ال مدرسة"),
    ("madrasa", "مدرسة"),
    ("el7aga", "الحاجة"),
    ("hona", "هنا"),
    ("hayda", "هيدا"),
    ("3ashan keda", "عشان كده"),
    ("2alb", "قلب"),
])
def test_arabizi_egyptian_words(src, exp):
    """Regression tests for the words the letter rules used to mangle:
    2 as qaf, word-final -a as ta marbuta, and common Egyptian lexicon entries."""
    assert arabizi_to_arabic(src) == exp


@pytest.mark.parametrize("src,exp", [
    ("bardo", "برضو"),
    ("ana bardo 3ayez", "انا برضو عايز"),
])
def test_arabizi_bardo_also(src, exp):
    """'bardo' means 'also' in Egyptian Arabic and is written برضو (issue #258)."""
    assert arabizi_to_arabic(src) == exp


@pytest.mark.parametrize("src,exp", [
    ("za3lan", "زعلان"),
    ("farhan", "فرحان"),
    ("3atshan", "عطشان"),
    ("ga3an", "جعان"),
    ("na3san", "نعسان"),
    ("mabsoot", "مبسوط"),
])
def test_arabizi_feeling_words_keep_alef(src, exp):
    """Feeling words ending in long alef + nun keep the alef and the ta/tah letters (issue #297)."""
    assert arabizi_to_arabic(src) == exp


def test_arabizi_keeps_punctuation_and_arabic():
    assert arabizi_to_arabic("ahlan, ezayak?") == "اهلا، ازيك؟"
    assert arabizi_to_arabic("مرحبا") == "مرحبا"

def test_is_arabizi():
    assert is_arabizi("ana 3ayez a2ol 7aga")
    assert is_arabizi("ana 7abibi")
    assert is_arabizi("salam 3alaykom")
    assert is_arabizi("ezayak ya habibi")
    assert not is_arabizi("I love 3D movies")
    assert not is_arabizi("H2O is water")
    assert not is_arabizi("Hello how are you doing today")
    assert not is_arabizi("مرحبا")
    assert not is_arabizi("")

def test_classifier_heldout_accuracy():
    clf = DialectClassifier().fit(TRAIN)
    acc = clf.accuracy(TEST)
    print("held-out accuracy", acc)
    assert acc >= 0.8


def test_train_labels_match_public_dialects():
    assert set(TRAIN) == set(DIALECTS)
    assert all(len(TRAIN[label]) >= 20 for label in DIALECTS)


def test_classifier_accuracy_handles_empty_data():
    clf = DialectClassifier().fit(TRAIN)
    assert clf.accuracy({}) == 0.0
    assert clf.accuracy([]) == 0.0
    assert clf.accuracy([("ازيك يا باشا", "EGY")]) == 1.0


def test_unseen_features_use_class_priors():
    clf = DialectClassifier().fit({
        "EGY": ["ازيك يا باشا"],
        "GLF": ["شلونك يا طويل العمر"],
    })

    assert clf.scores("xyz") == pytest.approx(clf.priors)
    probabilities = clf.predict_proba("xyz")
    assert probabilities["EGY"] == pytest.approx(0.5)
    assert probabilities["GLF"] == pytest.approx(0.5)

def test_classifier_known_sentences():
    assert predict_dialect("ازيك يا باشا عامل ايه النهاردة") == "EGY"
    assert predict_dialect("شو بدك تعمل هلق") == "LEV"
    assert predict_dialect("ابغى اروح الحين وش تبي") == "GLF"
    assert predict_dialect("واش نتا غادي تجي دابا بزاف") == "MAG"
    assert predict_dialect("يجب علينا أن نحافظ على البيئة") == "MSA"

@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_predict_dialect_blank_returns_none(text):
    assert predict_dialect(text) is None

@pytest.mark.parametrize("text", [
    "12345",
    "hello world",
    "\u061f\u061f\u061f",
    "...",
    "\u0661\u0662\u0663",
    "3.14",
    "ok!",
    "\u060c \u061b",
])
def test_predict_dialect_without_arabic_letters_returns_none(text):
    assert predict_dialect(text) is None

@pytest.mark.parametrize("text,expected", [
    ("\u0627\u0632\u064a\u0643 2024", "EGY"),
    ("hello \u064a\u0627 \u0628\u0627\u0634\u0627", "EGY"),
])
def test_predict_dialect_keeps_text_with_arabic_letters(text, expected):
    assert predict_dialect(text) == expected

def test_proba_and_save_load(tmp_path):
    clf = DialectClassifier().fit(TRAIN)
    p = clf.predict_proba("انا مش عارف ايه ده")
    assert abs(sum(p.values()) - 1) < 1e-9 and set(p) == set(DIALECTS)
    f = tmp_path / "m.json"; clf.save(f)
    clf2 = DialectClassifier.load(f)
    assert clf2.predict("ايه الحلاوة دي") == clf.predict("ايه الحلاوة دي")


def test_save_writes_readable_utf8(tmp_path):
    model = DialectClassifier().fit({"EGY": ["ازيك يا باشا"]})
    path = tmp_path / "m.json"
    model.save(path)

    text = path.read_text(encoding="utf-8")
    assert "ازيك" in text
    assert "\\u" not in text

def test_pipeline_arabizi_then_dialect():
    assert predict_dialect(arabizi_to_arabic("ezayak ya basha eh el a5bar")) == "EGY"


def test_quickstart_runs_from_another_directory(tmp_path):
    path = pathlib.Path(__file__).parent.parent / "examples" / "quickstart.py"
    result = subprocess.run(
        [sys.executable, path],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=tmp_path,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr
    assert "trained on 4 sentences" in result.stdout


@pytest.mark.parametrize("src,exp", [
    ("kter", "كتير"),
    ("awiy", "اوي"),
    ("gdn", "جدا"),
    ("masa", "مساء"),
    ("masaa", "مساء"),
    ("masa el5eer", "مساء الخير"),
])
def test_arabizi_variants_kept(src, exp):
    """Spellings that must keep working alongside each other.

    awiy and masaa were added by a contributor; kter, gdn and masa were
    accidentally dropped in the same change and are restored here, so the
    greeting "masa el5eer" converts to مساء الخير again.
    """
    assert arabizi_to_arabic(src) == exp


def test_estethmar_word():
    """Word contributed in PR #16."""
    assert arabizi_to_arabic("estethmar") == "استثمار"


def test_names_saad_soad():
    from shamy_arabic import arabizi_to_arabic
    assert arabizi_to_arabic("saad") == "سعد"
    assert arabizi_to_arabic("Saad") == "سعد"
    assert arabizi_to_arabic("soad") == "سعاد"


def test_ta5asous():
    from shamy_arabic import arabizi_to_arabic
    assert arabizi_to_arabic("ta5asous") == "تخصص"


def test_arabizi_wa_conjunction():
    assert arabizi_to_arabic("wa") == "و"
    assert arabizi_to_arabic("ahlan wa marhaba") == "اهلا و مرحبا"
    assert arabizi_to_arabic("ana wa enta") == "انا و انت"


@pytest.mark.parametrize("word,expected", [
    ("elephant", "البهنت"),   # "ph" is not Arabizi: the el- is part of the word, not the article
    ("alien", "الين"),        # "ie" is not an Arabizi vowel pair
    ("election", "الكتيون"),  # "io" is not an Arabizi vowel pair
    ("eloua", "الوة"),        # "ua" follows the allowed "ou" and overlaps with it
])
def test_el_al_prefix_not_taken_for_english_spellings(word, expected):
    assert arabizi_to_arabic(word) == expected
    # the old behaviour split off the article and converted the rest on its own
    assert arabizi_to_arabic(word) != "ال" + arabizi_to_arabic(word[2:])


@pytest.mark.parametrize("word,expected", [("el3eb", "العب"), ("elkheir", "الخير")])
def test_el_prefix_kept_for_arabizi_words(word, expected):
    assert arabizi_to_arabic(word) == expected
    assert arabizi_to_arabic(word.replace("el", "al", 1)) == expected


@pytest.mark.parametrize("keep", [0, -1])
def test_squeeze_repeats_rejects_keep_below_one(keep):
    with pytest.raises(ValueError):
        squeeze_repeats("aaab", keep)


def test_normalize_repeats_zero_leaves_repeats_alone():
    assert normalize("مصرررر", repeats=0) == "مصرررر"
    assert squeeze_repeats("aaab", 1) == "ab"


def test_version_matches_pyproject():
    import pathlib
    import re
    import shamy_arabic

    pyproject = pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml"
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None
    assert shamy_arabic.__version__ == match.group(1)


@pytest.mark.parametrize("src,expected", [
    ("1000", "1000"),
    ("2000000", "2000000"),
    ("٢٠٠٠٠٠٠", "2000000"),
    ("999", "999"),
    ("جداااا", "جدا"),
    ("سعر 1000 جنيهههه", "سعر 1000 جنيه"),
])
def test_normalize_keeps_digit_runs(src, expected):
    assert normalize(src) == expected


def test_squeeze_repeats_leaves_digit_runs():
    assert squeeze_repeats("aaa1000", 1) == "a1000"
    assert squeeze_repeats("1000", 2) == "1000"


def test_normalize_keeps_ellipsis():
    assert normalize("wait... ok") == "wait... ok"
    assert normalize("انتظر... تمام") == "انتظر... تمام"
    assert normalize("جداااا...") == "جدا..."
    assert squeeze_repeats("wait... ok", 1) == "wait... ok"


def test_arabizi_leaves_mentions_and_hashtags():
    assert arabizi_to_arabic("@ahmed7 shof da") == "@ahmed7 شوف ده"
    assert arabizi_to_arabic("#ana_7abibi") == "#ana_7abibi"
    assert arabizi_to_arabic("@user #tag 7abibi") == "@user #tag حبيبي"


@pytest.mark.parametrize("src,expected", [
    ("@ahmed7", "@ahmed7"),
    ("#tag", "#tag"),
    ("mohamed 2024 @mohamed_2024", "محمد 2024 @mohamed_2024"),
])
def test_arabizi_handles_stay_verbatim(src, expected):
    assert arabizi_to_arabic(src) == expected


@pytest.mark.parametrize("src,options,expected", [
    ("10000000", {}, "10000000"),
    ("١٠٠٠٠٠٠٠", {}, "10000000"),
    ("سعر 10000000 جنيه", {}, "سعر 10000000 جنيه"),
    ("جداااا 1000", {}, "جدا 1000"),
    ("3.14", {}, "3.14"),
    ("1,000,000", {}, "1,000,000"),
    ("١٠٠٠٠٠٠٠", {"digits": False}, "١٠٠٠٠٠٠٠"),
    ("٠٠٠٠", {"digits": False}, "٠٠٠٠"),
    ("جداااا 1000", {"repeats": 0}, "جداااا 1000"),
    ("جداااا 1000", {"repeats": 2}, "جداا 1000"),
    ("0000", {"repeats": 0}, "0000"),
    ("0000", {"repeats": 2}, "0000"),
    ("٠٠٠٠", {"digits": False, "repeats": 0}, "٠٠٠٠"),
    ("٠٠٠٠", {"digits": False, "repeats": 2}, "٠٠٠٠"),
    ("3.14 1,000,000", {"repeats": 0}, "3.14 1,000,000"),
    ("3.14 1,000,000", {"repeats": 2}, "3.14 1,000,000"),
])
def test_normalize_preserves_numbers_across_options(src, options, expected):
    assert normalize(src, **options) == expected

@pytest.mark.parametrize("missing_key", ["alpha", "counts", "priors"])
def test_classifier_load_rejects_missing_model_keys(tmp_path, missing_key):
    model = {"alpha": 0.3, "counts": {}, "priors": {}}
    del model[missing_key]
    path = tmp_path / "invalid-model.json"
    path.write_text(json.dumps(model), encoding="utf-8")

    with pytest.raises(ValueError, match=re.escape(str(path))) as exc_info:
        DialectClassifier.load(path)

    assert "not a valid saved DialectClassifier model" in str(exc_info.value)


@pytest.mark.parametrize("contents", ["", "not valid JSON", "{"])
def test_classifier_load_rejects_invalid_json(tmp_path, contents):
    path = tmp_path / "invalid-model.json"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(ValueError, match=re.escape(str(path))) as exc_info:
        DialectClassifier.load(path)

    assert "not a valid saved DialectClassifier model" in str(exc_info.value)

@pytest.mark.parametrize("src,expected", [
    ("ab3tli email ana@mail.com", "ابعتلي اميل ana@mail.com"),
    ("shof https://example.com/page", "شوف https://example.com/page"),
    ("shof http://example.com:8080/a%20b", "شوف http://example.com:8080/a%20b"),
    ("shof WWW.Example.com/7abibi", "شوف WWW.Example.com/7abibi"),
    ("ana First.Last+tag@sub.example.co.uk", "انا First.Last+tag@sub.example.co.uk"),
    ("ana user_name@my-domain.example, 7abibi?", "انا user_name@my-domain.example، حبيبي؟"),
    ("shof https://example.com/search?q=ana,7abibi&next=a?b#part",
     "شوف https://example.com/search?q=ana,7abibi&next=a?b#part"),
    ("shof https://example.com/?q=a,", "شوف https://example.com/?q=a,"),
    ("shof (https://example.com/page), 7abibi?", "شوف (https://example.com/page)، حبيبي؟"),
    ("shof https://example.com/page?", "شوف https://example.com/page؟"),
    ("ana@mail.com https://example.com/#tag", "ana@mail.com https://example.com/#tag"),
    ("@user #tag 7abibi", "@user #tag حبيبي"),
    ("ahlan, ezayak?", "اهلا، ازيك؟"),
    ("مرحبا,?", "مرحبا,?"),
    ("", ""),
])
def test_arabizi_preserves_links_and_emails(src, expected):
    assert arabizi_to_arabic(src) == expected


def test_normalize_folds_presentation_forms():
    assert normalize("\ufefb") == "\u0644\u0627"
    assert normalize("\ufdf2") == "\u0627\u0644\u0644\u0647"
    assert normalize("\ufee3\ufeae\ufea3\ufe92\ufe8e") == normalize("\u0645\u0631\u062d\u0628\u0627")
    assert normalize("\ufe8d\ufedf\ufeb4\ufefc\ufee1") == "\u0627\u0644\u0633\u0644\u0627\u0645"


@pytest.mark.parametrize("method", ["predict", "predict_proba", "scores"])
def test_unfitted_classifier_raises_not_fitted(method):
    with pytest.raises(ValueError, match="not fitted"):
        getattr(DialectClassifier(), method)("\u0645\u0631\u062d\u0628\u0627")


def test_default_classifier_cached():
    from shamy_arabic import default_classifier

    classifier = default_classifier()
    assert default_classifier() is classifier
    assert classifier.labels == sorted(DIALECTS)


def test_default_classifier_still_predicts_after_unfitted_check():
    from shamy_arabic import default_classifier
    assert default_classifier().predict("\u0627\u0632\u064a\u0643 \u064a\u0627 \u0628\u0627\u0634\u0627 \u0639\u0627\u0645\u0644 \u0627\u064a\u0647") in DIALECTS


def test_lexicon_source_has_no_duplicate_keys():
    import ast, collections
    import shamy_arabic.arabizi as mod
    with open(mod.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    dicts = [n.value for n in tree.body
             if isinstance(n, (ast.Assign, ast.AnnAssign))
             and any(isinstance(t, ast.Name) and t.id == "LEXICON"
                     for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))
             and isinstance(n.value, ast.Dict)]
    assert len(dicts) == 1
    keys = [k.value for k in dicts[0].keys if isinstance(k, ast.Constant)]
    dupes = sorted(k for k, c in collections.Counter(keys).items() if c > 1)
    assert not dupes, "duplicate LEXICON keys: %s" % dupes


@pytest.mark.parametrize("name", [
    "__init__", "fit", "scores", "predict_proba", "predict", "accuracy", "save", "load",
])
def test_classifier_public_annotations_resolve(name):
    import inspect
    from typing import get_type_hints

    method = getattr(DialectClassifier, name)
    hints = get_type_hints(method)
    assert "return" in hints
    for parameter in inspect.signature(method).parameters.values():
        if parameter.name not in ("self", "cls"):
            assert parameter.name in hints


def test_classifier_fit_annotations_match_supported_inputs():
    from typing import Dict, Iterable, Tuple, Union, get_type_hints

    data_type = Union[Dict[str, Iterable[str]], Iterable[Tuple[str, str]]]
    assert get_type_hints(DialectClassifier.fit)["data"] == data_type
    assert get_type_hints(DialectClassifier.fit)["return"] is DialectClassifier
    assert get_type_hints(DialectClassifier.accuracy)["data"] == data_type
    for data in ({"MSA": ["مرحبا"]}, iter([("مرحبا", "MSA")])):
        classifier = DialectClassifier()
        assert classifier.fit(data) is classifier
        assert classifier.accuracy([("مرحبا", "MSA")]) == 1.0
def test_readme_python_example_doctest():
    readme_path = pathlib.Path(__file__).resolve().parents[1] / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")

    match = re.search(
        r"```python[ \t]*\r?\n(.*?)\r?\n```",
        readme_text,
        re.DOTALL,
    )
    assert match is not None, "README.md has no Python code block"

    test = doctest.DocTestParser().get_doctest(
        match.group(1),
        globs={},
        name="README.md",
        filename=str(readme_path),
        lineno=0,
    )

    runner = doctest.DocTestRunner()
    result = runner.run(test)

    assert result.attempted > 0, "README Python block contains no doctest examples"
    assert result.failed == 0, "README Python examples do not match expected output"


def test_every_public_name_has_a_docstring():
    import shamy_arabic
    missing = [
        name for name in shamy_arabic.__all__
        if callable(getattr(shamy_arabic, name))
        and not (getattr(shamy_arabic, name).__doc__ or "").strip()
    ]
    assert not missing, f"public names without a docstring: {missing}"


@pytest.mark.parametrize("arabizi", [
    "el7amdulillah",
    "al7amdulillah",
    "el7amdulellah",
    "hamdella",
])
def test_arabizi_alhamdulillah_variants(arabizi):
    from shamy_arabic import arabizi_to_arabic
    assert arabizi_to_arabic(arabizi) == "الحمد لله"
    assert "الحمد لله" in arabizi_to_arabic(f"ana tamam {arabizi} shukran")


@pytest.mark.parametrize("bad_alpha", [0, -1, -0.5])
def test_classifier_rejects_non_positive_alpha(bad_alpha):
    with pytest.raises(ValueError, match="alpha"):
        DialectClassifier(alpha=bad_alpha)


def test_classifier_default_alpha():
    assert DialectClassifier().alpha == 0.3


@pytest.mark.parametrize("bad_counts", [[1, 2], "not-a-dict", {"EGY": [1, 2]}])
def test_classifier_load_rejects_bad_counts(tmp_path, bad_counts):
    path = tmp_path / "bad-counts-model.json"
    path.write_text(json.dumps({"alpha": 0.3, "counts": bad_counts, "priors": {}}), encoding="utf-8")

    with pytest.raises(ValueError, match="not a valid saved"):
        DialectClassifier.load(path)


@pytest.mark.parametrize("priors", [
    {"EGY": -0.69},                          # missing GLF
    {"EGY": -0.69, "GLF": -0.69, "LEV": -1.0},  # extra LEV with no counts
])
def test_classifier_load_rejects_priors_mismatch(tmp_path, priors):
    counts = {"EGY": {"w:ازيك": 1}, "GLF": {"w:شلونك": 1}}
    path = tmp_path / "priors-mismatch-model.json"
    path.write_text(json.dumps({"alpha": 0.3, "counts": counts, "priors": priors}), encoding="utf-8")

    with pytest.raises(ValueError, match="not a valid saved"):
        DialectClassifier.load(path)


@pytest.mark.parametrize("bad_keep", [1.5, True, "2"])
def test_squeeze_repeats_rejects_non_int_keep(bad_keep):
    with pytest.raises(TypeError, match="keep must be an int"):
        squeeze_repeats("aaaa", keep=bad_keep)


def test_squeeze_repeats_keeps_valid_int():
    assert squeeze_repeats("aaaa", keep=2) == "aa"


@pytest.mark.parametrize("bad_alpha", [float("nan"), float("inf"), float("-inf")])
def test_classifier_rejects_non_finite_alpha(bad_alpha):
    with pytest.raises(ValueError, match="alpha must be > 0"):
        DialectClassifier(alpha=bad_alpha)


def test_classifier_valid_alpha_works():
    clf = DialectClassifier(alpha=0.3).fit({"EGY": ["ازيك"], "MSA": ["كيف"]})
    assert clf.predict("ازيك") == "EGY"


def test_dialect_features_strip_surrounding_punctuation():
    from shamy_arabic.dialect import _features

    feats = _features("انا بحبك جدا!!")
    assert "w:جدا" in feats
    assert "w:جدا!!" not in feats
    assert "c:!!" not in feats
    assert "c:!$" not in feats
    assert "c:!!$" not in feats
    assert _features("انا بحبك جدا!!") == _features("انا بحبك جدا")
    assert _features("!!! ؟؟؟") == []
    assert _features("جدا") == [
        "w:جدا",
        "c:^ج", "c:جد", "c:دا", "c:ا$",
        "c:^جد", "c:جدا", "c:دا$",
        "c:^جدا", "c:جدا$",
    ]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("أهلا\u200f بكم", "اهلا بكم"),
        ("أهلا\u200e بكم", "اهلا بكم"),
        ("كلمة\u200cكلمة", "كلمةكلمة"),
        ("كلمة\u200bكلمة", "كلمةكلمة"),
        ("\ufeffأهلا بكم", "اهلا بكم"),
    ],
)
def test_normalize_strips_invisible_marks(raw, expected):
    assert normalize(raw) == expected


def test_normalize_keeps_zero_width_joiner():
    assert normalize("كلمة\u200dكلمة") == "كلمة\u200dكلمة"


@pytest.mark.parametrize(
    "fn_name",
    [
        "strip_diacritics",
        "to_ascii_digits",
        "squeeze_repeats",
        "normalize",
        "is_arabizi",
        "arabizi_to_arabic",
        "predict_dialect",
    ],
)
@pytest.mark.parametrize("bad_input,expected_type", [(None, "NoneType"), (5, "int")])
def test_public_text_functions_reject_non_str(fn_name, bad_input, expected_type):
    import shamy_arabic

    fn = getattr(shamy_arabic, fn_name)
    with pytest.raises(TypeError, match=rf"{fn_name}\(\) expects a str, got {expected_type}"):
        fn(bad_input)


@pytest.mark.parametrize("word,expected", [
    ("iskandariya", "اسكندرية"),
])
def test_arabizi_iskandariya(word, expected):
    assert arabizi_to_arabic(word) == expected
    assert arabizi_to_arabic(f"ana raye7 {word} bokra") == f"انا رايح {expected} بكرة"


@pytest.mark.parametrize("word,expected", [
    ("gay3an", "جعان"),
    ("wi7sha", "وحشة"),
])
def test_arabizi_gay3an_and_wi7sha(word, expected):
    assert arabizi_to_arabic(word) == expected
    assert expected in arabizi_to_arabic(f"ana {word} awi")


@pytest.mark.parametrize("word,expected", [
    ("3shan", "عشان"),
    ("khalas", "خلاص"),
    ("ezzay", "ازاي"),
    ("ta7iya", "تحية"),
    ("salama", "سلامة"),
    ("sha3er", "شاعر"),
])
def test_arabizi_lexicon_batch_3(word, expected):
    assert arabizi_to_arabic(word) == expected
    assert expected in arabizi_to_arabic(f"ana {word} tamam")


@pytest.mark.parametrize("src,expected", [
    ("kol sana w enta tayeb", "كل سنة و انت طيب"),
    ("ramadan kareem", "رمضان كريم"),
    ("7amdellah 3ala el salama", "حمدلله على السلامة"),
    ("ta7iyati", "تحياتي"),
    ("kol", "كل"),
    ("sana", "سنة"),
    ("tayeb", "طيب"),
    ("ramadan", "رمضان"),
    ("salama", "سلامة"),
    ("3eed sa3eed", "عيد سعيد"),
    ("mabrouk", "مبروك"),
])
def test_arabizi_holiday_and_wish_phrases(src, expected):
    assert arabizi_to_arabic(src) == expected


@pytest.mark.parametrize("src,expected", [
    # A phrase inside a URL, handle, hashtag, email address or longer word is not converted.
    ("https://ex.com/kol sana", "https://ex.com/kol سنة"),
    ("www.ex.com/ramadan kareem", "www.ex.com/ramadan كريم"),
    ("@kol sana", "@kol سنة"),
    ("#ramadan_kareem", "#ramadan_kareem"),
    ("mail kol@x.com sana", "ميل kol@x.com سنة"),
    ("xramadan kareem", "كسرمدن كريم"),
    ("ramadan kareemo", "رمضان كريمو"),
    # Punctuation after a phrase is a word boundary, so the phrase still converts.
    ("ramadan kareem!", "رمضان كريم!"),
])
def test_arabizi_holiday_phrase_boundaries(src, expected):
    assert arabizi_to_arabic(src) == expected
