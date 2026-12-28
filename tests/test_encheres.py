"""Tests des ventes aux enchères et du dossier Gmail « Alertes immo »."""
import json
import os
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from immo import boite_mail, db, encheres, extraction, importeur, parametres, score  # noqa: E402

P = dict(parametres.DEFAUTS)
DEMAIN = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")


@pytest.fixture
def conn(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "CHEMIN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(db, "DOSSIER_DATA", str(tmp_path))
    monkeypatch.setenv("IMAP_USER", "moi@example.com")
    monkeypatch.setattr(importeur.geo, "geolocaliser", lambda *a: (None, None, None))
    db.initialiser()
    c = db.connecter()
    yield c
    c.close()


def vente(**k):
    v = dict(source="Licitor", id="1", url="https://www.licitor.com/annonce/1.html", titre="Maison", commune="Réhon",
             pays="FR", type_bien="maison", surface=99, prix=50000, vente_date=DEMAIN + " 09:00")
    return {**v, **k}


def envoyer(conn, *ventes):
    texte = "Lot\r\n" + json.dumps({"encheres": list(ventes)}, ensure_ascii=False)
    return importeur.importer_lot_encheres(conn, texte, P)


def test_texte_licitor():
    t = ("Une maison de 99,29 m² à Réhon, trois chambres. Mise à prix : 50 000 €. Consignation : 5 000 €. Occupée. "
         "Annonce publiée le 24 décembre 2026. Visite sur place jeudi 21 janvier 2027 à 14h. "
         "Vente aux enchères publiques mercredi 3 février 2027 à 9h")
    a = extraction.analyser_texte(t, source="Licitor")
    assert a["enchere"] == 1 and a["prix"] == 50000 and a["consignation"] == 5000 and a["occupation"] == "occupé"
    assert a["vente_date"] == "2027-02-03 09:00" and a["visite"] == "2027-01-21 14:00"


def test_annonce_normale_n_est_pas_une_enchere():
    assert "enchere" not in extraction.analyser_texte("Maison 120 m² à Longwy, 3 chambres, 250 000 €, libre")


def test_liens_reconnus():
    u = "https://www.licitor.com/annonce/11/10/38/vente-aux-encheres/une-maison/rehon/meurthe-et-moselle/111038.html"
    assert extraction.identifier_annonce(u) == ("Licitor", "111038")
    u = "https://encheres-publiques.com/fr/encheres/immobilier/maisons/hussigny-godbrange-54/maison_134523"
    assert extraction.identifier_annonce(u) == ("Enchères publiques", "134523")
    assert extraction.identifier_annonce("https://www.krieger-avocats.lu/encheres/detail/1321/1") == ("Krieger", "1321")


def test_doublon_et_desaccord(conn):
    assert envoyer(conn, vente(adresse="82 rue de Longwy")) == (1, 1)
    assert envoyer(conn, vente(source="Avoventes", id="9", prix=60000, adresse="82, rue de Longwy")) == (0, 1)
    b = conn.execute("SELECT * FROM biens").fetchall()
    assert len(b) == 1 and b[0]["prix"] == 50000 and "60 000 € selon Avoventes" in b[0]["ecart_sources"]


def test_meme_source_met_a_jour_et_vente_passee(conn):
    envoyer(conn, vente())
    envoyer(conn, vente(prix=40000))
    assert conn.execute("SELECT prix FROM biens").fetchone()[0] == 40000
    conn.execute("UPDATE biens SET vente_date = '2026-01-05 09:00'")
    assert encheres.retirer_ventes_passees(conn) == 1
    envoyer(conn, vente())  # vente reportée : elle revient
    assert conn.execute("SELECT statut FROM biens").fetchone()[0] == "nouveau"


def test_enchere_separee_des_annonces_normales(conn):
    envoyer(conn, vente())
    a = {"source": "atHome", "id_externe": "5", "url": "u", "commune": "Réhon", "prix": 50000.0, "surface": 99.0,
         "type_bien": "maison"}
    assert importeur.enregistrer_annonce(conn, a, {"id": "x"}) == "nouveau"


def test_points_prix_neutres():
    b = {"prix": 50000, "enchere": 1}
    assert dict((x[0], x[1]) for x in score.calculer_score(b, P)[1])["Prix"] == P["poids_prix"] / 2


def test_lot_seulement_depuis_soi(conn):
    m = {"subject": "#encheres", "from": "Autre <x@y.fr>"}
    assert not importeur.est_lot_encheres(m)
    assert importeur.est_lot_encheres(dict(m, **{"from": "moi@example.com"}))


@pytest.mark.parametrize("existe", [True, False])
def test_lecture_dossier_alertes(monkeypatch, existe):
    class Faux:
        def __init__(self, h): self.d = None
        def login(self, *a): pass
        def logout(self): pass
        def select(self, d, readonly):
            assert readonly
            self.d = d
            return ("OK" if d == '"INBOX"' or existe else "NO"), None
        def search(self, *a): return "OK", [b"1"]
        def fetch(self, n, q): return "OK", [(b"", f"Subject: {self.d}\r\n\r\nx".encode())]
    monkeypatch.setattr(boite_mail.imaplib, "IMAP4_SSL", Faux)
    monkeypatch.delenv("IMAP_FOLDER", raising=False)
    assert len(boite_mail.lire_imap(datetime.now())) == (2 if existe else 1)


def test_lien_google_remis_en_direct():
    direct = "https://www.republicain-lorrain.fr/Annonce/A-%28B%29.html"
    google = "https://www.google.com/url?q=https://www.republicain-lorrain.fr/Annonce/A-%2528B%2529.html&source=gmail&ust=1&sa=E"
    assert encheres.lien_direct(google) == direct
    assert encheres.lien_direct(direct) == direct
    lot = encheres.lire_lot('{"encheres":[{"source":"Le Républicain Lorrain","id":"LRL-1","url":"' + google + '"}]}')
    assert lot[0]["url"] == direct


def test_nancy_acceptee_seulement_aux_encheres():
    p = dict(parametres.DEFAUTS)
    b = {"pays": "FR", "commune": "Nancy", "prix": 80000, "type_bien": "appartement", "surface": 70, "enchere": 1,
         "distance_frontiere_km": 80, "trajet_voiture_min": 95}
    assert score.verifier_criteres(b, p) == []
    assert len(score.verifier_criteres({**b, "enchere": 0}, p)) == 2
    assert len(score.verifier_criteres({**b, "commune": "Metz"}, p)) == 2
    assert score.verifier_criteres({**b, "surface": 30}, p) != []


def test_allemagne_seulement_aux_encheres():
    p = dict(parametres.DEFAUTS)
    b = {"pays": "DE", "commune": "Perl", "prix": 200000, "type_bien": "maison", "enchere": 1,
         "distance_frontiere_km": 3, "trajet_voiture_min": 35, "frais_enchere_pct": None, "code_postal": "66706"}
    assert score.verifier_criteres(b, p) == []
    assert score.verifier_criteres({**b, "enchere": 0}, p) == ["pays DE non recherché"]
    assert score.verifier_criteres({**b, "distance_frontiere_km": 60, "trajet_voiture_min": 80}, p) != []
    assert encheres.libelle_prix(b) == "valeur estimée"
    assert encheres.libelle_prix({"pays": "FR"}) == "mise à prix"
    assert [v for _, v, _ in encheres.simulation(b, p)] == [100000, 140000, 200000]


def test_positions_des_communes_allemandes():
    from immo import communes_de, geo
    for nom, cp, maxi in (("Ralingen", "54310", 5), ("Trier", "54290", 16), ("Perl", "66706", 5), ("Konz", "54329", 10),
                          ("Körperich", "54675", 8), ("Mettlach", "66693", 20)):
        pos = communes_de.position(nom, cp)
        assert pos and geo.distance_frontiere_km(*pos) <= maxi, (nom, pos)
    assert communes_de.position("Berlin", "10115") is None
