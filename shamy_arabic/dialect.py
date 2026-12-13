"""Baseline Arabic dialect classifier: multinomial Naive Bayes over word and char n-grams.
Pure Python. Trained on a small built-in seed corpus by default; retrain with your own data."""
import json
import math
import unicodedata
from os import PathLike
from typing import Counter as CounterType
from typing import DefaultDict, Dict, Iterable, List, Optional, Set, Tuple, Union
from collections import Counter, defaultdict

from .normalize import _check_text, normalize
from ._corpus import TRAIN

DIALECTS = ("MSA", "EGY", "GLF", "LEV", "MAG")


def _strip_surrounding_punct(token: str) -> str:
    start = 0
    end = len(token)
    while start < end and unicodedata.category(token[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(token[end - 1]).startswith("P"):
        end -= 1
    return token[start:end]


def _features(text, n_range=(2, 4)):
    """Extract word and character n-gram features; surrounding punctuation is stripped from tokens."""
    t = normalize(text, ya=True, repeats=1)
    words = [w for raw in t.split() if (w := _strip_surrounding_punct(raw))]
    feats = ["w:" + w for w in words]
    for w in words:
        pw = f"^{w}$"
        for n in range(n_range[0], n_range[1] + 1):
            for i in range(len(pw) - n + 1):
                feats.append("c:" + pw[i:i + n])
    return feats


class DialectClassifier:
    """Multinomial Naive Bayes classifier over word and character n-grams.

    Args:
        alpha: Laplace smoothing strength (default 0.3).

    Call ``fit()`` before ``predict()``, ``predict_proba()`` or ``scores()``."""

    def __init__(self, alpha: float = 0.3) -> None:
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not math.isfinite(alpha) or alpha <= 0:
            raise ValueError("alpha must be > 0, got %r" % (alpha,))
        self.alpha = alpha
        self.labels: List[str] = []
        self.counts: Dict[str, Dict[str, int]] = {}
        self.totals: Dict[str, int] = {}
        self.priors: Dict[str, float] = {}
        self.vocab: Set[str] = set()

    def fit(self, data: Union[Dict[str, Iterable[str]], Iterable[Tuple[str, str]]]) -> "DialectClassifier":
        """data: dict label -> list of sentences, or iterable of (text, label)."""
        if isinstance(data, dict):
            for label, texts in data.items():
                if isinstance(texts, (str, bytes)):
                    raise TypeError(
                        f"fit(): the value for label {label!r} is a {type(texts).__name__}; "
                        "pass a list of sentences"
                    )
            pairs = [(t, l) for l, ts in data.items() for t in ts]
            empty_labels = sorted(set(data) - {label for _, label in pairs})
            if empty_labels:
                raise ValueError("no sentences for label(s): " + ", ".join(empty_labels))
            data = pairs
        counts: DefaultDict[str, CounterType[str]] = defaultdict(Counter)
        docs: CounterType[str] = Counter()
        for text, label in data:
            docs[label] += 1
            counts[label].update(_features(text))
        self.labels = sorted(counts)
        self.counts = {l: dict(counts[l]) for l in self.labels}
        self.totals = {l: sum(counts[l].values()) for l in self.labels}
        n = sum(docs.values())
        self.priors = {l: math.log(docs[l] / n) for l in self.labels}
        self.vocab = {f for l in self.labels for f in counts[l]}
        return self

    def scores(self, text: str) -> Dict[str, float]:
        """Return log-scores per label. Raises ``ValueError`` if the classifier is not fitted."""
        if not self.labels:
            raise ValueError("classifier is not fitted: call fit() first")
        feats = _features(text)
        v = len(self.vocab) or 1
        out = {}
        for l in self.labels:
            c, tot = self.counts[l], self.totals[l]
            s = self.priors[l]
            for f in feats:
                if f in self.vocab:
                    s += math.log((c.get(f, 0) + self.alpha) / (tot + self.alpha * v))
            out[l] = s
        return out

    def predict_proba(self, text: str) -> Dict[str, float]:
        """Return probabilities by label; values sum to 1.

        Raises ``ValueError`` if the classifier has not been fitted.
        """
        sc = self.scores(text)
        m = max(sc.values())
        exps = {l: math.exp(s - m) for l, s in sc.items()}
        z = sum(exps.values())
        return {l: e / z for l, e in exps.items()}

    def predict(self, text: str) -> str:
        """Return the label with the highest score.

        Raises ``ValueError`` if the classifier has not been fitted.
        """
        sc = self.scores(text)
        return max(sc, key=lambda label: sc[label])

    def accuracy(self, data: Union[Dict[str, Iterable[str]], Iterable[Tuple[str, str]]]) -> float:
        """Return the fraction of correct predictions, or ``0.0`` for no pairs."""
        pairs = [(t, l) for l, ts in data.items() for t in ts] if isinstance(data, dict) else list(data)
        if not pairs:
            return 0.0
        return sum(self.predict(t) == l for t, l in pairs) / len(pairs)

    def confusion(
        self, data: Union[Dict[str, Iterable[str]], Iterable[Tuple[str, str]]]
    ) -> Dict[str, Dict[str, int]]:
        """Count predictions per true label: ``{true_label: {predicted_label: count}}``.

        ``data`` has the same shape as for ``fit()`` and ``accuracy()``. Every label that
        has at least one sentence in ``data`` is a key, even if the model never saw it; inner dicts only
        hold predicted labels that occurred at least once. Empty data returns ``{}``."""
        pairs = [(t, l) for l, ts in data.items() for t in ts] if isinstance(data, dict) else list(data)
        out: Dict[str, Dict[str, int]] = {}
        for text, label in pairs:
            row = out.setdefault(label, {})
            predicted = self.predict(text)
            row[predicted] = row.get(predicted, 0) + 1
        return out

    def per_class_accuracy(
        self, data: Union[Dict[str, Iterable[str]], Iterable[Tuple[str, str]]]
    ) -> Dict[str, float]:
        """Return the fraction of correct predictions for each true label in ``data``.

        ``data`` has the same shape as for ``fit()`` and ``accuracy()``. A label the model
        was never trained on scores ``0.0``. Empty data returns ``{}``."""
        return {
            label: row.get(label, 0) / sum(row.values())
            for label, row in self.confusion(data).items()
        }

    def save(self, path: Union[str, PathLike]) -> None:
        """Write ``alpha``, feature counts and priors to a UTF-8 JSON file."""
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"alpha": self.alpha, "counts": self.counts, "priors": self.priors}, f, ensure_ascii=False)

    @classmethod
    def load(cls, path: Union[str, PathLike]) -> "DialectClassifier":
        """Load a saved model, raising ``ValueError`` if it is malformed or incomplete."""
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"{path} is not a valid saved DialectClassifier model"
            ) from exc

        required_keys = {"alpha", "counts", "priors"}
        if not isinstance(d, dict) or not required_keys.issubset(d):
            raise ValueError(f"{path} is not a valid saved DialectClassifier model")
        counts = d["counts"]
        if not isinstance(counts, dict) or not all(isinstance(v, dict) for v in counts.values()):
            raise ValueError(f"{path} is not a valid saved DialectClassifier model")
        for label, features in counts.items():
            for feature, count in features.items():
                if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                    raise ValueError(
                        f"{path} is not a valid saved DialectClassifier model: "
                        f"counts[{label!r}][{feature!r}] must be a non-negative integer, "
                        f"got {count!r}"
                    )
        priors = d["priors"]
        if not isinstance(priors, dict) or set(priors) != set(counts):
            raise ValueError(f"{path} is not a valid saved DialectClassifier model")
        for label, prior in priors.items():
            if isinstance(prior, bool) or not isinstance(prior, (int, float)) or not math.isfinite(prior):
                raise ValueError(
                    f"{path} is not a valid saved DialectClassifier model: "
                    f"priors[{label!r}] must be a finite number, got {prior!r}"
                )
        c = cls(d["alpha"])
        c.counts, c.priors = d["counts"], d["priors"]
        c.labels = sorted(c.counts)
        c.totals = {l: sum(v.values()) for l, v in c.counts.items()}
        c.vocab = {f for v in c.counts.values() for f in v}
        return c


_default = None


def default_classifier() -> DialectClassifier:
    """Return the shared classifier trained on the built-in seed corpus.

    It is built on the first call and reused after that."""
    global _default
    if _default is None:
        # Dict values are invariant; a typed copy keeps fit's public input type.
        training_data: Dict[str, Iterable[str]] = dict(TRAIN)
        _default = DialectClassifier().fit(training_data)
    return _default


_ARABIC_LETTER_BLOCKS = (
    ("\u0600", "\u06ff"),
    ("\u0750", "\u077f"),
    ("\u08a0", "\u08ff"),
    ("\ufb50", "\ufdff"),
    ("\ufe70", "\ufeff"),
)


def _has_arabic_letter(text: str) -> bool:
    """True if text holds at least one Arabic-script letter.

    Digits (including Arabic-Indic ones), punctuation and Latin text do not count,
    so a string made only of those has nothing for the classifier to read."""
    for ch in text:
        if ch.isalpha() and any(lo <= ch <= hi for lo, hi in _ARABIC_LETTER_BLOCKS):
            return True
    return False


def predict_dialect(text: str) -> Optional[str]:
    """Predict one of MSA, EGY, GLF, LEV, MAG using the built-in toy baseline.

    Returns None if text is empty, only whitespace, or holds no Arabic letter."""
    _check_text(text, "predict_dialect")
    if not text.strip() or not _has_arabic_letter(text):
        return None
    return default_classifier().predict(text)
