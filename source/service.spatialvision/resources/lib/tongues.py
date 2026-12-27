"""The names of the languages a sound or subtitles may be in, from the code Kodi tells: "fre" -> "Français"."""

from words import LANGUAGES

# The codes for one language, its name in each of words.LANGUAGES.
NAMES = """
eng en|English|Anglais|Englisch|Inglés|Inglese|Angol
fre fra fr|French|Français|Französisch|Francés|Francese|Francia
ger deu de|German|Allemand|Deutsch|Alemán|Tedesco|Német
spa es|Spanish|Espagnol|Spanisch|Español|Spagnolo|Spanyol
ita it|Italian|Italien|Italienisch|Italiano|Italiano|Olasz
por pt pob|Portuguese|Portugais|Portugiesisch|Portugués|Portoghese|Portugál
dut nld nl|Dutch|Néerlandais|Niederländisch|Neerlandés|Olandese|Holland
hun hu|Hungarian|Hongrois|Ungarisch|Húngaro|Ungherese|Magyar
pol pl|Polish|Polonais|Polnisch|Polaco|Polacco|Lengyel
rus ru|Russian|Russe|Russisch|Ruso|Russo|Orosz
ukr uk|Ukrainian|Ukrainien|Ukrainisch|Ucraniano|Ucraino|Ukrán
cze ces cs|Czech|Tchèque|Tschechisch|Checo|Ceco|Cseh
slo slk sk|Slovak|Slovaque|Slowakisch|Eslovaco|Slovacco|Szlovák
slv sl|Slovenian|Slovène|Slowenisch|Esloveno|Sloveno|Szlovén
hrv hr|Croatian|Croate|Kroatisch|Croata|Croato|Horvát
srp sr|Serbian|Serbe|Serbisch|Serbio|Serbo|Szerb
bos bs|Bosnian|Bosnien|Bosnisch|Bosnio|Bosniaco|Bosnyák
bul bg|Bulgarian|Bulgare|Bulgarisch|Búlgaro|Bulgaro|Bolgár
mac mkd mk|Macedonian|Macédonien|Mazedonisch|Macedonio|Macedone|Macedón
alb sqi sq|Albanian|Albanais|Albanisch|Albanés|Albanese|Albán
rum ron ro|Romanian|Roumain|Rumänisch|Rumano|Rumeno|Román
gre ell el|Greek|Grec|Griechisch|Griego|Greco|Görög
tur tr|Turkish|Turc|Türkisch|Turco|Turco|Török
swe sv|Swedish|Suédois|Schwedisch|Sueco|Svedese|Svéd
nor nob nno no nb nn|Norwegian|Norvégien|Norwegisch|Noruego|Norvegese|Norvég
dan da|Danish|Danois|Dänisch|Danés|Danese|Dán
fin fi|Finnish|Finnois|Finnisch|Finés|Finlandese|Finn
ice isl is|Icelandic|Islandais|Isländisch|Islandés|Islandese|Izlandi
est et|Estonian|Estonien|Estnisch|Estonio|Estone|Észt
lav lv|Latvian|Letton|Lettisch|Letón|Lettone|Lett
lit lt|Lithuanian|Lituanien|Litauisch|Lituano|Lituano|Litván
cat ca|Catalan|Catalan|Katalanisch|Catalán|Catalano|Katalán
baq eus eu|Basque|Basque|Baskisch|Euskera|Basco|Baszk
glg gl|Galician|Galicien|Galicisch|Gallego|Galiziano|Galiciai
gle ga|Irish|Irlandais|Irisch|Irlandés|Irlandese|Ír
wel cym cy|Welsh|Gallois|Walisisch|Galés|Gallese|Walesi
lat la|Latin|Latin|Latein|Latín|Latino|Latin
heb he|Hebrew|Hébreu|Hebräisch|Hebreo|Ebraico|Héber
ara ar|Arabic|Arabe|Arabisch|Árabe|Arabo|Arab
per fas fa|Persian|Persan|Persisch|Persa|Persiano|Perzsa
hin hi|Hindi|Hindi|Hindi|Hindi|Hindi|Hindi
urd ur|Urdu|Ourdou|Urdu|Urdu|Urdu|Urdu
ben bn|Bengali|Bengali|Bengalisch|Bengalí|Bengalese|Bengáli
tam ta|Tamil|Tamoul|Tamil|Tamil|Tamil|Tamil
tel te|Telugu|Télougou|Telugu|Telugu|Telugu|Telugu
mal ml|Malayalam|Malayalam|Malayalam|Malayalam|Malayalam|Malajálam
kan kn|Kannada|Kannada|Kannada|Canarés|Kannada|Kannada
mar mr|Marathi|Marathi|Marathi|Maratí|Marathi|Maráthi
pan pa|Punjabi|Pendjabi|Punjabi|Panyabí|Punjabi|Pandzsábi
chi zho zh|Chinese|Chinois|Chinesisch|Chino|Cinese|Kínai
yue|Cantonese|Cantonais|Kantonesisch|Cantonés|Cantonese|Kantoni
cmn|Mandarin|Mandarin|Mandarin|Mandarín|Mandarino|Mandarin
jpn ja|Japanese|Japonais|Japanisch|Japonés|Giapponese|Japán
kor ko|Korean|Coréen|Koreanisch|Coreano|Coreano|Koreai
tha th|Thai|Thaï|Thailändisch|Tailandés|Thailandese|Thai
vie vi|Vietnamese|Vietnamien|Vietnamesisch|Vietnamita|Vietnamita|Vietnámi
ind id|Indonesian|Indonésien|Indonesisch|Indonesio|Indonesiano|Indonéz
may msa ms|Malay|Malais|Malaiisch|Malayo|Malese|Maláj
fil tgl tl|Filipino|Filipino|Filipino|Filipino|Filippino|Filippínó
geo kat ka|Georgian|Géorgien|Georgisch|Georgiano|Georgiano|Grúz
arm hye hy|Armenian|Arménien|Armenisch|Armenio|Armeno|Örmény
kaz kk|Kazakh|Kazakh|Kasachisch|Kazajo|Kazako|Kazah
mon mn|Mongolian|Mongol|Mongolisch|Mongol|Mongolo|Mongol
afr af|Afrikaans|Afrikaans|Afrikaans|Afrikáans|Afrikaans|Afrikaans
swa sw|Swahili|Swahili|Swahili|Suajili|Swahili|Szuahéli
mis mul|Several|Plusieurs|Mehrere|Varios|Più lingue|Több nyelv
zxx|No words|Sans paroles|Ohne Sprache|Sin diálogos|Senza parlato|Szöveg nélkül
"""
_FOUND = {}


def name(code, language="en"):
    """Its name in that language; the code itself for one that is not here."""
    if not _FOUND:
        for line in NAMES.strip().split("\n"):
            codes, *names = line.split("|")
            _FOUND.update(dict.fromkeys(codes.split(), names))
    names = _FOUND.get(code.lower().replace("_", "-").split("-")[0])
    return names[LANGUAGES.index(language)] if names else code.upper() if len(code) < 4 else code
