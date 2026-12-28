"""Ventes aux enchères immobilières (adjudications) : Luxembourg et Lorraine frontalière.

Comme pour les autres annonces, aucun site n'est aspiré. Les ventes arrivent :
  * par les alertes e-mail (Licitor, Avoventes, Enchères publiques, notaires…) ;
  * par un e-mail à vous-même, objet « #encheres », contenant un lot JSON ;
  * à la main (page « + Ajouter » ou e-mail « #immo »).

Règles propres aux enchères :
  * la mise à prix n'est PAS le prix final : pas de prix au m², pas de points « prix » ;
  * une vente passée quitte la liste toute seule ;
  * la même vente vue sur deux sites est regroupée ; un désaccord (prix, date) est signalé.
"""
import json
import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from . import communes

CHAMPS = ["enchere", "vente_date", "vente_lieu", "visite", "consignation", "contact_vente", "occupation",
          "adresse", "frais_enchere_pct"]
SOURCES = {"Licitor", "Avoventes", "Enchères publiques", "Krieger", "Notariat.lu",
           "Le Républicain Lorrain"}
DOMAINES = ("licitor.com", "avoventes.fr", "encheres-publiques.com", "krieger-avocats.lu", "notariat.lu")

# Où regarder soi-même : ces sites n'ont pas d'alerte e-mail connue ou ne couvrent pas tout
SITES = [
    ("Luxembourg", "Notariat.lu : adjudications des notaires", "https://www.notariat.lu/adjudication"),
    ("Luxembourg", "Krieger Associates : ventes publiques", "https://www.krieger-avocats.lu/encheres/"),
    ("Meurthe-et-Moselle", "Licitor : tribunal de Val de Briey", "https://www.licitor.com/"),
    ("Meurthe-et-Moselle", "Avoventes : ventes par les avocats", "https://avoventes.fr/"),
    ("Moselle", "Le Républicain Lorrain : adjudications immobilières",
     "https://www.republicain-lorrain.fr/annonces/recherche?ta=Adjudication&dd=&df=&quoi="),
    ("Moselle", "Notaires d'Alsace-Moselle : adjudications", "https://cir-colmar-metz.notaires.fr/moselle"),
    ("Allemagne", "ZVG-Portal : ventes des tribunaux (officiel)", "https://www.zvg-portal.de/"),
    ("Luxembourg et Allemagne", "ChatHome : ventes forcées", "https://chathome.lu/fr/discover/distressed-radar"),
    ("France", "Notaires de France : ventes aux enchères",
     "https://www.immobilier.notaires.fr/fr/vente-aux-encheres-adjudication"),
]

RE_ENCHERE = re.compile(r"mise [àa] prix|adjudication|ventes? aux ench[èe]res|vente publique|"
                        r"vente notariale interactive|immo-interactif|36 ?h(?:eures)?[ -]immo", re.I)
RE_MISE_A_PRIX = re.compile(r"mises? [àa] prix\D{0,40}?(\d{1,3}(?:[ .,'\u00a0\u202f]\d{3})+|\d{3,8})(?!\d)", re.I)
RE_CONSIGNATION = re.compile(r"consignation\D{0,40}?(\d{1,3}(?:[ .'\u00a0\u202f]\d{3})+|\d{3,7})(?!\d)", re.I)
MOIS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8,
        "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}
RE_DATE = re.compile(r"\b(\d{1,2})(?:er)? (" + "|".join(MOIS) + r") (20\d{2})|\b(\d{1,2})[/.](\d{1,2})[/.](20\d{2})\b")
RE_HEURE = re.compile(r"^\D{0,6}?(\d{1,2}) ?(?:h|:)(?:eures?)? ?(\d{2})?\b")


def _dates(texte):
    """Dates du texte : [(position, 'AAAA-MM-JJ HH:MM' ou 'AAAA-MM-JJ')]."""
    t = communes.normaliser((texte or "").replace("/", "."))
    res = []
    for m in RE_DATE.finditer(t):
        j, mo, a = (m.group(1), MOIS[m.group(2)], m.group(3)) if m.group(1) else m.group(4, 5, 6)
        try:
            d = datetime(int(a), int(mo), int(j)).strftime("%Y-%m-%d")
        except ValueError:
            continue
        h = RE_HEURE.match(t[m.end():m.end() + 16])
        if h and int(h.group(1)) < 24:
            d += f" {int(h.group(1)):02d}:{int(h.group(2) or 0):02d}"
        res.append((m.start(), d))
    return t, res


def analyser(texte, source=""):
    """Champs propres aux enchères trouvés dans un texte ({} si ce n'est pas une enchère)."""
    if source not in SOURCES and not RE_ENCHERE.search(texte or ""):
        return {}
    champs = {"enchere": 1}
    m = RE_MISE_A_PRIX.search(texte)
    if m:
        champs["prix"] = float(re.sub(r"\D", "", m.group(1)))
    m = RE_CONSIGNATION.search(texte)
    if m:
        champs["consignation"] = float(re.sub(r"\D", "", m.group(1)))
    t, dates = _dates(texte)
    for pos, d in dates:
        avant = t[max(0, pos - 45):pos]
        mots = [(avant.rfind(k), k) for k in ("visite", "publie", "vente", "adjudication", "audience", "enchere")]
        dernier = max(mots)
        nature = dernier[1] if dernier[0] >= 0 else "vente"
        if nature == "visite":
            champs.setdefault("visite", d)
        elif nature != "publie":
            champs.setdefault("vente_date", d)
    if re.search(r"\binoccup|\blibres? (?:de toute )?occupation|\blibre\b", t):
        champs["occupation"] = "libre"
    elif re.search(r"\boccupee?s?\b", t):
        champs["occupation"] = "occupé"
    return champs


def _cle_adresse(v):
    return re.sub(r"[^a-z0-9]+", " ", communes.normaliser(v or "")).strip()


def meme_vente(conn, a):
    """Bien déjà connu pour la même vente aux enchères, ou None."""
    if not a.get("commune"):
        return None
    adresse = _cle_adresse(a.get("adresse"))
    jour = (a.get("vente_date") or "")[:10]
    for c in conn.execute("SELECT * FROM biens WHERE enchere = 1 AND lower(commune) = lower(?)", (a["commune"],)):
        if adresse and c["adresse"]:
            if _cle_adresse(c["adresse"]) == adresse:
                return c["id"]
            continue
        if not jour or (c["vente_date"] or "")[:10] != jour:
            continue
        if a.get("type_bien") and c["type_bien"] and a["type_bien"] != c["type_bien"]:
            continue
        if a.get("surface") and c["surface"]:
            if abs(a["surface"] - c["surface"]) <= 3:
                return c["id"]
            continue
        if a.get("prix") and c["prix"] and abs(a["prix"] - c["prix"]) <= 0.02 * c["prix"]:
            return c["id"]
    return None


def completer(conn, bien_id, a, meme_source):
    """Met à jour une vente connue. Autre source en désaccord : on garde l'ancien et on le signale."""
    b = conn.execute("SELECT * FROM biens WHERE id = ?", (bien_id,)).fetchone()
    proteges = set((b["champs_modifies"] or "").split(","))
    maj, ecarts = {}, []
    for k in CHAMPS + ["prix", "surface", "chambres", "code_postal", "titre", "description", "terrasse", "garage",
                       "parking", "travaux", "type_bien"]:
        v = a.get(k)
        if v in (None, "") or k in proteges or v == b[k]:
            continue
        if b[k] in (None, "") or (meme_source and k != "titre"):
            maj[k] = v
        elif k == "prix":
            ecarts.append(f"mise à prix de {v:,.0f} € selon {a['source']}".replace(",", " "))
        elif k == "vente_date" and str(v)[:10] != str(b[k])[:10]:
            ecarts.append(f"vente le {date_fr(v)} selon {a['source']}")
    if ecarts:
        maj["ecart_sources"] = " ; ".join(ecarts)
    if "vente_date" in maj and b["statut"] == "retiré" and maj["vente_date"][:10] >= _aujourdhui():
        maj["statut"], maj["date_retrait"] = "nouveau", None       # vente reportée
    if maj:
        conn.execute(f"UPDATE biens SET {', '.join(k + ' = ?' for k in maj)} WHERE id = ?", (*maj.values(), bien_id))
    return bool(maj)


def _aujourdhui():
    return datetime.now().strftime("%Y-%m-%d")


def lien_direct(url):
    """Gmail remplace les liens envoyés par « google.com/url?q=… » : on retrouve l'adresse d'origine."""
    u = urlparse(url or "")
    if u.netloc in ("www.google.com", "google.com") and u.path == "/url":
        cible = (parse_qs(u.query).get("q") or [""])[0]
        if cible.startswith("https://"):
            return cible
    return url or ""


def reparer_liens(conn):
    """Remet l'adresse directe sur les ventes déjà enregistrées avec un lien Google."""
    for a in conn.execute("SELECT id, url FROM annonces WHERE url LIKE 'https://www.google.com/url?%'").fetchall():
        conn.execute("UPDATE annonces SET url = ? WHERE id = ?", (lien_direct(a["url"]), a["id"]))
    conn.commit()


def retirer_ventes_passees(conn):
    """Le lendemain de la vente, le bien quitte la liste (il reste dans la base)."""
    n = conn.execute("UPDATE biens SET statut = 'retiré', date_retrait = substr(vente_date, 1, 10) "
                     "WHERE enchere = 1 AND vente_date IS NOT NULL AND substr(vente_date, 1, 10) < ? "
                     "AND COALESCE(statut, '') != 'retiré'", (_aujourdhui(),)).rowcount
    conn.commit()
    return n


def lire_lot(texte):
    """Lot JSON {"encheres": [{...}]} reçu par e-mail. Renvoie des annonces prêtes à enregistrer."""
    brut = re.sub(r"[\r\n\u00a0]+", " ", texte or "")
    lot = json.loads(brut[brut.find("{"):brut.rfind("}") + 1])["encheres"]
    res = []
    nombres = {"prix", "surface", "chambres", "garage", "parking", "terrasse", "travaux", "consignation",
               "frais_enchere_pct"}
    textes = {"titre", "commune", "code_postal", "pays", "type_bien", "adresse", "vente_date", "vente_lieu", "visite",
              "contact_vente", "occupation"}
    for e in lot:
        url = lien_direct(str(e.get("url") or ""))
        if not url.startswith("https://") or not e.get("source") or not e.get("id"):
            continue
        a = {"source": str(e["source"])[:40], "id_externe": str(e["id"])[:80], "url": url[:600],
             "texte": str(e.get("texte") or "")[:2000], "enchere": 1}
        a["description"] = a["texte"]
        for k in nombres:
            if isinstance(e.get(k), (int, float)):
                a[k] = e[k]
        for k in textes:
            if e.get(k):
                a[k] = str(e[k])[:300]
        res.append(a)
    return res


# ---------------------------------------------------------------- affichage
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS_COURTS = ["janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def date_fr(v):
    """'2027-02-03 09:00' -> 'mer. 3 févr. 2027 à 9 h' (texte libre laissé tel quel)."""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)(?: (\d\d):(\d\d))?(?:-(\d\d):(\d\d))?$", str(v or ""))
    if not m:
        return v or ""
    d = datetime(*map(int, m.group(1, 2, 3)))
    s = f"{JOURS[d.weekday()]} {d.day} {MOIS_COURTS[d.month - 1]} {d.year}"

    def heure(h, mn):
        return f"{int(h)} h" + (f" {mn}" if mn != "00" else "")
    if m.group(4):
        s += f" de {heure(*m.group(4, 5))} à {heure(*m.group(6, 7))}" if m.group(6) else f" à {heure(*m.group(4, 5))}"
    return s


def libelle_prix(b):
    """En Allemagne, le montant publié est la valeur estimée par l'expert (Verkehrswert), pas une mise à prix."""
    return "valeur estimée" if b["pays"] == "DE" else "mise à prix"


def taux_frais(b, p):
    """Frais d'adjudication estimés (%) : ceux de l'annonce s'ils sont connus."""
    if b["frais_enchere_pct"]:
        return b["frais_enchere_pct"]
    if b["pays"] == "LU":
        return p["enchere_frais_lu_pct"]
    if b["pays"] == "DE":
        return p["enchere_frais_de_pct"]
    if str(b["code_postal"] or "").startswith("57"):
        return p["enchere_frais_moselle_pct"]
    return p["enchere_frais_fr_pct"]


def simulation(b, p):
    """Coût total selon le prix final : à la mise à prix, x2, x3 (dans la limite du budget), puis au budget."""
    if not b["prix"]:
        return []
    taux = taux_frais(b, p)
    if b["pays"] == "DE":
        paliers = [("À 50 % de la valeur", b["prix"] * 0.5), ("À 70 % de la valeur", b["prix"] * 0.7),
                   ("À la valeur estimée", b["prix"])]
        return [(lib, v, round(v * (1 + taux / 100))) for lib, v in paliers]
    paliers = [("À la mise à prix", b["prix"])]
    paliers += [(f"Si le prix monte à {n} fois la mise", b["prix"] * n) for n in (2, 3) if b["prix"] * n < p["prix_max"]]
    paliers.append(("À votre budget maximum", p["prix_max"]))
    return [(lib, v, round(v * (1 + taux / 100))) for lib, v in paliers]
