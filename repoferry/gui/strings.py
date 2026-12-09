"""Centralised, translation-ready UI strings.

Every user-visible string in the GUI goes through tr(). English is the source
language; to add a language, add a catalog {english_text: translation} below
and register it in LANGUAGES.
"""
_CATALOGS = {"en": {}}
LANGUAGES = {"en": "English"}
_current = "en"


def set_language(code):
    global _current
    _current = code if code in _CATALOGS else "en"


def tr(text, **kw):
    s = _CATALOGS.get(_current, {}).get(text, text)
    return s.format(**kw) if kw else s
