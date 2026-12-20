"""The add-on's words in the language chosen: the setting « Language » (language), first in « General »:
0 English (the default), 1 Français, 2 Magyar.

Only that setting chooses: Kodi's own language plays no part. The words are in resources/words, one file
for each language, which Kodi never reads: everything the add-on draws or says itself speaks the one
chosen at once. Kodi's own settings dialog speaks what Kodi read from resources/language when it started:
the service writes those strings.po in the language chosen (Menu), so that the dialog speaks it from the
next start of Kodi on. The web page has its own choice, on each device (app.js).
"""

import os
import re

LANGUAGES = ("en", "fr", "hu")  # the setting's values; English first: the one for any language without words here
FILES = {"en": "en_gb.po", "fr": "fr_fr.po", "hu": "hu_hu.po"}  # in resources/words: the add-on's own words
# What Kodi reads, in resources/language: written in the language chosen, both alike (menu_text()).
MENU = (("resource.language.en_gb", "en_gb"), ("resource.language.fr_fr", "fr_fr"), ("resource.language.hu_hu", "hu_hu"))

_TABLES = {}  # (add-on folder, language): {number: text}
_ENTRY = re.compile(r'msgctxt "#(\d+)"\s*\nmsgid "((?:[^"\\]|\\.)*)"\s*\nmsgstr "((?:[^"\\]|\\.)*)"')
_MARK = "# Spatial Vision, settings menu in: "  # the first line of what Kodi reads, then the language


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
    """"en", "fr" or "hu", as « Language » says; None if it cannot be read (not in Kodi)."""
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
    """"fr", "hu" or "en": the language a say function speaks (Kodi's own: by its word for « Language »)."""
    return getattr(say, "language", None) or {"Langue": "fr", "Nyelv": "hu"}.get(say(32432), "en")


def percent(say, value):
    """"100%" in English, "100 %" in French."""
    return ("%d %%" if language_of(say) == "fr" else "%d%%") % value


def both(addon, numbers):
    """{"en": {"number": text}, "fr": {...}} of those numbers: for the web page, which speaks its own."""
    return {language: {str(n): sayer(addon, language)(n) for n in numbers} for language in LANGUAGES}


# ---- Kodi's settings dialog: the strings.po it reads, in the language chosen


def menu_text(folder, language, code):
    """The strings.po Kodi reads in resource.language.<code>, for `language`: each of its words as msgid,
    msgstr empty. Kodi takes the msgstr of its own language and, where there is none, the msgid of en_gb:
    so whatever language Kodi speaks, its settings dialog speaks this one."""
    lines = [_MARK + language, 'msgid ""', 'msgstr ""', '"Content-Type: text/plain; charset=UTF-8\\n"',
             '"Language: %s\\n"' % code, ""]
    for number, english, said in _ENTRY.findall(_read(words_path(folder, language))):
        lines += ['msgctxt "#%s"' % number, 'msgid "%s"' % (said or english), 'msgstr ""', ""]
    return "\n".join(lines)


def menu_language(folder):
    """The language the strings.po Kodi reads are written in, None if not known (written by hand)."""
    first = _read(os.path.join(folder, "resources", "language", MENU[0][0], "strings.po")).split("\n", 1)[0]
    found = first[len(_MARK):].strip() if first.startswith(_MARK) else None
    return found if found in LANGUAGES else None


def write_menu(folder, language):
    """Write the strings.po Kodi reads in `language`, those that are not so already: True if one was.
    OSError if the add-on's folder cannot be written."""
    written = False
    for name, code in MENU:
        path = os.path.join(folder, "resources", "language", name, "strings.po")
        text = menu_text(folder, language, code)
        if len(text) < 1000 or _read(path) == text:  # no words found: leave what is there
            continue
        try:
            with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(path + ".new", path)
        except OSError:
            if os.path.exists(path + ".new"):
                os.remove(path + ".new")
            raise
        written = True
    return written


class Menu:
    """The service's: Kodi's settings dialog in the language chosen, from the next start of Kodi on.

    At the start the strings.po are written as « Language » says, without a word (an update brings them
    in English). Once it is changed, they are written again, and if Kodi's dialog does not speak that
    language since its start, `ask(language)` asks whether to start Kodi again now."""

    def __init__(self, addon, log):
        self._folder = addon.getAddonInfo("path")
        self.shown = menu_language(self._folder)  # what Kodi read when it started, as far as is known
        self.chosen = chosen(addon) or LANGUAGES[0]
        self._write(log)

    def _write(self, log):
        try:
            if write_menu(self._folder, self.chosen):
                log("settings menu written in %s, for the next start of Kodi" % self.chosen)
        except OSError as err:
            log("settings menu not written in %s: %s" % (self.chosen, err))

    def look(self, addon, log, ask):
        """Whenever Kodi says the settings changed."""
        language = chosen(addon) or LANGUAGES[0]
        if language == self.chosen:
            return
        self.chosen = language
        self._write(log)
        if language != self.shown:
            ask(language)
