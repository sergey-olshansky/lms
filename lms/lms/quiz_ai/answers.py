"""Normalise notation without allowing fuzzy matches on numbers or formulae."""

import re
import unicodedata
from decimal import Decimal

from fuzzywuzzy import fuzz


def normalize(text):
	text = unicodedata.normalize("NFKC", str(text)).translate(str.maketrans("−–×·", "--**"))
	return re.sub(r"\s+", "", text).replace(",", ".").replace("→", "->")


def matches(key, answer, unordered=False):
	a, b = normalize(key), normalize(answer)
	if not a or not b or "<img" in a:
		return False
	if unordered and a.isdigit():
		return sorted(a) == sorted(re.sub(r"[.;]", "", b))
	if a == b:
		return True
	# Keep leading zeroes and digit order in encoded multiple choice answers.
	if "." in a and all(re.fullmatch(r"[+-]?\d+(?:\.\d+)?", v) for v in (a, b)):
		return Decimal(a) == Decimal(b)
	if re.fullmatch(r"[а-яёА-ЯЁ ]+", str(key)) and re.fullmatch(r"[а-яёА-ЯЁ ]+", str(answer)):
		return a.casefold() == b.casefold() or (len(a) > 5 and fuzz.token_sort_ratio(key, answer) > 85)
	if re.fullmatch(r"[a-z ]{5,}", str(key)) and re.fullmatch(r"[a-z ]+", str(answer), re.I):
		return fuzz.token_sort_ratio(key, answer) > 85
	return False
