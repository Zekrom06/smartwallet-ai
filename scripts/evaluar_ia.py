"""Métrica de la IA: exactitud sobre frases que NO se usaron para entrenar."""
import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ai import classifier  # noqa: E402


def evaluate():
    rows = list(csv.DictReader(open(ROOT / "data" / "gastos_evaluacion.csv", encoding="utf-8")))
    ok, total, errors, sure, sure_ok = Counter(), Counter(), [], 0, 0
    for row in rows:
        r = classifier.predict(row["descripcion"])
        total[row["categoria"]] += 1
        hit = r["category"] == row["categoria"]
        ok[row["categoria"]] += hit
        if not r["needs_review"]:
            sure += 1
            sure_ok += hit
        if not hit:
            errors.append((row["descripcion"], row["categoria"], r["category"], r["confidence"]))
    return {"accuracy": sum(ok.values()) / len(rows), "n": len(rows), "ok": ok, "total": total,
            "errors": errors, "sure": sure, "sure_ok": sure_ok}


if __name__ == "__main__":
    m = evaluate()
    print(f"Exactitud global: {m['accuracy']:.1%} ({sum(m['ok'].values())}/{m['n']})")
    for category in m["total"]:
        print(f"  {category:16} {m['ok'][category]}/{m['total'][category]}")
    print(f"Sin revisión requerida (confianza >= 50%): {m['sure']}, correctas: {m['sure_ok']}")
    print("Errores (frase, real, predicha, confianza):")
    for e in m["errors"]:
        print("  ", e)
