"""Text embeddings for Hybrid RAG.

Two interchangeable backends (EMBEDDING_BACKEND):
* ``hash``   - default. Zero-key, offline, sparse hashing-trick bag-of-words embedder with
               phrase collapsing, synonym mapping, stemming, and bigrams. Re-weighted with
               smoothed IDF at index-load time in rag.py for crisp lexical precision.
* ``openai`` - real dense semantic embeddings via OpenAI (or OpenAI-compatible) API.

Both return L2-normalized vectors so cosine similarity is a single numpy dot product.
"""
import math
import re
import zlib
from collections import Counter

import numpy as np
from django.conf import settings

DIM = 32768

_STOPWORDS = frozenset(
    "a an the and or but if then of to in on at for with by from as is are was were be been being "
    "it its this that these those i me my we our you your they their do does did have has had will "
    "would can could should may might so than too very just about into over after before when what "
    "which who how there here also get got am".split()
)

_PHRASES = [
    (r"money back", "refund"),
    (r"not working|stopped working|doesn'?t work|does not work|won'?t turn on|dead on arrival", "defective"),
    (r"wrong (?:items?|products?)|different (?:items?|products?)|not what i ordered", "wrongitem"),
    (r"not as described|not as advertised|looks different", "misdescribed"),
    (r"chang(?:ed|e) (?:of )?(?:my )?mind|don'?t like|do not like|no longer need|doesn'?t fit|does not fit", "changemind"),
    (r"where is my (?:order|package|parcel)|on its way|out for delivery", "track"),
    (r"talk to (?:a )?(?:human|person|agent)|speak to (?:a )?(?:human|person|agent)", "human"),
    (r"payment (?:was )?deducted|money (?:was )?deducted", "deducted"),
    (r"sign in|log in|cannot access", "login"),
]
_PHRASE_RES = [(re.compile(rf"\b(?:{p})\b"), repl) for p, repl in _PHRASES]

_SYNONYMS = {
    "broken": "damaged", "cracked": "damaged", "shattered": "damaged", "torn": "damaged",
    "dented": "damaged", "scratched": "damaged", "smashed": "damaged", "damage": "damaged",
    "faulty": "defective", "defect": "defective", "malfunctioning": "defective",
    "reimburse": "refund", "reimbursement": "refund", "refunded": "refund", "refunds": "refund",
    "returned": "return", "returns": "return", "returning": "return",
    "late": "delayed", "delay": "delayed", "delays": "delayed", "slow": "delayed",
    "lost": "missing", "courier": "carrier", "parcel": "package", "shipment": "package",
    "dispatched": "ship", "dispatch": "ship", "shipped": "ship", "shipping": "ship", "delivery": "deliver",
    "delivered": "deliver", "arrive": "deliver", "arrived": "deliver", "arrival": "deliver",
    "cancelled": "cancel", "canceled": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "guarantee": "warranty", "warranties": "warranty", "repair": "warranty", "replacement": "warranty",
    "agent": "human", "representative": "human", "person": "human", "escalate": "human",
    "ticket": "human", "complaint": "human", "contact": "support", "helpline": "support",
    "money": "refund", "paid": "refund", "payment": "refund",
    "hours": "hour", "timing": "hour", "open": "hour", "available": "hour",
    "cost": "fee", "charge": "fee", "charges": "fee", "fees": "fee", "price": "fee",
    "tracking": "track", "status": "track", "where": "track",
    "membership": "subscription", "plan": "subscription", "inactive": "inactive",
    "password": "login", "locked": "login", "otp": "login",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_LOW_SIGNAL = frozenset({"order", "item", "customer", "please", "help", "need", "want"})


def _stem(token):
    if len(token) > 4 and token.endswith("ies"):
        token = token[:-3] + "y"
    elif len(token) > 5 and token.endswith("ing"):
        token = token[:-3]
    elif len(token) > 4 and token.endswith("ed"):
        token = token[:-2]
    elif len(token) > 4 and token.endswith("es"):
        token = token[:-2]
    elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        token = token[:-1]
    if len(token) > 4 and token.endswith("e"):
        token = token[:-1]
    return token


def tokenize(text):
    text = (text or "").lower().replace("’", "'")
    for pattern, repl in _PHRASE_RES:
        text = pattern.sub(f" {repl} ", text)
    tokens = []
    for raw in _TOKEN_RE.findall(text):
        if raw in _STOPWORDS:
            continue
        raw = _SYNONYMS.get(raw, raw)
        tokens.append(_stem(raw))
    return tokens


class HashEmbedder:
    name = f"hash-{DIM}"
    uses_idf = True

    def embed(self, texts):
        matrix = np.zeros((len(texts), DIM), dtype=np.float32)
        for row, text in enumerate(texts):
            tokens = tokenize(text)
            features = Counter()
            for tok in tokens:
                features[tok] += 1
            for a, b in zip(tokens, tokens[1:]):
                features[f"{a}_{b}"] += 0.5
            for feature, count in features.items():
                weight = 1.0 + math.log(count) if count >= 1 else count
                if feature in _LOW_SIGNAL:
                    weight *= 0.4
                h = zlib.crc32(feature.encode())
                sign = 1.0 if zlib.crc32(feature.encode() + b"#") & 1 else -1.0
                matrix[row, h % DIM] += sign * weight
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return matrix / norms

    @staticmethod
    def encode(vector):
        nz = np.flatnonzero(vector)
        return {"i": nz.tolist(), "v": [round(float(vector[i]), 5) for i in nz]}

    @staticmethod
    def decode(stored):
        vector = np.zeros(DIM, dtype=np.float32)
        vector[stored["i"]] = stored["v"]
        return vector


class OpenAIEmbedder:
    uses_idf = False

    def __init__(self, client=None, model=None):
        self.model = model or settings.OPENAI_EMBEDDING_MODEL
        self.name = f"openai-{self.model}"
        self._client = client

    def _get_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError("Install openai: pip install -r requirements-llm.txt") from exc
            kwargs = {"api_key": settings.OPENAI_API_KEY, "timeout": 30.0}
            if settings.OPENAI_BASE_URL:
                kwargs["base_url"] = settings.OPENAI_BASE_URL
            self._client = OpenAI(**kwargs)
        return self._client

    def embed(self, texts):
        response = self._get_client().embeddings.create(model=self.model, input=list(texts))
        matrix = np.array([item.embedding for item in response.data], dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return matrix / norms

    @staticmethod
    def encode(vector):
        return [round(float(x), 5) for x in vector]

    @staticmethod
    def decode(stored):
        return np.array(stored, dtype=np.float32)


def get_embedder():
    if settings.EMBEDDING_BACKEND == "openai":
        return OpenAIEmbedder()
    return HashEmbedder()
