"""Chef d'orchestre : lit les e-mails, extrait les annonces, supprime les doublons,
puis calcule pour chaque bien : position, trajets, frais, critères et score."""
import json
import os
import re
import shutil
import threading

from . import boite_mail, encheres, extraction, frais, geo, localites, parametres, quartiers, retraits, score
from .db import connecter, journaliser, maintenant

CHAMPS_ANNONCE = ["titre", "prix", "surface", "commune", "code_postal", "pays", "type_bien", "etage",
                  "chambres", "garage", "parking", "terrasse", "neuf", "travaux", "plain_pied", "prefabrique",
                  "rez_de_chaussee", "photo", *encheres.CHAMPS]

_verrou_import = threading.Lock()


# ---------------------------------------------------------------- doublons
def chercher_doublon(conn, a):
    """Le même bien a-t-il déjà été vu (sur un autre site, ou une autre alerte) ?
    Règle : même commune, prix à ±2 %, surface à ±3 m², même nombre de chambres (si connus)."""
    if a.get("enchere"):
        return encheres.meme_vente(conn, a)
    if not (a.get("commune") and a.get("prix")):
        return None
    candidats = conn.execute(
        "SELECT * FROM biens WHERE lower(commune) = lower(?) AND prix BETWEEN ? AND ? "
        "AND COALESCE(enchere, 0) = 0",
        (a["commune"], a["prix"] * 0.98, a["prix"] * 1.02)).fetchall()
    for c in candidats:
        if a.get("surface") and c["surface"] and abs(a["surface"] - c["surface"]) > 3:
            continue
        if a.get("chambres") is not None and c["chambres"] is not None and a["chambres"] != c["chambres"]:
            continue
        if a.get("type_bien") and c["type_bien"] and a["type_bien"] != c["type_bien"]:
            continue
        return c["id"]
    return None


def enregistrer_annonce(conn, a, message, demo=False):
    """Ajoute l'annonce. Retourne 'nouveau', 'doublon' ou 'deja_vu'."""
    connue = conn.execute("SELECT bien_id FROM annonces WHERE source = ? AND id_externe = ?",
                          (a["source"], a["id_externe"])).fetchone()
    if connue:
        if a.get("enchere") and encheres.completer(conn, connue["bien_id"], a, meme_source=True):
            conn.commit()  # date reportée, mise à prix baissée…
        return "deja_vu"

    bien_id = chercher_doublon(conn, a)
    resultat = "doublon" if bien_id else "nouveau"
    if bien_id:
        if a.get("enchere"):
            encheres.completer(conn, bien_id, a, meme_source=False)
        # On complète les informations manquantes du bien existant (sans écraser)
        bien = conn.execute("SELECT * FROM biens WHERE id = ?", (bien_id,)).fetchone()
        maj = {k: a[k] for k in CHAMPS_ANNONCE if a.get(k) is not None and bien[k] is None}
        if bien["statut"] == "retiré":  # de nouveau en ligne : on le remet dans la liste
            conn.execute("UPDATE biens SET statut = 'nouveau', date_retrait = NULL WHERE id = ?", (bien_id,))
        if maj:
            conn.execute(f"UPDATE biens SET {', '.join(k + ' = ?' for k in maj)}, date_maj = ? WHERE id = ?",
                         (*maj.values(), maintenant(), bien_id))
    else:
        valeurs = {k: a.get(k) for k in CHAMPS_ANNONCE}
        valeurs.update(description=a.get("texte", "")[:2000], demo=1 if demo else 0,
                       date_ajout=maintenant(), date_maj=maintenant())
        cur = conn.execute(f"INSERT INTO biens({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})",
                           tuple(valeurs.values()))
        bien_id = cur.lastrowid

    conn.execute(
        "INSERT INTO annonces(bien_id, source, url, id_externe, email_id, texte_brut, date_reception) "
        "VALUES (?,?,?,?,?,?,?)",
        (bien_id, a["source"], a["url"], a["id_externe"], message["id"], a.get("texte", "")[:4000],
         message.get("date")))
    conn.commit()
    return resultat


# ---------------------------------------------------------------- enrichissement
def assurer_coordonnees_travail(conn, p, forcer=False):
    """Géolocalise l'adresse du travail une première fois (ou sur demande)."""
    deja = conn.execute("SELECT valeur FROM parametres WHERE cle = 'travail_lat'").fetchone()
    if deja and not forcer:
        return p
    lat, lon, _ = geo.geolocaliser(conn, p["travail_adresse"])
    if lat:
        parametres.ecrire(conn, {"travail_lat": lat, "travail_lon": lon})
        journaliser(conn, f"Coordonnées du travail : {lat:.5f}, {lon:.5f}")
        return parametres.lire(conn)
    journaliser(conn, "Impossible de géolocaliser l'adresse du travail (valeurs par défaut gardées).", "alerte")
    return p


def enrichir_bien(conn, bien_id, p, avec_reseau=True):
    """Calcule tout ce qui dérive des données du bien et l'enregistre."""
    b = dict(conn.execute("SELECT * FROM biens WHERE id = ?", (bien_id,)).fetchone())

    if b["lat"] is None and b["pays"] == "DE":
        loc = localites.chercher(b["commune"], b["code_postal"], "DE")
        if loc:
            b["lat"], b["lon"] = loc["lat"], loc["lon"]
    if avec_reseau and b["lat"] is None and b["commune"]:
        requete = ", ".join(x for x in (b["code_postal"], b["commune"], geo.NOMS_PAYS.get(b["pays"] or "", ""))
                            if x)
        lat, lon, pays = geo.geolocaliser(conn, requete)
        if lat:
            b["lat"], b["lon"] = lat, lon
            if not b["pays"] and pays:
                b["pays"] = pays

    if b["lat"] is not None:
        b["distance_frontiere_km"] = geo.distance_frontiere_km(b["lat"], b["lon"])
        if not b["pays"] and b["distance_frontiere_km"] == 0:
            b["pays"] = "LU"
        if avec_reseau:
            b["trajet_voiture_min"], b["trajet_voiture_source"] = geo.trajet_voiture(conn, b["lat"], b["lon"], p)
            if b["trajet_tc_source"] != "manuel":
                tc, source = geo.trajet_transports(conn, b["lat"], b["lon"], p)
                b["trajet_tc_min"], b["trajet_tc_source"] = tc, source

    b["prix_m2"] = round(b["prix"] / b["surface"]) if b["prix"] and b["surface"] and not b["enchere"] else None
    b["quartier"] = None
    if quartiers.est_luxembourg_ville(b["commune"]):
        textes = [r[0] for r in conn.execute("SELECT texte_brut FROM annonces WHERE bien_id = ?", (bien_id,))]
        b["quartier"] = quartiers.trouver(*textes, b["titre"], b["description"])
    f = frais.calculer_frais(b["prix"], b["pays"], b["neuf"], p)
    b["frais_total"] = f["frais_total"] if f else None
    b["cout_total"] = f["cout_total"] if f else None
    if b["enchere"] and b["prix"]:  # frais d'adjudication, sur la mise à prix
        b["frais_total"] = round(b["prix"] * encheres.taux_frais(b, p) / 100)
        b["cout_total"] = round(b["prix"] + b["frais_total"])
    b["hors_criteres"] = " | ".join(score.verifier_criteres(b, p))
    b["score"], _ = score.calculer_score(b, p)

    champs = ["lat", "lon", "pays", "distance_frontiere_km", "trajet_voiture_min", "trajet_voiture_source",
              "trajet_tc_min", "trajet_tc_source", "prix_m2", "frais_total", "cout_total", "hors_criteres",
              "score", "quartier"]
    conn.execute(f"UPDATE biens SET {', '.join(c + ' = ?' for c in champs)} WHERE id = ?",
                 (*[b[c] for c in champs], bien_id))
    conn.commit()


def rattraper_transports(conn, p, limite=250):
    """Calcule le trajet en transports en commun des biens qui n'en ont pas encore.

    Les biens d'une même commune partagent souvent la même position : le cache évite
    de redemander le même trajet. On s'arrête après `limite` biens ou 5 échecs de suite
    (service indisponible) ; la suite est reprise au prochain import."""
    lignes = conn.execute(
        "SELECT id, lat, lon FROM biens WHERE lat IS NOT NULL AND trajet_tc_min IS NULL "
        "AND IFNULL(trajet_tc_source, '') NOT IN ('manuel', 'aucun trajet trouvé') "
        "ORDER BY IFNULL(hors_criteres, '') != '', score DESC LIMIT ?", (limite,)).fetchall()
    faits, echecs = 0, 0
    for row in lignes:
        tc, source = geo.trajet_transports(conn, row["lat"], row["lon"], p)
        conn.execute("UPDATE biens SET trajet_tc_min = ?, trajet_tc_source = ? WHERE id = ?",
                     (tc, source, row["id"]))
        conn.commit()
        if tc is None and source.startswith("erreur"):
            echecs += 1
            if echecs >= 5:
                break
            continue
        echecs = 0
        enrichir_bien(conn, row["id"], p, avec_reseau=False)
        faits += tc is not None
    if lignes:
        journaliser(conn, f"Transports en commun : {faits} trajet(s) calculé(s) sur {len(lignes)} bien(s) à compléter.")
    return faits


def recalculer_tout(conn, avec_reseau=False):
    """Recalcule frais/critères/score de tous les biens (après un changement de paramètres)."""
    p = parametres.lire(conn)
    for row in conn.execute("SELECT id FROM biens").fetchall():
        enrichir_bien(conn, row["id"], p, avec_reseau=avec_reseau)


# ---------------------------------------------------------------- import principal
MOT_CLE_AJOUT = "#immo"


def est_ajout_par_email(m):
    """E-mail que vous vous envoyez à vous-même avec « #immo » dans l'objet
    (ex. depuis le téléphone : Partager l'annonce > Gmail). Seule votre propre adresse est acceptée."""
    moi = (os.getenv("IMAP_USER") or "").strip().lower()
    return bool(moi) and MOT_CLE_AJOUT in (m.get("subject") or "").lower() \
        and moi in (m.get("from") or "").lower()


MOT_CLE_COLLECTE = "#collecte"


def est_collecte_par_email(m):
    """E-mail à vous-même, objet « #collecte » : un lot d'annonces existantes (JSON) relevées sur un site.
    Sert à transmettre ces annonces à la version en ligne, qui a sa propre base."""
    moi = (os.getenv("IMAP_USER") or "").strip().lower()
    return bool(moi) and MOT_CLE_COLLECTE in (m.get("subject") or "").lower() \
        and moi in (m.get("from") or "").lower()


MOT_CLE_ENCHERES = "#encheres"


def est_lot_encheres(m):
    """E-mail à vous-même, objet « #encheres » : lot de ventes aux enchères relevées à la main."""
    moi = (os.getenv("IMAP_USER") or "").strip().lower()
    return bool(moi) and MOT_CLE_ENCHERES in (m.get("subject") or "").lower().replace("è", "e") \
        and moi in (m.get("from") or "").lower()


def importer_lot_encheres(conn, texte, p):
    """Ajoute ou met à jour les ventes du lot. Renvoie (nombre de nouvelles ventes, nombre de ventes lues)."""
    try:
        lot = encheres.lire_lot(texte)
    except (ValueError, KeyError, TypeError):
        journaliser(conn, "E-mail #encheres illisible : rien importé.", "alerte")
        return 0, 0
    nouveaux = 0
    for a in lot:
        a.setdefault("titre", extraction._titre(a))
        cle = {"id": f"encheres:{a['source']}:{a['id_externe']}", "date": maintenant()[:16]}
        nouveaux += enregistrer_annonce(conn, a, cle) == "nouveau"
        bien = conn.execute("SELECT bien_id FROM annonces WHERE source = ? AND id_externe = ?",
                            (a["source"], a["id_externe"])).fetchone()
        enrichir_bien(conn, bien["bien_id"], p)
    journaliser(conn, f"Enchères reçues par e-mail : {len(lot)} vente(s) lue(s), {nouveaux} nouvelle(s).")
    return nouveaux, len(lot)


def importer_collecte_email(conn, texte, p):
    """Importe le lot JSON {"annonces": [{"url", "texte"}, ...]}. Renvoie le nombre de nouveaux biens."""
    debut, fin = texte.find("{"), texte.rfind("}")
    try:
        annonces = json.loads(texte[debut:fin + 1])["annonces"]
    except (ValueError, KeyError):
        journaliser(conn, "E-mail #collecte illisible : rien importé.", "alerte")
        return 0
    stats = {"nouveau": 0, "doublon": 0, "deja_vu": 0}
    for a in annonces:
        res, _ = ajouter_manuellement(conn, a.get("texte", ""), a.get("url", ""), p, origine="collecte")
        stats[res] += 1
    journaliser(conn, f"Lot d'annonces existantes reçu par e-mail : {stats['nouveau']} nouveau(x) bien(s), "
                      f"{stats['doublon']} doublon(s) regroupé(s), {stats['deja_vu']} déjà connue(s).")
    return stats["nouveau"]


def ajouter_manuellement(conn, texte, url, p, origine="formulaire"):
    """Ajoute un bien à partir du texte et/ou du lien collés. Retourne (résultat, id du bien)."""
    a = extraction.annonce_manuelle(texte, url)
    message = {"id": f"{origine}:{a['source']}:{a['id_externe']}", "date": maintenant()[:16]}
    res = enregistrer_annonce(conn, a, message)
    row = conn.execute("SELECT bien_id FROM annonces WHERE source = ? AND id_externe = ?",
                       (a["source"], a["id_externe"])).fetchone()
    bien_id = row["bien_id"] if row else None
    if bien_id and res != "deja_vu":
        enrichir_bien(conn, bien_id, p)
    return res, bien_id


def traiter_messages(conn, messages, p, demo=False, photos_a_completer=False):
    stats = {"emails": 0, "nouveaux": 0, "doublons": 0, "ignores": 0}
    for m in messages:
        if conn.execute("SELECT 1 FROM emails_traites WHERE message_id = ?", (m["id"],)).fetchone():
            if photos_a_completer and m.get("html"):
                completer_photos(conn, m)
            continue
        if retraits.est_email_retrait(m):
            texte = m.get("text") or extraction.BeautifulSoup(m.get("html") or "", "html.parser").get_text("\n")
            retraits.appliquer_email_retrait(conn, texte)
            conn.execute("INSERT OR IGNORE INTO emails_traites VALUES (?,?,?,?,?,?,?)",
                         (m["id"], m["subject"], m["from"], m["date"], 0, m["origine"], maintenant()))
            conn.commit()
            stats["emails"] += 1
            continue
        if est_lot_encheres(m):
            texte = m.get("text") or extraction.BeautifulSoup(m.get("html") or "", "html.parser").get_text(" ")
            nb, lues = importer_lot_encheres(conn, texte, p)
            conn.execute("INSERT OR IGNORE INTO emails_traites VALUES (?,?,?,?,?,?,?)",
                         (m["id"], m["subject"], m["from"], m["date"], lues, m["origine"], maintenant()))
            conn.commit()
            stats["emails"] += 1
            stats["nouveaux"] += nb
            continue
        if est_collecte_par_email(m):
            nb = importer_collecte_email(conn, m.get("text") or "", p)
            conn.execute("INSERT OR IGNORE INTO emails_traites VALUES (?,?,?,?,?,?,?)",
                         (m["id"], m["subject"], m["from"], m["date"], nb, m["origine"], maintenant()))
            conn.commit()
            stats["emails"] += 1
            stats["nouveaux"] += nb
            continue
        if est_ajout_par_email(m):
            texte = m.get("text") or extraction.BeautifulSoup(m.get("html") or "", "html.parser").get_text(" ")
            res, _ = ajouter_manuellement(conn, texte, "", p, origine="email")
            stats["nouveaux" if res == "nouveau" else "doublons"] += res != "deja_vu"
            conn.execute("INSERT OR IGNORE INTO emails_traites VALUES (?,?,?,?,?,?,?)",
                         (m["id"], m["subject"], m["from"], m["date"], 1, m["origine"], maintenant()))
            conn.commit()
            stats["emails"] += 1
            continue
        if m["origine"] != "fichier" and not boite_mail.expediteur_autorise(m["from"], p["expediteurs_alertes"]):
            stats["ignores"] += 1
            continue
        annonces = extraction.extraire_annonces(m)
        if not annonces and any(d in (m["from"] or "").lower() for d in encheres.DOMAINES) \
                and not re.search(r"inscription|mot de passe|bienvenue", m["subject"] or "", re.I):
            journaliser(conn, f"Alerte enchères sans annonce reconnue : {m['subject']}", "alerte")
        elif not annonces and re.search(r"nouvelles? annonces?|nouveaux? biens?", m["subject"] or "", re.I):
            journaliser(conn, f"Alerte sans annonce reconnue : {m['subject']}", "alerte")
        nb = 0
        for a in annonces:
            res = enregistrer_annonce(conn, a, m, demo=demo)
            if res == "nouveau":
                stats["nouveaux"] += 1
                nb += 1
            elif res == "doublon":
                stats["doublons"] += 1
        conn.execute("INSERT OR IGNORE INTO emails_traites VALUES (?,?,?,?,?,?,?)",
                     (m["id"], m["subject"], m["from"], m["date"], len(annonces), m["origine"], maintenant()))
        conn.commit()
        stats["emails"] += 1
        if m.get("chemin") and not demo:  # fichier .eml déposé : on le range pour ne pas le relire
            dossier = os.path.join(os.path.dirname(m["chemin"]), "deja_importes")
            os.makedirs(dossier, exist_ok=True)
            shutil.move(m["chemin"], os.path.join(dossier, os.path.basename(m["chemin"])))
    return stats


def completer_photos(conn, m):
    """E-mail déjà importé : on récupère seulement les photos des biens qui n'en ont pas."""
    try:
        annonces = extraction.extraire_annonces(m)
    except Exception:
        return
    for a in annonces:
        if a.get("photo"):
            conn.execute("UPDATE biens SET photo = ? WHERE photo IS NULL AND id IN "
                         "(SELECT bien_id FROM annonces WHERE source = ? AND id_externe = ?)",
                         (a["photo"], a["source"], a["id_externe"]))
    conn.commit()


def reperer_prefabriquees(conn):
    """Une seule fois (puis à chaque nouvelle version de la liste de mots-clés) : relit le texte
    des annonces déjà reçues pour repérer les maisons préfabriquées / ossature bois."""
    version = "3"
    deja = conn.execute("SELECT valeur FROM parametres WHERE cle = '_prefab_version'").fetchone()
    if deja and deja["valeur"] == version:
        return 0
    nb = 0
    for b in conn.execute("SELECT b.id, b.titre, b.description, b.type_bien, "
                          "group_concat(a.texte_brut, ' ') textes FROM biens b "
                          "LEFT JOIN annonces a ON a.bien_id = b.id GROUP BY b.id").fetchall():
        if b["type_bien"] == "terrain":
            continue
        texte = " ".join(x or "" for x in (b["titre"], b["description"], b["textes"]))
        if extraction.est_prefabrique(texte):
            conn.execute("UPDATE biens SET prefabrique = 1, type_bien = coalesce(type_bien, 'maison') "
                         "WHERE id = ?", (b["id"],))
            nb += 1
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_prefab_version', ?)", (version,))
    conn.commit()
    if nb:
        journaliser(conn, f"{nb} maison(s) préfabriquée(s) / ossature bois repérée(s) dans les annonces reçues.")
    return nb


def _relire_alertes_immotop(conn):
    """Une seule fois : les alertes Immotop lues avant que l'appli sache les décoder
    (0 annonce trouvée) sont oubliées pour être relues. Retourne la date de la plus ancienne."""
    if conn.execute("SELECT 1 FROM parametres WHERE cle = '_relu_immotop'").fetchone():
        return None
    filtre = ("FROM emails_traites WHERE nb_annonces = 0 AND expediteur LIKE '%immotop%' "
              "AND sujet LIKE '%nouvelle%annonce%'")
    plus_ancienne = conn.execute("SELECT min(date_reception) d " + filtre).fetchone()["d"]
    conn.execute("DELETE " + filtre)
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_relu_immotop', 'true')")
    conn.commit()
    return plus_ancienne


def corriger_communes(conn):
    """Une seule fois : relit la commune de chaque bien avec la règle « premier nom de lieu du texte »
    (avant, le nom de l'agence, ex. « Engel & Völkers LUXEMBOURG », pouvait l'emporter).
    Les communes corrigées à la main ne sont pas touchées. Les biens modifiés seront relocalisés."""
    if conn.execute("SELECT 1 FROM parametres WHERE cle = '_communes_v2'").fetchone():
        return 0
    from . import communes
    corriges = 0
    for b in conn.execute("SELECT id, commune, pays, titre, champs_modifies FROM biens").fetchall():
        if "commune" in (b["champs_modifies"] or "").split(","):
            continue
        a = conn.execute("SELECT texte_brut, url FROM annonces WHERE bien_id = ? ORDER BY id LIMIT 1",
                         (b["id"],)).fetchone()
        if not a:
            continue
        nom, pays = communes.trouver_commune(a["texte_brut"] or "")
        if not nom or nom == b["commune"] or (nom == "Luxembourg" and b["commune"]):
            continue
        titre = b["titre"] or ""
        if b["commune"] and titre.endswith(b["commune"]):
            titre = titre[: -len(b["commune"])] + nom
        conn.execute("UPDATE biens SET commune = ?, pays = ?, titre = ?, quartier = NULL, lat = NULL, lon = NULL, "
                     "trajet_voiture_min = NULL, trajet_voiture_source = NULL, date_maj = ? WHERE id = ?",
                     (nom, pays, titre, maintenant(), b["id"]))
        corriges += 1
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_communes_v2', 'true')")
    conn.commit()
    if corriges:
        journaliser(conn, f"Communes relues : {corriges} bien(s) corrigé(s) et relocalisé(s).")
    return corriges


def corriger_pays(conn):
    """Une seule fois : remet en France les biens dont l'annonce donne « Ville (57xxx) » mais classés ailleurs
    (« Rédange (57390) » prise pour Redange au Luxembourg, « proche Luxembourg »…). Ils seront relocalisés.
    Les biens dont la commune ou le pays a été corrigé à la main ne sont pas touchés."""
    if conn.execute("SELECT 1 FROM parametres WHERE cle = '_pays_v1'").fetchone():
        return 0
    from . import communes
    corriges = 0
    for b in conn.execute("SELECT id, commune, pays, titre, champs_modifies FROM biens").fetchall():
        if b["pays"] == "FR" and (b["commune"] or "").upper() != b["commune"]:
            continue  # déjà en France ; on ne reprend que les faux noms du type « AVEC TERRASSE »
        if {"commune", "pays"} & set((b["champs_modifies"] or "").split(",")):
            continue
        a = conn.execute("SELECT texte_brut FROM annonces WHERE bien_id = ? ORDER BY id LIMIT 1", (b["id"],)).fetchone()
        nom, cp = communes.commune_avec_code_postal(a["texte_brut"] if a else "")
        if not nom:
            continue
        titre = b["titre"] or ""
        if b["commune"] and titre.endswith(b["commune"]):
            titre = titre[: -len(b["commune"])] + nom
        conn.execute("UPDATE biens SET commune = ?, pays = 'FR', code_postal = ?, titre = ?, quartier = NULL, "
                     "lat = NULL, lon = NULL, distance_frontiere_km = NULL, trajet_voiture_min = NULL, "
                     "trajet_voiture_source = NULL, "
                     "trajet_tc_min = CASE WHEN trajet_tc_source = 'manuel' THEN trajet_tc_min END, "
                     "trajet_tc_source = CASE WHEN trajet_tc_source = 'manuel' THEN 'manuel' END, "
                     "date_maj = ? WHERE id = ?", (nom, cp, titre, maintenant(), b["id"]))
        corriges += 1
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_pays_v1', 'true')")
    conn.commit()
    if corriges:
        journaliser(conn, f"Pays corrigé : {corriges} bien(s) remis en France et relocalisé(s).")
    return corriges


def completer_quartiers(conn):
    """Quartier des biens de Luxembourg-ville qui n'en ont pas encore (calcul rapide, sans réseau)."""
    for b in conn.execute("SELECT id, commune, titre, description FROM biens WHERE quartier IS NULL").fetchall():
        if quartiers.est_luxembourg_ville(b["commune"]):
            textes = [r[0] for r in conn.execute("SELECT texte_brut FROM annonces WHERE bien_id = ?", (b["id"],))]
            q = quartiers.trouver(*textes, b["titre"], b["description"])
            if q:
                conn.execute("UPDATE biens SET quartier = ? WHERE id = ?", (q, b["id"]))
    conn.commit()


def recalculer_si_reglages_changes(conn, p):
    """Si un réglage a changé depuis le dernier calcul (ex. pondération du score), recalcule tous les biens.
    Sert aussi à la version en ligne, qui reçoit les nouveaux réglages par défaut avec le code."""
    signature = json.dumps({k: v for k, v in p.items() if not k.startswith("_")}, sort_keys=True)
    ancienne = conn.execute("SELECT valeur FROM parametres WHERE cle = '_signature_reglages'").fetchone()
    if ancienne and ancienne["valeur"] == signature:
        return False
    recalculer_tout(conn)
    conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_signature_reglages', ?)", (signature,))
    conn.commit()
    if ancienne:
        journaliser(conn, "Réglages modifiés : scores et critères recalculés pour tous les biens.")
    return True


def importer(demo_dossier=None):
    """Lance un import complet. Retourne un résumé texte."""
    if not _verrou_import.acquire(blocking=False):
        return "Un import est déjà en cours."
    try:
        with connecter() as conn:
            p = parametres.lire(conn)
            p = assurer_coordonnees_travail(conn, p)
            derniere = conn.execute("SELECT max(date_traitement) d FROM emails_traites "
                                    "WHERE origine != 'fichier'").fetchone()["d"]
            depuis = boite_mail.date_depart(derniere, p["import_jours_historique"])
            a_relire = _relire_alertes_immotop(conn)
            if a_relire:
                depuis = min(depuis, boite_mail.date_depart(a_relire, 0))
            # Une seule fois : relire les e-mails des 30 derniers jours pour récupérer les photos
            photos_a_completer = not conn.execute(
                "SELECT 1 FROM parametres WHERE cle = '_photos_v1'").fetchone()
            if photos_a_completer:
                depuis = min(depuis, boite_mail.date_depart(None, 30))

            # Une seule fois : relire les alertes Bien'ici, mal comprises avant
            if not demo_dossier and not conn.execute(
                    "SELECT 1 FROM parametres WHERE cle = '_bienici_v1'").fetchone():
                conn.execute("DELETE FROM emails_traites WHERE expediteur LIKE '%bienici%'")
                conn.execute("INSERT INTO parametres(cle, valeur) VALUES ('_bienici_v1', 'true')")
                depuis = min(depuis, boite_mail.date_depart(None, 7))

            messages = []
            if demo_dossier:
                messages += boite_mail.lire_dossier_local(demo_dossier)
            else:
                messages += boite_mail.lire_dossier_local()
                if boite_mail.graph_configure():
                    try:
                        messages += boite_mail.lire_graph(depuis)
                    except Exception as e:
                        journaliser(conn, f"Outlook : {e}", "erreur")
                if boite_mail.imap_configure():
                    try:
                        messages += boite_mail.lire_imap(depuis)
                    except Exception as e:
                        journaliser(conn, f"IMAP : {e}", "erreur")

            stats = traiter_messages(conn, messages, p, demo=bool(demo_dossier),
                                     photos_a_completer=photos_a_completer)
            if photos_a_completer and not demo_dossier and messages:
                conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES ('_photos_v1', 'true')")
                conn.commit()
            corriger_communes(conn)
            corriger_pays(conn)
            reperer_prefabriquees(conn)
            encheres.retirer_ventes_passees(conn)
            encheres.reparer_liens(conn)
            from . import controle
            controle.reparer(conn)

            # Enrichissement des biens incomplets (position / trajets manquants)
            a_enrichir = conn.execute(
                "SELECT id FROM biens WHERE lat IS NULL OR trajet_voiture_min IS NULL "
                "OR trajet_voiture_source = 'estimation' OR score IS NULL").fetchall()
            for row in a_enrichir:
                enrichir_bien(conn, row["id"], p)
            rattraper_transports(conn, p)
            completer_quartiers(conn)
            recalculer_si_reglages_changes(conn, p)

            resume = (f"Import terminé : {stats['emails']} e-mail(s) lu(s), {stats['nouveaux']} nouveau(x) "
                      f"bien(s), {stats['doublons']} doublon(s) regroupé(s), {stats['ignores']} e-mail(s) "
                      f"ignoré(s) (autres expéditeurs).")
            journaliser(conn, resume)
            return resume
    except Exception as e:
        with connecter() as conn:
            journaliser(conn, f"Erreur pendant l'import : {e}", "erreur")
        raise
    finally:
        _verrou_import.release()


def supprimer_demo():
    with connecter() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM biens WHERE demo = 1")]
        conn.execute("DELETE FROM annonces WHERE bien_id IN (SELECT id FROM biens WHERE demo = 1)")
        conn.execute("DELETE FROM biens WHERE demo = 1")
        conn.execute("DELETE FROM emails_traites WHERE message_id LIKE '%demo%'")
        conn.commit()
        journaliser(conn, f"{len(ids)} bien(s) de démonstration supprimé(s).")
