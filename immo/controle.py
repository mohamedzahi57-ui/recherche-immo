"""Contrôle automatique des annonces et des enchères, à chaque mise à jour (toutes les heures).

  reparer(conn)   avant le calcul des trajets : répare ce qui est sûr (commune, position, doublons, valeurs absurdes…)
  verifier(conn)  après : recalcule les critères, compte ce qui reste, écrit data/etat.json et bloque la publication
                  si la base est abîmée ou si la liste s'est vidée d'un coup (l'ancienne version reste alors en ligne).

Règles : un champ corrigé à la main n'est jamais modifié ; en cas de doute on signale, on n'invente pas.
data/etat.json est public : il ne contient que des nombres, jamais une annonce ni une adresse.

  python -m immo.controle          contrôle complet
  python -m immo.controle base     la base est-elle lisible ?
  python -m immo.controle site     la page fabriquée s'ouvre-t-elle et contient-elle les annonces ?
"""
import gzip
import json
import os
import re
import sys
from datetime import datetime, timedelta

from . import db, encheres, geo, importeur, localites, parametres

RE_FAUSSE_COMMUNE = re.compile(r"^(?:voir|message|annonce|prix|vente|bien|terrain|appartement|maison)\b", re.I)
RE_DATE_VENTE = re.compile(r"\d{4}-\d\d-\d\d(?: \d\d:\d\d)?$")
SURFACE_MAX = {"appartement": 400, "maison": 1000}
ACTIF = "COALESCE(statut, '') != 'retiré'"
VISIBLE = f"{ACTIF} AND COALESCE(hors_criteres, '') = ''"


def _proteges(b):
    return set((b["champs_modifies"] or "").split(","))


def _deplacer(conn, bien_id, lat, lon, **champs):
    """Nouvelle position : la distance et les trajets seront recalculés."""
    champs.update(lat=lat, lon=lon, distance_frontiere_km=None, trajet_voiture_min=None, trajet_voiture_source=None)
    conn.execute(f"UPDATE biens SET {', '.join(k + ' = ?' for k in champs)}, "
                 "trajet_tc_min = CASE WHEN trajet_tc_source = 'manuel' THEN trajet_tc_min END, "
                 "trajet_tc_source = CASE WHEN trajet_tc_source = 'manuel' THEN 'manuel' END WHERE id = ?",
                 (*champs.values(), bien_id))


def _annonces_vides(conn):
    """Vignettes sans prix, sans surface et sans commune (e-mail mal lu) : rien à montrer."""
    n = 0
    for b in conn.execute("SELECT * FROM biens WHERE prix IS NULL AND surface IS NULL AND commune IS NULL "
                          "AND COALESCE(enchere, 0) = 0 AND COALESCE(favori, 0) = 0 "
                          "AND COALESCE(notes, '') = ''").fetchall():
        a = conn.execute("SELECT source, texte_brut FROM annonces WHERE bien_id = ?", (b["id"],)).fetchall()
        if a and all(x["source"] != "Ajout manuel" and len((x["texte_brut"] or "").strip()) < 20 for x in a):
            conn.execute("DELETE FROM annonces WHERE bien_id = ?", (b["id"],))
            conn.execute("DELETE FROM biens WHERE id = ?", (b["id"],))
            n += 1
    return n


def _communes_manquantes(conn):
    n = 0
    for b in conn.execute("SELECT * FROM biens").fetchall():
        if b["commune"] and not RE_FAUSSE_COMMUNE.match(b["commune"]) or "commune" in _proteges(b):
            continue
        nom = None
        for a in conn.execute("SELECT texte_brut FROM annonces WHERE bien_id = ? ORDER BY id", (b["id"],)):
            nom, cp, pays = localites.lire_commune(a["texte_brut"])
            if nom:
                break
        if not nom:
            if b["commune"]:
                conn.execute("UPDATE biens SET commune = NULL WHERE id = ?", (b["id"],))
            continue
        titre = re.sub(r" – [Vv]oir l.annonce$", "", b["titre"] or "Bien")
        _deplacer(conn, b["id"], None, None, commune=nom, code_postal=cp or b["code_postal"], pays=pays,
                  titre=titre if titre.endswith(nom) else f"{titre} – {nom}")
        n += 1
    return n


def _positions(conn):
    """Homonymes mal placés : la localité proche du Luxembourg remplace celle qui est trop loin.
    Une position déjà plausible (près de la frontière, dans le bon pays) n'est jamais changée."""
    n = 0
    for b in conn.execute("SELECT * FROM biens WHERE commune IS NOT NULL").fetchall():
        if {"commune", "pays", "code_postal"} & _proteges(b):
            continue
        loc = localites.chercher(b["commune"], b["code_postal"], b["pays"])
        if not loc:
            continue
        if b["lat"] is not None:
            distance = geo.distance_frontiere_km(b["lat"], b["lon"])
            ecart = geo.distance_km(b["lat"], b["lon"], loc["lat"], loc["lon"])
            code = re.fullmatch(r"\d{4,5}", str(b["code_postal"] or "").strip()) and loc["pays"] == b["pays"]
            trop_loin = distance > 60 or (b["pays"] == "LU" and distance > 5) or (code and ecart > 12)
            faux_allemand = b["pays"] == "DE" and loc["pays"] == "LU"
            if not (trop_loin or faux_allemand) or ecart <= 3 and b["pays"] == loc["pays"]:
                continue
        elif b["pays"] == "LU" and loc["pays"] != "LU":
            continue  # « Redange » (Luxembourg) n'est pas « Rédange » (Moselle) : le géocodage en ligne tranchera
        _deplacer(conn, b["id"], loc["lat"], loc["lon"], pays=loc["pays"])
        n += 1
    return n


def _valeurs_absurdes(conn):
    n = 0
    for b in conn.execute("SELECT * FROM biens WHERE COALESCE(enchere, 0) = 0").fetchall():
        maxi = SURFACE_MAX.get(b["type_bien"])
        if b["surface"] and maxi and "surface" not in _proteges(b) and not 9 <= b["surface"] <= maxi:
            conn.execute("UPDATE biens SET surface = NULL, prix_m2 = NULL WHERE id = ?", (b["id"],))
            n += 1
        if b["prix"] and "prix" not in _proteges(b) and not 5000 <= b["prix"] <= 20_000_000:
            conn.execute("UPDATE biens SET prix = NULL, prix_m2 = NULL WHERE id = ?", (b["id"],))
            n += 1
    return n


def _fusionner(conn, garde, double):
    conn.execute("UPDATE annonces SET bien_id = ? WHERE bien_id = ?", (garde["id"], double["id"]))
    ignorer = {"id", "statut", "date_retrait", "favori", "notes", "champs_modifies", "date_ajout", "date_maj",
               "score", "hors_criteres", "titre", "description"}
    maj = {k: double[k] for k in double.keys() if k not in ignorer and garde[k] is None and double[k] is not None}
    if maj:
        conn.execute(f"UPDATE biens SET {', '.join(k + ' = ?' for k in maj)} WHERE id = ?",
                     (*maj.values(), garde["id"]))
    conn.execute("DELETE FROM biens WHERE id = ?", (double["id"],))


def _doublons(conn):
    """Même commune, type, prix et surface (même adresse et même jour pour une enchère)."""
    groupes = {}
    for b in conn.execute(f"SELECT * FROM biens WHERE {ACTIF} AND commune IS NOT NULL ORDER BY id").fetchall():
        if b["enchere"]:
            adresse = encheres._cle_adresse(b["adresse"])
            if not (adresse and re.search(r"\d", adresse) and b["vente_date"]):
                continue
            cle = ("enchere", b["commune"].lower(), adresse, b["vente_date"][:10], b["type_bien"])
        else:
            if not (b["prix"] and b["surface"] and b["type_bien"]) or b["type_bien"] == "terrain":
                continue
            cle = (b["commune"].lower(), b["type_bien"], b["prix"], b["surface"], b["chambres"])
        groupes.setdefault(cle, []).append(b)
    n = 0
    for liste in groupes.values():
        liste.sort(key=lambda b: (not (b["favori"] or b["notes"] or b["champs_modifies"]), b["id"]))
        for double in liste[1:]:
            if double["favori"] or double["notes"] or double["champs_modifies"]:
                continue
            garde = conn.execute("SELECT * FROM biens WHERE id = ?", (liste[0]["id"],)).fetchone()
            _fusionner(conn, garde, double)
            n += 1
    return n


def _geocodage_a_reessayer(conn):
    limite = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    conn.execute("DELETE FROM geocache WHERE lat IS NULL AND date < ?", (limite,))
    return 0


REPARATIONS = (("annonces_vides", _annonces_vides), ("communes_retrouvees", _communes_manquantes),
               ("positions_corrigees", _positions), ("valeurs_absurdes", _valeurs_absurdes),
               ("doublons_regroupes", _doublons), ("geocodage", _geocodage_a_reessayer))


def _lire(conn, cle):
    r = conn.execute("SELECT valeur FROM parametres WHERE cle = ?", (cle,)).fetchone()
    return json.loads(r["valeur"]) if r else {}


def _ecrire(conn, cle, valeur):
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES (?, ?)", (cle, json.dumps(valeur)))
    conn.commit()


def reparer(conn):
    """Lance chaque réparation ; si l'une échoue, elle est annulée et les autres continuent."""
    faits = _lire(conn, "_controle_en_cours")
    for nom, fonction in REPARATIONS:
        conn.commit()
        try:
            nb = fonction(conn)
            conn.commit()
        except Exception as e:  # le contrôle ne doit jamais empêcher la mise à jour
            conn.rollback()
            db.journaliser(conn, f"Contrôle « {nom} » impossible : {type(e).__name__} {e}", "erreur")
            nb = 0
        if nb:
            faits[nom] = faits.get(nom, 0) + nb
    _ecrire(conn, "_controle_en_cours", faits)
    return faits


def _recalculer(conn):
    """Critères et score relus pour tous les biens. Renvoie le nombre de biens dont le classement était faux."""
    avant = {r["id"]: (r["hors_criteres"] or "") for r in conn.execute("SELECT id, hors_criteres FROM biens")}
    importeur.recalculer_tout(conn)
    return sum(avant.get(r["id"]) != (r["hors_criteres"] or "")
               for r in conn.execute("SELECT id, hors_criteres FROM biens"))


def _restantes(conn):
    def nb(sql, *v):
        return conn.execute(sql, v).fetchone()[0]
    jour = (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    dates = [r[0] for r in conn.execute(f"SELECT vente_date FROM biens WHERE enchere = 1 AND {ACTIF}")]
    r = {
        "sans_commune": nb(f"SELECT count(*) FROM biens WHERE {VISIBLE} AND commune IS NULL"),
        "sans_position": nb(f"SELECT count(*) FROM biens WHERE {VISIBLE} AND commune IS NOT NULL AND lat IS NULL"),
        "sans_trajet": nb(f"SELECT count(*) FROM biens WHERE {VISIBLE} AND lat IS NOT NULL AND trajet_voiture_min IS NULL"),
        "encheres_date_illisible": sum(1 for d in dates if d and not RE_DATE_VENTE.match(d)),
        "encheres_sources_en_desaccord": nb(f"SELECT count(*) FROM biens WHERE enchere = 1 AND {ACTIF} "
                                            "AND COALESCE(ecart_sources, '') != ''"),
        "encheres_sans_lien_direct": nb("SELECT count(*) FROM annonces WHERE url LIKE 'https://www.google.com/url?%'"),
        "alertes_non_comprises_24h": nb("SELECT count(*) FROM journal WHERE niveau = 'alerte' AND date > ? AND "
                                        "(message LIKE 'Alerte%sans annonce%' OR message LIKE '%illisible%')", jour),
        "erreurs_24h": nb("SELECT count(*) FROM journal WHERE niveau = 'erreur' AND date > ?", jour),
    }
    dernier = nb("SELECT max(date_traitement) FROM emails_traites")
    if dernier and dernier < (datetime.now() - timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S"):
        r["aucun_email_lu_depuis_48h"] = 1
    return {k: v for k, v in r.items() if v}


def verifier(conn):
    """Contrôle complet. Renvoie (rapport, grave) ; grave = ne pas publier."""
    grave = []
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        grave.append("base_abimee")
    reparer(conn)
    p = parametres.lire(conn)
    for r in conn.execute("SELECT id FROM biens WHERE lat IS NOT NULL AND trajet_voiture_min IS NULL").fetchall():
        importeur.enrichir_bien(conn, r["id"], p)
    faits = _lire(conn, "_controle_en_cours")
    faux = _recalculer(conn)
    if faux:
        faits["criteres_recalcules"] = faux
    precedent = _lire(conn, "_controle")
    visibles = conn.execute(f"SELECT count(*) FROM biens WHERE {VISIBLE}").fetchone()[0]
    avant = precedent.get("biens_visibles") or 0
    if visibles == 0 or (avant >= 50 and visibles < 0.4 * avant):
        grave.append("liste_presque_vide")
    restantes = _restantes(conn)
    rapport = {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "etat": "BLOQUE" if grave else ("A_SURVEILLER" if restantes else "OK"),
        "graves": grave, "corrigees": faits, "restantes": restantes, "biens_visibles": visibles,
        "encheres_visibles": conn.execute(f"SELECT count(*) FROM biens WHERE enchere = 1 AND {VISIBLE}").fetchone()[0],
    }
    if not grave:
        _ecrire(conn, "_controle", rapport)
        _ecrire(conn, "_controle_en_cours", {})
    if faits or grave:
        db.journaliser(conn, "Contrôle automatique : " + (", ".join(f"{k} {v}" for k, v in faits.items()) or "rien à corriger")
                       + (f" ; BLOQUÉ : {', '.join(grave)}" if grave else "") + ".", "erreur" if grave else "info")
    return rapport, bool(grave)


def resume(conn):
    """Phrase affichée en bas de l'appli."""
    r = _lire(conn, "_controle")
    if not r:
        return ""
    n = sum(r["corrigees"].values())
    texte = f"{n} correction{'s' if n > 1 else ''} automatique{'s' if n > 1 else ''}" if n else "aucune anomalie"
    reste = sum(r["restantes"].values())
    return texte + (f", {reste} point{'s' if reste > 1 else ''} à surveiller" if reste else "")


def verifier_site():
    """La page publiée se déchiffre et contient la liste et les fiches."""
    from . import chiffrement
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(racine, "site", "index.html"), encoding="utf-8") as f:
        m = re.search(r'\{"v": 1, "iter": \d+, "sel": "[^"]+", "iv": "[^"]+", "ct": "[^"]+"\}', f.read())
    pages = json.loads(gzip.decompress(chiffrement.dechiffrer(json.loads(m.group(0)), chiffrement.mot_de_passe())))
    with db.connecter() as conn:
        visibles = conn.execute(f"SELECT count(*) FROM biens WHERE {VISIBLE}").fetchone()[0]
    fiches = sum(u.startswith("/bien/") for u in pages)
    print(f"Site vérifié : {fiches} fiches, {visibles} biens dans les critères.")
    return "/" in pages and fiches >= 0.5 * visibles


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    action = sys.argv[1] if len(sys.argv) > 1 else "tout"
    if action == "site":
        sys.exit(0 if verifier_site() else "La page fabriquée est incomplète : non publiée.")
    with db.connecter() as c:
        if action == "base":
            sain = c.execute("PRAGMA quick_check").fetchone()[0] == "ok" \
                and c.execute("SELECT count(*) FROM biens").fetchone()[0] > 0
            sys.exit(0 if sain else "Base illisible.")
        bilan, bloque = verifier(c)
    with open(os.path.join(db.DOSSIER_DATA, "etat.json"), "w", encoding="utf-8") as f:
        json.dump(bilan, f, indent=1)
    print(json.dumps(bilan, ensure_ascii=False))
    sys.exit(1 if bloque else 0)
