"""IA: clasificador de gastos Naive Bayes multinomial entrenado con datos sintéticos.

Está escrito a mano (sin librerías de ML) para poder explicarlo paso a paso:
1. Normaliza el texto (minúsculas, sin tildes) y lo separa en palabras.
2. Cuenta cuántas veces aparece cada palabra en cada categoría.
3. Para un texto nuevo calcula la probabilidad de cada categoría (suavizado de Laplace).
La IA solo SUGIERE; nunca mueve dinero y el usuario confirma o corrige.
"""
import csv
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

TRAIN_FILE = Path(__file__).resolve().parent.parent / "data" / "gastos_entrenamiento.csv"
THRESHOLD = 0.50
ALPHA = 0.3   # suavizado; alpha y umbral se eligieron con validación leave-one-out del entrenamiento
STOPWORDS = {"de", "del", "la", "el", "los", "las", "en", "un", "una", "para", "por",
             "con", "al", "mi", "y", "a", "pago", "compra"}


def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return [w for w in re.findall(r"[a-z]+", text) if w not in STOPWORDS and len(w) > 1]


class Classifier:
    def __init__(self, path: Path = TRAIN_FILE):
        self.words = defaultdict(Counter)
        self.docs = Counter()
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                self.docs[row["categoria"]] += 1
                self.words[row["categoria"]].update(tokenize(row["descripcion"]))
        self.vocabulary = {w for counter in self.words.values() for w in counter}

    def predict(self, description: str) -> dict:
        tokens = [w for w in tokenize(description) if w in self.vocabulary]
        if not tokens:   # texto desconocido: no inventa, pide revisión
            return {"category": "Otros", "confidence": 0.0, "needs_review": True, "alternatives": []}
        scores = {}
        total_docs, v = sum(self.docs.values()), len(self.vocabulary)
        for category, counter in self.words.items():
            total = sum(counter.values())
            score = math.log(self.docs[category] / total_docs)
            for word in tokens:
                score += math.log((counter[word] + ALPHA) / (total + ALPHA * v))
            scores[category] = score
        top = max(scores.values())
        exp = {c: math.exp(s - top) for c, s in scores.items()}
        norm = sum(exp.values())
        ranking = sorted(((c, e / norm) for c, e in exp.items()), key=lambda x: -x[1])
        category, confidence = ranking[0]
        return {
            "category": category,
            "confidence": round(confidence, 3),
            "needs_review": confidence < THRESHOLD,
            "alternatives": [{"category": c, "confidence": round(p, 3)} for c, p in ranking[1:3]],
        }


classifier = Classifier()
