"""Localités du Luxembourg et des environs (60 km) : nom, code postal, pays et position.

Sert à reconnaître la commune d'une annonce et à la placer juste, sans dépendre du géocodage en ligne,
qui confond les homonymes (Thil près de Villerupt et Thil près de Reims, Gilsdorf au Luxembourg et en Allemagne…).
Données : GeoNames (licence CC BY 4.0), via github.com/zauberware/postal-codes-json-xml-csv.
"""
import math
import os
import re

from . import communes

_LIGNES = []
_PAR_NOM = {}
_PAR_CP = {}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "localites.tsv"), encoding="utf-8") as _f:
    for _l in _f:
        _pays, _cp, _nom, _lat, _lon = _l.rstrip("\r\n").split("\t")
        _x = {"pays": _pays, "cp": _cp, "nom": _nom, "lat": float(_lat), "lon": float(_lon)}
        _LIGNES.append(_x)
        _PAR_NOM.setdefault(re.sub(r"[^a-z0-9]+", " ", communes.normaliser(_nom)).strip(), []).append(_x)
        if _cp:
            _PAR_CP.setdefault((_pays, _cp), []).append(_x)

_CENTRE = (49.61, 6.13)  # Luxembourg-ville : entre deux homonymes, on garde le plus proche


def _cle(nom):
    return re.sub(r"[^a-z0-9]+", " ", communes.normaliser(nom or "")).strip()


def _eloignement(x):
    return math.hypot((x["lat"] - _CENTRE[0]) * 111, (x["lon"] - _CENTRE[1]) * 72)


def chercher(nom, code_postal="", pays=""):
    """Localité proche du Luxembourg : {'pays', 'nom', 'lat', 'lon'} ou None."""
    cle, cp = _cle(nom), str(code_postal or "").strip()
    if not cle:
        return None
    if re.fullmatch(r"\d{4,5}", cp):
        memes = _PAR_CP.get((pays, cp)) or [x for p in ("FR", "DE", "BE") for x in _PAR_CP.get((p, cp), [])
                                            if not pays]
        exact = [x for x in memes if _cle(x["nom"]) == cle or _cle(x["nom"]).startswith(cle + " ")]
        if exact:
            return exact[0]
        if pays == "DE" and memes:
            return memes[0]
        if len(cp) == 5 and cp[:2] not in ("54", "55", "57", "66"):
            return None  # code postal d'une autre région : ce n'est pas l'homonyme d'ici
    candidats = _PAR_NOM.get(cle, [])
    if not candidats and "-" in nom:  # « Perl-Nennig » : la commune, puis le village
        candidats = [x for x in _PAR_NOM.get(_cle(nom.split("-")[0]), []) if x["pays"] == "DE"]
    luxembourg = [x for x in candidats if x["pays"] == "LU"]
    if pays == "DE" and not cp and luxembourg and cle != "dillingen":  # Dillingen/Sarre : une vraie ville
        return min(luxembourg, key=_eloignement)  # sans code postal, « DE » vient d'un homonyme du géocodage
    choix = [x for x in candidats if x["pays"] == pays] or luxembourg or candidats
    return min(choix, key=_eloignement) if choix else None


RE_PARASITE = re.compile(r"voir l.annonce|message$|voir les détails|prix négociable", re.I)
_NOM = r"[A-ZÀ-Ý][\w'’À-ÿ.-]*(?:[ -][\w'’À-ÿ.-]+){0,6}"
RE_NOM_CP = re.compile(r"(?:·|à|,|-)\s*(" + _NOM + r")\s*\((\d{2}|\d{5})\)")
RE_ENTRE_TIRETS = re.compile(r"à vendre\s+-\s+(" + _NOM + r")\s+-\s+\d")
RE_CP_NOM = re.compile(r"m\s?(?:²|2)\s+(\d{5})\s+(" + _NOM + r")\s+\d")
# atHome : « 50 000 € Terrain constructible Tournai », « 157 000 € Appartement - 1 chambre Metz »
RE_FIN = re.compile(r"€\s+(?:Terrain constructible|Terrain|Appartement|Maison(?: jumelée| mitoyenne| individuelle)?|"
                    r"Résidence|Studio|Duplex|Penthouse|Loft|Villa|Triplex|Ferme|Immeuble de rapport|Bungalow|Chalet)"
                    r"(?:\s+-\s+\d+\s+(?:chambres?|pièces?|ch\.?))*(?:\s+-\s+[\d.,]+\s*m\s?(?:²|2))?\s+(" + _NOM + r")$")


def lire_commune(texte):
    """Commune d'une vignette dont le nom n'est pas dans nos listes : (nom, code postal, pays) ou (None, '', None)."""
    t = " ".join(RE_PARASITE.sub(" ", " ".join((texte or "").split())).split())
    m = RE_NOM_CP.search(t)
    if m:
        cp = m.group(2) if len(m.group(2)) == 5 else ""
        loc = chercher(m.group(1), cp, "FR")
        return (loc["nom"] if loc else m.group(1)), cp, "FR"
    m = RE_ENTRE_TIRETS.search(t)
    if m:
        loc = chercher(m.group(1))
        return m.group(1), "", loc["pays"] if loc else None
    m = RE_CP_NOM.search(t)
    if m:
        return m.group(2), m.group(1), "FR"
    m = RE_FIN.search(t)
    if m and not re.search(r"\d|m²|constructible", m.group(1)):
        loc = chercher(m.group(1))
        return m.group(1), "", loc["pays"] if loc else None
    if t.startswith(("€", "first€")) and "," in t:  # Immotop : « …, Rippig, Bech » : la commune est à la fin
        for morceau in reversed(t.split(",")):
            loc = chercher(morceau.strip(), pays="LU")
            if loc and loc["pays"] == "LU":
                return loc["nom"], "", "LU"
    return None, "", None
