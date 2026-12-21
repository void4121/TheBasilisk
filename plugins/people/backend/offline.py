"""Offline helpers: input validation, phone calling codes, username guesses from a person's name."""
import re
import unicodedata

USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}$")
DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")

# E.164 country calling codes -> country (common ones; longest prefix wins).
CALLING_CODES = {
    "1": "United States / Canada (NANP)", "7": "Russia / Kazakhstan", "20": "Egypt", "27": "South Africa", "30": "Greece",
    "31": "Netherlands", "32": "Belgium", "33": "France", "34": "Spain", "36": "Hungary", "39": "Italy", "40": "Romania",
    "41": "Switzerland", "43": "Austria", "44": "United Kingdom", "45": "Denmark", "46": "Sweden", "47": "Norway",
    "48": "Poland", "49": "Germany", "51": "Peru", "52": "Mexico", "53": "Cuba", "54": "Argentina", "55": "Brazil",
    "56": "Chile", "57": "Colombia", "58": "Venezuela", "60": "Malaysia", "61": "Australia", "62": "Indonesia",
    "63": "Philippines", "64": "New Zealand", "65": "Singapore", "66": "Thailand", "81": "Japan", "82": "South Korea",
    "84": "Vietnam", "86": "China", "90": "Turkey", "91": "India", "92": "Pakistan", "93": "Afghanistan", "94": "Sri Lanka",
    "95": "Myanmar", "98": "Iran", "212": "Morocco", "213": "Algeria", "216": "Tunisia", "218": "Libya", "234": "Nigeria",
    "254": "Kenya", "255": "Tanzania", "256": "Uganda", "351": "Portugal", "352": "Luxembourg", "353": "Ireland",
    "354": "Iceland", "355": "Albania", "356": "Malta", "357": "Cyprus", "358": "Finland", "359": "Bulgaria",
    "370": "Lithuania", "371": "Latvia", "372": "Estonia", "373": "Moldova", "374": "Armenia", "375": "Belarus",
    "380": "Ukraine", "381": "Serbia", "385": "Croatia", "386": "Slovenia", "387": "Bosnia and Herzegovina",
    "420": "Czechia", "421": "Slovakia", "852": "Hong Kong", "853": "Macau", "855": "Cambodia", "880": "Bangladesh",
    "886": "Taiwan", "960": "Maldives", "961": "Lebanon", "962": "Jordan", "963": "Syria", "964": "Iraq", "965": "Kuwait",
    "966": "Saudi Arabia", "971": "United Arab Emirates", "972": "Israel", "973": "Bahrain", "974": "Qatar",
    "977": "Nepal", "994": "Azerbaijan", "995": "Georgia", "998": "Uzbekistan",
}


def check_username(v: str) -> str:
    v = v.strip().lstrip("@")
    if not USERNAME.match(v):
        raise ValueError(f"not a usable username: {v!r} (letters, digits, . _ -; may not start with -)")
    return v


def check_email(v: str) -> str:
    v = v.strip().lower()
    if not EMAIL.match(v):
        raise ValueError(f"not an email address: {v!r}")
    return v


def check_domain(v: str) -> str:
    v = v.strip().lower().rstrip(".")
    if not DOMAIN.match(v):
        raise ValueError(f"not a domain: {v!r}")
    return v


def e164(raw: str) -> str:
    """'+44 20 7946 0958' / '0044...' -> '+442079460958'. Raises ValueError without an international prefix."""
    s = raw.strip()
    digits = re.sub(r"\D", "", s)
    if s.startswith("00"):
        digits = digits[2:]
    elif not s.startswith("+"):
        raise ValueError(f"{raw!r}: write the number with its country code, e.g. +44 20 7946 0958")
    if not 7 <= len(digits) <= 15:
        raise ValueError(f"{raw!r}: an international number has 7-15 digits")
    return "+" + digits


def phone_country(number: str) -> tuple[str, str]:
    """(calling code, country) for an E.164 number; ('', '') if unknown."""
    d = number.lstrip("+")
    for n in (3, 2, 1):
        if d[:n] in CALLING_CODES:
            return d[:n], CALLING_CODES[d[:n]]
    return "", ""


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def username_guesses(full_name: str, limit: int = 12) -> list[str]:
    """Common handle patterns for 'Jane Q. Doe': janedoe, jane.doe, jdoe, doej, jane_doe, ..."""
    parts = [p for p in re.findall(r"[a-z0-9]+", _ascii(full_name)) if p]
    if len(parts) < 2:
        return [parts[0]] if parts else []
    f, l = parts[0], parts[-1]
    pats = [f + l, f"{f}.{l}", f"{f}_{l}", f"{f}-{l}", f[0] + l, f + l[0], l + f, f"{l}.{f}", l + f[0], f"{f[0]}.{l}", f, l + f[:2]]
    return [u for u in dict.fromkeys(pats) if USERNAME.match(u) and len(u) >= 3][:limit]
