"""Kreator logo: ile znaków powstaje w rundzie, skąd i za ile. Kolejne źródło znaków dopisuje się tu i w services/logo.py."""

DRAWN = 3  # znaki narysowane przez Grafika jako SVG
PAINTED = 3  # znaki z modelu graficznego OpenAI, zamieniane na wektor
MAX_MARKS = 24
SOURCES = {"anthropic": "Claude", "openai": "ChatGPT", "image": "ChatGPT, obraz"}
# Szacunki w USD: runda bez OpenAI, runda z OpenAI i jedna poprawka.
DRAWN_USD, ROUND_USD, REFINE_USD = 0.15, 0.35, 0.05
