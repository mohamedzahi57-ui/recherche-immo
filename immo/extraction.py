"""Extraction des annonces contenues dans un e-mail d'alerte.

Principe (aucun accès aux sites : on lit seulement l'e-mail reçu) :
  1. on repère dans l'e-mail les liens qui pointent vers une annonce
     (atHome, Immotop, Wortimmo, SeLoger, Immoweb...) ;
  2. pour chaque lien, on prend le "bloc" de l'e-mail qui l'entoure
     (la vignette de l'annonce) ;
  3. dans le texte de ce bloc, on cherche prix, surface, chambres, commune,
     garage, terrasse, etc. avec des expressions régulières.

Les formats d'e-mails changent parfois : si un champ n'est pas reconnu,
il reste vide et vous pouvez le corriger à la main sur la fiche du bien.
"""
import base64
import hashlib
import json
import re
from urllib.parse import unquote, urlparse, parse_qs

from bs4 import BeautifulSoup

from . import communes, encheres, localites

# Reconnaissance des liens d'annonces : (nom de la source, motif de l'URL avec l'identifiant)
MOTIFS_ANNONCES = [
    # atHome : ".../id-9449010.html" (les liens ".../agence/544708" ne sont pas des annonces)
    ("atHome", re.compile(r"athome\.(?:lu|de)/(?:[\w-]+/)*id-(\d{6,})", re.I)),
    ("Immotop", re.compile(r"immotop\.lu/(?:\w+/)*?annonces?/(\d{5,})", re.I)),
    ("Wortimmo", re.compile(r"wortimmo\.lu/.*?(\d{5,})", re.I)),
    ("SeLoger", re.compile(r"seloger\.com/annonces/.*?(\d{6,})", re.I)),
    ("SeLoger", re.compile(r"seloger\.com/annonce/(?:[\w-]+/)*([A-Z0-9]{8,})(?:[/?#]|$)")),
    ("Leboncoin", re.compile(r"leboncoin\.fr/(?:ad/)?\w+/(\d{6,})", re.I)),
    ("Bien'ici", re.compile(r"bienici\.com/annonce/[\w-]*?([\w-]*\d{5,}[\w-]*)", re.I)),
    ("Logic-Immo", re.compile(r"logic-immo\.com/.*?(\d{6,})", re.I)),
    # PAP (particuliers, sans frais d'agence) : ".../annonces/maison-metz-57000-r463700207"
    ("PAP", re.compile(r"pap\.fr/annonces/[\w-]*?-(r\d{6,})", re.I)),
    # Notaires : "immobilier.notaires.fr/fr/annonce-immo/vente/maison/caen-14/1731191"
    ("Notaires", re.compile(r"immobilier\.notaires\.fr/(?:\w+/)?annonce-immo/(?:[\w-]+/)*?(\d{6,})", re.I)),
    ("Immoweb", re.compile(r"immoweb\.be/.*?/(\d{6,})", re.I)),
    # Ventes aux enchères
    ("Licitor", re.compile(r"licitor\.com/annonce/.*?/(\d{5,})\.html", re.I)),
    ("Avoventes", re.compile(r"avoventes\.fr/(?:[\w-]+/)*[\w-]*?(\d{3,})", re.I)),
    ("Enchères publiques", re.compile(r"encheres-publiques\.com/(?:fr/)?encheres/.*?_(\d{4,})", re.I)),
    ("Krieger", re.compile(r"krieger-avocats\.lu/encheres/detail/(\d+)", re.I)),
    ("Notaires", re.compile(r"immobilier\.notaires\.fr/(?:\w+/)?(?:annonce|vente)[\w-]*/(?:[\w-]+/)*?(\d{6,})", re.I)),
    ("Zimmo", re.compile(r"zimmo\.be/.*?/([A-Z0-9]{5,})", re.I)),
]

RE_PRIX = re.compile(
    r"(?:€|EUR)\s*(\d{1,3}(?:[ .,'  ]\d{3})+|\d{5,7})"
    r"|(?<!\d)(\d{1,3}(?:[ .,'  ]\d{3})+|\d{5,7})\s*(?:€|EUR|euros?)(?!\s*/\s*m)",
    re.I,
)
# "120 m²", "120m2" ou "120 m 2" (atHome écrit le 2 en exposant, séparé par un espace)
RE_SURFACE = re.compile(r"(\d{2,4}(?:[,.]\d{1,2})?)\s*m\s?(?:²|2|²)(?!\s*de\s*terrain)", re.I)
# Vignette atHome : "Maison - 3 chambres - 120 m 2 Errouville" -> la commune suit la surface
RE_COMMUNE_ATHOME = re.compile(r"\d\s*m\s?(?:²|2)\s+([A-ZÀ-Ý][\w'’ÀÂÄÇÉÈÊËÎÏÔÖÙÛÜà-ÿ.-]*(?:[ -][\w'’À-ÿ.-]+){0,5})")
RE_CHAMBRES = re.compile(r"(\d{1,2})\s*(?:chambres?|ch\b\.?|chb\.?|bedrooms?|slaapkamers?|zimmer)", re.I)
RE_ETAGE = re.compile(r"(\d{1,2})\s*(?:er|e|ème|eme|è)\s*étage|étage\s*:?\s*(\d{1,2})", re.I)
RE_CP = re.compile(r"\b(?:L-?\s?)?(\d{4,5})\b")


def _nombre(txt):
    """'450 000' / '450.000' / '450,000' -> 450000.0"""
    return float(re.sub(r"[ .,'  ]", "", txt))


def _url_mandrill(url):
    """Liens de suivi Mandrill (utilisés par atHome) : la vraie adresse est cachée,
    encodée en base64, dans le paramètre p=. On la décode sans rien télécharger."""
    if "mandrillapp.com/track" not in url:
        return None
    p = parse_qs(urlparse(url).query).get("p", [""])[0]
    try:
        externe = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
        return json.loads(externe["p"]).get("url")
    except (ValueError, KeyError, TypeError):
        return None


def deballer_url(url):
    """Les e-mails utilisent souvent des liens de suivi (redirections).
    On essaie de retrouver la vraie adresse de l'annonce cachée dedans."""
    if not url:
        return ""
    url = url.strip()
    for _ in range(3):
        cible = _url_mandrill(url)
        if cible:
            url = cible
            continue
        dec = unquote(url)
        # paramètre contenant une URL (url=, u=, redirect=, target=...)
        q = parse_qs(urlparse(dec).query)
        cible = None
        for valeurs in q.values():
            for v in valeurs:
                if v.startswith("http"):
                    cible = v
                    break
        if cible and cible != url:
            url = cible
            continue
        # URL encodée au milieu du chemin
        m = re.search(r"https?://[^\s\"'<>]+", dec[8:])
        if m and any(k in m.group(0) for k in ("athome", "immotop", "wortimmo", "seloger", "immoweb", "leboncoin",
                                                 "pap.fr", "notaires.fr", *encheres.DOMAINES)):
            url = m.group(0)
            continue
        return dec
    return url


# Immotop chiffre ses liens (clicks.immotop.lu/f/a/...) : impossible d'y lire l'identifiant
# sans ouvrir le lien (et le site bloque les robots). On reconnaît alors l'annonce au texte
# de son lien, ex. "Appartement 2 chambres 87, Route d'Arlon, Strassen".
RE_LIEN_IMMOTOP = re.compile(r"^https?://clicks\.immotop\.lu/", re.I)
RE_TITRE_ANNONCE = re.compile(r"\b(?:appartement|maison|studio|duplex|penthouse|villa|bungalow|loft|"
                              r"triplex|terrain|chambres?)\b", re.I)


def _cle_immotop_par_href(soup):
    """Associe chaque lien chiffré Immotop à une annonce, d'après le texte du lien titre.
    Le bouton "VOIR LES DÉTAILS" a le même lien que le titre : il retrouve la même annonce."""
    cles = {}
    for a in soup.find_all("a", href=True):
        if not RE_LIEN_IMMOTOP.match(a["href"]):
            continue
        titre = " ".join(a.get_text(" ").replace("﻿", " ").split())
        if titre and RE_TITRE_ANNONCE.search(titre) and a["href"] not in cles:
            empreinte = hashlib.sha1(titre.lower().encode("utf-8")).hexdigest()[:12]
            cles[a["href"]] = ("Immotop", "t-" + empreinte)
    return cles


def _cartes_seloger(soup):
    """SeLoger : chaque élément d'une vignette a son propre lien de suivi chiffré
    (click.by.seloger.com). On repère donc chaque vignette par son bouton « Voir l'annonce »
    et on identifie l'annonce par l'empreinte de son texte (type, pièces, surface, commune, prix)."""
    def est_bouton(a):
        return "voir l'annonce" in a.get_text(" ").lower().replace("’", "'")

    cartes = {}
    for bouton in [a for a in soup.find_all("a", href=True) if est_bouton(a)]:
        carte, noeud = None, bouton
        for _ in range(15):
            noeud = noeud.parent
            if noeud is None or noeud.name in ("body", "html", "[document]"):
                break
            if sum(1 for a in noeud.find_all("a", href=True) if est_bouton(a)) > 1:
                break
            if len(" ".join(noeud.get_text(" ").split())) > 400:   # on sort de la vignette
                break
            carte = noeud
        if carte is None:
            continue
        texte = " ".join(carte.get_text(" ").replace(" ", " ").replace("\xa0", " ").split())
        if not RE_PRIX.search(texte):
            continue
        empreinte = hashlib.sha1(texte.lower().encode("utf-8")).hexdigest()[:12]
        cartes[("SeLoger", "t-" + empreinte)] = {"source": "SeLoger", "id_externe": "t-" + empreinte,
                                                 "url": bouton["href"], "texte": texte}
    return cartes


# Bien'ici : liens de suivi illisibles, mais vignettes régulières :
# « Maison 5 pièces 80 m² 54190 Villerupt 170 000 € … RÉFÉRENCE : 2144051 »
RE_VIGNETTE_BIENICI = re.compile(
    r"((?:Appartement|Maison|Terrain|Immeuble|Studio|Loft|Villa|Duplex|Programme)[^€]{0,80}?)\s(\d{5})\s"
    r"([A-ZÀ-Ý][^\d€]{1,60}?)\s(\d[\d ]{3,10}) ?€.{0,160}?RÉFÉRENCE : (\S+)")


def _vignettes_bienici(soup, texte_brut):
    """Annonces d'une alerte Bien'ici. L'adresse directe vient de la version texte de l'e-mail, sans la partie
    après « ? » (elle contient votre adresse e-mail)."""
    texte = " ".join(soup.get_text(" ").replace("\xa0", " ").replace("\u202f", " ").split())
    vignettes = list(RE_VIGNETTE_BIENICI.finditer(texte))
    adresses = list(dict.fromkeys(re.findall(r"https://www\.bienici\.com/annonce/[\w%.-]+", texte_brut or "")))
    res = {}
    for i, m in enumerate(vignettes):
        reference = m.group(5)
        url = next((u for u in adresses if u.lower().endswith(reference.lower())), None) \
            or (adresses[i] if len(adresses) == len(vignettes) else "https://www.bienici.com/")
        ident = url.rsplit("/", 1)[1] or "ref-" + reference
        res[("Bien'ici", ident)] = {"source": "Bien'ici", "id_externe": ident, "url": url,
                                    "texte": m.group(0), "commune_lue": (m.group(3).strip(), m.group(2))}
    return res


def identifier_annonce(url):
    """Retourne (source, identifiant) si l'URL est une annonce reconnue, sinon (None, None)."""
    for source, motif in MOTIFS_ANNONCES:
        m = motif.search(url)
        if m:
            return source, m.group(1)
    return None, None


# Maison préfabriquée / ossature bois / modulaire, en français, allemand et anglais,
# plus les noms des principaux constructeurs (une annonce cite souvent la marque).
RE_PREFAB = re.compile(
    r"pr[ée][- ]?fabriqu|maisons? modulaires?|construction modulaire|modules? habitables?|"
    r"ossatures? bois|ossature en bois|maisons? (?:en )?bois|maisons? en kit|maisons? containers?|"
    r"bois massif|chalet en bois|"
    r"fertighaus|fertigbau|holzhaus|holzrahmen|holzst[äa]nder|modulhaus|blockhaus|"
    r"\bprefab|modular home|kit house|tiny ?house|timber frame|"
    r"weber ?haus|hanse ?haus|bien[- ]zenker|schw[öo]rer ?haus|finger ?haus|\bkampa\b|\bokal\b|"
    r"danwood|natilia|naturhome|ossabois|maisons? booa|filao bois|maisons cocoon|lumipan|"
    r"griffner|baufritz|huf ?haus|massa ?haus|eco home systems|hamboislux", re.I)


def est_prefabrique(texte):
    """Vrai si le texte d'annonce parle d'une maison préfabriquée / ossature bois / modulaire."""
    return bool(RE_PREFAB.search(texte or ""))


RE_IMG_IGNOREE = re.compile(r"logo|icon|pixel|spacer|tracking|open\.php|badge|avatar|rating|social|"
                            r"facebook|instagram|twitter|linkedin|youtube|app-?store|google-?play|\.gif(\?|$)", re.I)


def photo_du_bloc(bloc):
    """Première vraie photo (pas un logo ni un pixel de suivi) dans un bloc HTML d'annonce."""
    if not hasattr(bloc, "find_all"):
        return None
    imgs = ([bloc] if getattr(bloc, "name", "") == "img" else []) + bloc.find_all("img")
    for img in imgs:
        src = (img.get("src") or img.get("data-src") or "").strip()
        if not src.startswith("https://") or RE_IMG_IGNOREE.search(src):
            continue
        try:
            larg = int(str(img.get("width") or "0").replace("px", "") or 0)
            haut = int(str(img.get("height") or "0").replace("px", "") or 0)
        except ValueError:
            larg = haut = 0
        if (larg and larg < 90) or (haut and haut < 60):
            continue
        return src[:600]
    return None


def analyser_texte(texte, url="", source=""):
    """Analyse le texte d'une vignette d'annonce et retourne un dictionnaire de champs."""
    # ﻿ / ​ : caractères invisibles collés aux mots dans certains e-mails (Immotop)
    t = " ".join(re.sub("[﻿​‌‍]", " ", texte or "").split())
    tl = t.lower()
    champs = {}

    # Prix : on garde la première valeur plausible (20 000 à 5 000 000 EUR)
    for m in RE_PRIX.finditer(t):
        brut = m.group(1) or m.group(2)
        try:
            v = _nombre(brut)
        except ValueError:
            continue
        if 20000 <= v <= 5_000_000:
            champs["prix"] = v
            break

    # Surface habitable : première valeur entre 15 et 1000 m² (hors "terrain")
    for m in RE_SURFACE.finditer(t):
        avant = tl[max(0, m.start() - 25):m.start()]
        if "terrain" in avant or "/m" in tl[m.end():m.end() + 2]:
            continue
        v = float(m.group(1).replace(",", "."))
        if 15 <= v <= 1000:
            champs["surface"] = v
            break
    # Terrain : surface du terrain (m² ou ares), jusqu'à 1 ha
    if re.search(r"\b(?:terrain|bauland|grundstück)\b", tl) and "surface" not in champs:
        m = re.search(r"(\d{1,3}(?:[ .]\d{3})|\d{2,5})(?:[,.]\d{1,2})?\s*m\s?(?:²|2)", t) or \
            re.search(r"(\d{1,3}(?:[,.]\d{1,2})?)\s*ares?(?![a-zà-ÿ])", t)
        if m:
            if "are" in m.group(0).lower():
                v = float(m.group(1).replace(",", ".")) * 100
            else:
                v = _nombre(m.group(1))
            if 50 <= v <= 10000:
                champs["surface"] = v

    m = RE_CHAMBRES.search(t)
    if m:
        champs["chambres"] = int(m.group(1))
    elif re.search(r"\bstudio\b", tl):
        champs["chambres"] = 0
    else:
        # Annonces françaises : « 4 pièces » = séjour + 3 chambres (estimation)
        m = re.search(r"(\d{1,2})\s*pi[eè]ces?\b", tl)
        if m and int(m.group(1)) >= 2:
            champs["chambres"] = int(m.group(1)) - 1

    # Type de bien
    # (\b = mot entier : "chaussée" ne doit pas être lu comme "haus")
    re_maison = r"\b(?:maison|villa|bungalow|house|haus|pavillon|fermette)\b|plain[- ]pied"
    re_appart = r"\b(?:appartement|appart|duplex|penthouse|studio|flat|wohnung)\b|rez[- ]de[- ]jardin"
    if re.search(r"\b(?:terrain|bauland|grundstück)\b", tl) and not re.search(re_maison + "|" + re_appart, tl):
        champs["type_bien"] = "terrain"
    elif re.search(re_appart, tl):
        champs["type_bien"] = "appartement"
    elif re.search(re_maison, tl):
        champs["type_bien"] = "maison"
    elif "maison" in url.lower():
        champs["type_bien"] = "maison"
    elif "appartement" in url.lower():
        champs["type_bien"] = "appartement"

    # Étage / rez-de-chaussée / plain-pied
    if re.search(r"rez[- ]de[- ]chauss[ée]e|\brdc\b|rez[- ]de[- ]jardin|ground floor", tl):
        champs["rez_de_chaussee"] = 1
        champs["etage"] = "RDC"
    else:
        m = RE_ETAGE.search(t)
        if m:
            champs["etage"] = m.group(1) or m.group(2)
            champs["rez_de_chaussee"] = 0
    if re.search(r"plain[- ]pied|bungalow|de plain pied", tl):
        champs["plain_pied"] = 1
    if est_prefabrique(tl):
        champs["prefabrique"] = 1
        champs.setdefault("type_bien", "maison")

    # Équipements (on ne met 1 que si c'est mentionné ; sinon inconnu)
    if re.search(r"garage|box ferm", tl):
        champs["garage"] = 1
    if re.search(r"parking|emplacement|stationnement|carport", tl):
        champs["parking"] = 1
    if re.search(r"terrasse|balcon|loggia|jardin", tl):
        champs["terrasse"] = 1
    if re.search(r"\bneuf\b|neuve|vefa|sur plan|nouvelle construction|new build|neubau", tl):
        champs["neuf"] = 1
    elif re.search(r"\bancien\b|à rénover|a renover|rénovation", tl):
        champs["neuf"] = 0
    if re.search(r"travaux|à rénover|a renover|rafraîchir|rafraichir|à restaurer|renovation", tl):
        champs["travaux"] = 1

    # Commune et pays : dans le texte, puis dans l'URL (souvent "…/esch-sur-alzette/…")
    nom, code_postal = communes.commune_avec_code_postal(t)
    if nom:
        pays = "FR"
        champs["code_postal"] = code_postal
    else:
        nom, pays = communes.trouver_commune(t)
    if not nom and url:
        nom, pays = communes.trouver_commune(re.sub(r"[/_.?=&]", " ", url))
    if not nom:
        nom, code_postal, pays = localites.lire_commune(t)
        if code_postal:
            champs["code_postal"] = code_postal
    if nom:
        champs["commune"] = nom
        if pays:
            champs["pays"] = pays
    else:
        # Commune hors de nos listes (ex. Trier, Toul) : on garde le nom, sans pays.
        # La géolocalisation trouvera le pays et le bien sera écarté s'il est trop loin.
        m = re.search(r"à vendre à ([A-ZÀ-Ý][\w'’À-ÿ-]*(?:[ -](?:sur|lès|les|la|le|de|[A-ZÀ-Ý][\w'’À-ÿ-]*))*)", t) \
            or RE_COMMUNE_ATHOME.search(t)
        if m:
            champs["commune"] = re.split(r"\s+(?=\d)|\s+(?:EUR|€)", m.group(1))[0].strip(" -.")
    m = re.search(r"\bL-?\s?(\d{4})\b", t)
    if m and "code_postal" not in champs:
        champs["code_postal"] = "L-" + m.group(1)
        champs.setdefault("pays", "LU")
    champs.update(encheres.analyser(t, source))   # mise à prix, dates de vente et de visite…
    return champs


def _bloc_annonce(lien, cles_autres, cles_href=None):
    """Remonte depuis le lien jusqu'au plus petit bloc qui contient un prix,
    sans englober d'autres annonces."""
    meilleur = lien
    noeud = lien
    for _ in range(12):
        parent = noeud.parent
        if parent is None or parent.name in ("body", "html", "[document]"):
            break
        # si le parent contient le lien d'une autre annonce, on s'arrête
        autres = False
        for a in parent.find_all("a", href=True):
            s, i = (cles_href or {}).get(a["href"]) or identifier_annonce(deballer_url(a["href"]))
            if s and (s, i) in cles_autres:
                autres = True
                break
        if autres:
            break
        noeud = parent
        meilleur = parent
        if RE_PRIX.search(parent.get_text(" ")) and RE_SURFACE.search(parent.get_text(" ")):
            break
    return meilleur


def extraire_annonces(message):
    """Prend un e-mail {'html', 'text', 'subject', ...} et retourne la liste des annonces trouvées.
    Chaque annonce : {'source', 'id_externe', 'url', 'texte', + champs analysés}."""
    html = message.get("html") or ""
    texte_brut = message.get("text") or ""
    annonces = {}

    if html:
        soup = BeautifulSoup(html, "html.parser")
        for s in soup(["style", "script", "head"]):
            s.decompose()
        liens = []
        cles_href = _cle_immotop_par_href(soup)
        for a in soup.find_all("a", href=True):
            url = deballer_url(a["href"])
            source, ident = cles_href.get(a["href"]) or identifier_annonce(url)
            if source:
                liens.append((a, url, source, ident))
        cles = {(s, i) for _, _, s, i in liens}
        for a, url, source, ident in liens:
            cle = (source, ident)
            bloc = _bloc_annonce(a, cles - {cle}, cles_href)
            texte = " ".join(bloc.get_text(" ").split())
            if not RE_PRIX.search(texte):
                # Mise en page en lignes séparées (titre puis détails sur la ligne suivante) :
                # on ajoute les éléments suivants jusqu'au lien de l'annonce suivante.
                for voisin in list(bloc.find_next_siblings())[:3]:
                    if any((cles_href.get(x["href"]) or identifier_annonce(deballer_url(x["href"])))[0]
                           for x in voisin.find_all("a", href=True)):
                        break
                    texte += " " + " ".join(voisin.get_text(" ").split())
            photo = photo_du_bloc(a) or photo_du_bloc(bloc)
            if cle in annonces:
                # même annonce présente deux fois (image + titre) : on garde le texte le plus riche
                if len(texte) > len(annonces[cle]["texte"]):
                    annonces[cle]["texte"] = texte
                annonces[cle]["photo"] = annonces[cle].get("photo") or photo
                continue
            annonces[cle] = {"source": source, "id_externe": ident, "url": url, "texte": texte, "photo": photo}

        if not annonces and "seloger.com" in html:
            annonces.update(_cartes_seloger(soup))
        if "bienici.com" in html:
            annonces = _vignettes_bienici(soup, texte_brut)
            texte_brut = ""  # la version texte ne donne que des vignettes vides

    if not annonces and texte_brut:
        # E-mail en texte simple : on découpe autour de chaque lien
        for m in re.finditer(r"https?://\S+", texte_brut):
            url = deballer_url(m.group(0).rstrip(">).,"))
            source, ident = identifier_annonce(url)
            if not source or (source, ident) in annonces:
                continue
            debut = max(0, m.start() - 400)
            texte = texte_brut[debut:m.start()]
            # on ne garde que ce qui suit le lien précédent
            texte = re.split(r"https?://\S+", texte)[-1]
            annonces[(source, ident)] = {"source": source, "id_externe": ident, "url": url, "texte": texte}

    resultat = []
    for a in annonces.values():
        a.update(analyser_texte(a["texte"], a["url"], a["source"]))
        if "commune_lue" in a:
            a["commune"], a["code_postal"] = a.pop("commune_lue")
            a["pays"] = "FR"
        a["titre"] = _titre(a)
        resultat.append(a)
    return resultat


RE_URL = re.compile(r"https?://[^\s<>\"]+")


def annonce_manuelle(texte, url=""):
    """Annonce ajoutée à la main : texte copié depuis le site (et/ou son lien).
    Rien n'est téléchargé : on analyse seulement ce que vous avez collé."""
    texte = " ".join((texte or "").replace(" ", " ").replace("\xa0", " ").split())
    # Texte copié d'une page : mots et nombres parfois collés (« Schifflange400 000 € »)
    texte = re.sub(r"(?<=[a-zà-ÿ])(?=\d)|(?<=\d)(?=[A-Za-zÀ-ÿ€])|(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])", " ", texte)
    # boutons des vignettes Immotop (« message », « Visite », « 1/7 », « top »…)
    texte = re.sub(r"message(?= ?Visite)| ?Visite$|\b(?:top|nouveau|dès)\b|\b\d+ ?/ ?\d+\b", " ", texte)
    texte = " ".join(texte.split())
    url = (url or "").strip()
    if not url:
        m = RE_URL.search(texte)
        url = m.group(0).rstrip(">).,;") if m else ""
    if url:
        url = deballer_url(url)
    source, ident = identifier_annonce(url) if url else (None, None)
    if not source:
        source = "SeLoger Neuf" if "selogerneuf.com" in url else "Ajout manuel"
        ident = "m-" + hashlib.sha1((url or texte).lower().encode("utf-8")).hexdigest()[:12]
    a = {"source": source, "id_externe": ident, "url": url, "texte": texte}
    a.update(analyser_texte(RE_URL.sub(" ", texte), url, source))
    a["titre"] = _titre(a)
    return a


def _titre(a):
    morceaux = [(a.get("type_bien") or "Bien").capitalize()]
    if a.get("surface"):
        morceaux.append(f"{a['surface']:g} m²")
    if a.get("commune"):
        morceaux.append(a["commune"])
    return " – ".join(morceaux)
