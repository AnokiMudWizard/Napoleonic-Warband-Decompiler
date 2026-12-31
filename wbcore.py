"""Checked reader for token-based Warband module tables."""
import math


def number(value):
    if not math.isfinite(value):
        raise ValueError("Nombre non fini")
    fixed = f"{value:.6f}"
    return fixed if float(fixed) == value else str(value)


def word(text):
    if not text or "\n" in text or "\r" in text:
        raise ValueError("Texte vide ou multiligne, utiliser un espace ou ^")
    return text.replace(" ", "_").replace("\t", "_")


class Reader:
    def __init__(self, body, version=0):
        self.tokens = body.split()
        self.pos = 0
        self.meta = {}
        self.version = version

    @property
    def remaining(self):
        return len(self.tokens) - self.pos

    def peek(self):
        return self.tokens[self.pos] if self.remaining else None

    def take(self):
        if not self.remaining:
            raise ValueError("fin de fichier inattendue")
        self.pos += 1
        return self.tokens[self.pos-1]

    def i(self):
        return int(self.take())

    def f(self):
        n = float(self.take())
        if not math.isfinite(n):
            raise ValueError("Nombre non fini")
        return n

    def count(self):
        n = self.i()
        if n < 0 or n > self.remaining:
            raise ValueError(f"taille invalide ({n}, {self.remaining} valeurs restantes)")
        return n

    def id(self, prefix):
        key = self.take()
        if not key.startswith(prefix):
            raise ValueError(f"identifiant {prefix}… attendu")
        return key[len(prefix):]

    def text(self):
        return self.take().replace("_", " ")
