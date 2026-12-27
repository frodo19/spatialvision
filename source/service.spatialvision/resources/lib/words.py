"""The add-on's words in the language of the setting « Language » (language), first in « General »:
0 English, 1 Français, 2 Deutsch, 3 Español, 4 Italiano, 5 Magyar.

It is Kodi's own language, English if there are no words here in that one, until another is chosen by hand (follow()). The words
are in resources/words, one file for each language, which Kodi never reads: everything the add-on draws or says itself speaks
the one chosen at once. So does the small window of Kodi's own (« Configure »), whose texts are live (tell()). The web page has
its own language, on each device: the browser's, until another is chosen there (lang.js).
"""

import os
import re

LANGUAGES = ("en", "fr", "de", "es", "it", "hu")  # the setting's values; English first: the one for any language without words here
FILES = {"en": "en_gb.po", "fr": "fr_fr.po", "de": "de_de.po", "es": "es_es.po", "it": "it_it.po", "hu": "hu_hu.po"}  # in resources/words: the add-on's own words
SPACED = ("fr", "de", "es")  # those with a space before "%"
THOUSANDS = {"en": ",", "fr": " ", "hu": " "}  # what is between them, a point in the others; and all but English have a comma before the decimals
UNITS = {"de": ("Nit", "Nits", "Bit"), "it": ("nit", "nit", "bit"), "hu": ("nit", "nit", "bit")}  # after a number: one nit, several, bits; the others as English

_TABLES = {}  # (add-on folder, language): {number: text}
_ENTRY = re.compile(r'msgctxt "#(\d+)"\s*\nmsgid "((?:[^"\\]|\\.)*)"\s*\nmsgstr "((?:[^"\\]|\\.)*)"')


def _plain(text):
    return re.sub(r'\\(.)', lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def words_path(folder, language):
    """The file of the add-on's words in that language."""
    return os.path.join(folder, "resources", "words", FILES[language])


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().replace("\r\n", "\n")
    except OSError:
        return ""


def table(folder, language):
    """{number: text} of a language: msgstr, or msgid where msgstr is empty (English)."""
    key = (folder, language)
    if key not in _TABLES:
        _TABLES[key] = {int(number): _plain(said or english)
                        for number, english, said in _ENTRY.findall(_read(words_path(folder, language)))}
    return _TABLES[key]


def chosen(addon):
    """"en", "fr"..., as « Language » says; None if it cannot be read (not in Kodi)."""
    try:
        k = addon.getSettingInt("language")
    except Exception:  # noqa: BLE001 - no such setting here
        return None
    return LANGUAGES[k] if 0 <= k < len(LANGUAGES) else LANGUAGES[0]


def sayer(addon, language=None):
    """A function number -> text in that language (the one chosen if none), as addon.getLocalizedString."""
    language = language or chosen(addon)
    if language not in FILES:
        return addon.getLocalizedString  # Kodi's own choice, where it cannot be told
    folder = addon.getAddonInfo("path")
    words, english = table(folder, language), table(folder, "en")

    def say(number):
        return words.get(number) or english.get(number) or addon.getLocalizedString(number)

    say.language = language
    return say


def language_of(say):
    """"en", "fr"...: the language a say function speaks (Kodi's own: by its word for « Language »)."""
    return getattr(say, "language", None) or {"Langue": "fr", "Sprache": "de", "Idioma": "es", "Lingua": "it", "Nyelv": "hu"}.get(say(32432), "en")


def figures(text, language):
    """A number written as in English, "1,234.5", as that language writes it. Spanish parts the thousands from 10 000 on only."""
    if language == "en":
        return text
    whole, point, rest = text.partition(".")
    if language == "es" and len(whole.lstrip("-")) == 5:
        whole = whole.replace(",", "")
    return whole.replace(",", THOUSANDS.get(language, ".")) + ("," if point else "") + rest


def units(language):
    """What follows a number: ("nit", "nits", "bits")."""
    return UNITS.get(language, ("nit", "nits", "bits"))


def percent(say, value):
    """"100%" in English, "100 %" in French."""
    return ("%d %%" if language_of(say) in SPACED else "%d%%") % value


def both(addon, numbers):
    """{"en": {"number": text}, "fr": {...}} of those numbers: for the web page, which speaks its own."""
    return {language: {str(n): sayer(addon, language)(n) for n in numbers} for language in LANGUAGES}


# ---- the language of the add-on: Kodi's, or the one chosen

BY_HAND = 99  # in the setting « language_told »: another than Kodi's was chosen, and is kept


def ours(code):
    """What « Language » is for Kodi's own, "resource.language.fr_ca" as Kodi tells it: English for one without words here."""
    found = re.match(r"resource\.language\.([a-z]+)", str(code or ""))
    return LANGUAGES.index(found[1]) if found and found[1] in LANGUAGES else 0


def follow(addon, kodis):
    """« Language » as Kodi's (`kodis`, from ours()) until another is chosen by hand: the language if it was changed here, or None.

    « language_told » is what was last written here, -1 before the first time: once « Language » is not that any more, somebody
    chose it. So did, before there was this, whoever has another than English, which all began with."""
    now, told = addon.getSettingInt("language"), addon.getSettingInt("language_told")
    if told == BY_HAND:
        return None
    if now != (told if told >= 0 else 0):
        addon.setSettingInt("language_told", BY_HAND)
        return None
    if told != kodis:
        addon.setSettingInt("language_told", kodis)
    if now == kodis:
        return None
    addon.setSettingInt("language", kodis)
    return LANGUAGES[kodis]


# ---- Kodi's own small window, « Configure »: Kodi reads its texts when it starts, and only then. So what it reads (resources/language,
# made by tools/make_language.py, the same whatever Kodi speaks) names these properties of its home window, which hold the texts.

LIVE = (32879, 32880, 32894, 32895, 32896)  # all that window shows
PROPERTY = "spatialvision.text.%d"


def tell(addon, home):
    """Those texts in the add-on's language, in `home`, Kodi's home window."""
    say = sayer(addon)
    for number in LIVE:
        if home.getProperty(PROPERTY % number) != say(number):
            home.setProperty(PROPERTY % number, say(number))
