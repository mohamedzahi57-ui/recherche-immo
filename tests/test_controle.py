"""Tests du contrôle automatique (réparations, blocage) et de la lecture des communes."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from immo import controle, db, extraction, geo, importeur, localites  # noqa: E402

BIENICI = """<p>Bonne nouvelle</p><a href="https://link.bienici.com/lnk/x/9">Maison 5 pièces 80 m²</a>
<a href="https://link.bienici.com/lnk/x/10">54190 Villerupt</a><b>170 000 €</b> Exclusivité Voir l’annonce &gt;
<i>RÉFÉRENCE : 2144051</i> <a href="https://link.bienici.com/lnk/x/19">Appartement 4 pièces 89 m²</a> 57100 Thionville
215 000 € Voir l’annonce &gt; RÉFÉRENCE : Rol-UU"""


@pytest.fixture
def conn(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "CHEMIN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(db, "DOSSIER_DATA", str(tmp_path))
    monkeypatch.setattr(geo, "geolocaliser", lambda *a: (None, None, None))
    monkeypatch.setattr(geo, "trajet_voiture", lambda *a: (30, "OpenRouteService"))
    monkeypatch.setattr(geo, "trajet_transports", lambda *a: (40, "test"))
    db.initialiser()
    c = db.connecter()
    yield c
    c.close()


def bien(conn, texte="texte de l'annonce assez long", source="atHome", **k):
    k = {"titre": "Bien", "statut": "nouveau", "type_bien": "maison", **k}
    i = conn.execute(f"INSERT INTO biens({', '.join(k)}) VALUES ({', '.join('?' * len(k))})", tuple(k.values())).lastrowid
    conn.execute("INSERT INTO annonces(bien_id, source, url, id_externe, texte_brut) VALUES (?,?,?,?,?)",
                 (i, source, "https://x.lu", f"e{i}", texte))
    return i


def lire(conn, i):
    return conn.execute("SELECT * FROM biens WHERE id = ?", (i,)).fetchone()


@pytest.mark.parametrize("texte, commune, pays", [
    ("50 000 € Terrain constructible Tournai", "Tournai", None),
    ("157 000 € Appartement - 1 chambre Metz", "Metz", "FR"),
    ("29 900 € Terrain constructible - 1 pièce Damvillers", "Damvillers", "FR"),
    ("Prix négociable Vente appartement · Hagondange (57300) 194.000 € 3 pièces · 80 m² Voir l'annonce", "Hagondange", "FR"),
    ("€ 225 000 Studio Lampertskaul 13, Drinklange, Troisviergesmessage", "Troisvierges", "LU"),
    ("€ 498 000 Maison individuelle 12 Hueschterterstrooss, Roodt, Ell", "Ell", "LU"),
    ("Maison de plain-pied à vendre - Thil - 359 000 € - 5 pièces", "Thil", "FR"),
    ("Appartement 1141 m²1382 500 €", None, None),
])
def test_commune_lue(texte, commune, pays):
    nom, _, p = localites.lire_commune(texte)
    assert (nom, p) == (commune, pays)


@pytest.mark.parametrize("nom, cp, pays, attendu, maxi", [
    ("Thil", "", "FR", "FR", 6), ("Gilsdorf", "", "DE", "LU", 0), ("Ralingen", "54310", "DE", "DE", 5),
    ("Trier", "54290", "DE", "DE", 16), ("Perl", "66706", "DE", "DE", 5), ("Bech", "", "LU", "LU", 0),
    ("Walsdorf", "", "DE", "LU", 0), ("Dillingen", "", "DE", "DE", 32), ("Perl-Nennig", "", "", "DE", 5)])
def test_localite_la_plus_proche(nom, cp, pays, attendu, maxi):
    loc = localites.chercher(nom, cp, pays)
    assert loc["pays"] == attendu and geo.distance_frontiere_km(loc["lat"], loc["lon"]) <= maxi


def test_localite_inconnue_ou_ailleurs():
    assert localites.chercher("Tournai") is None
    assert localites.chercher("Thil", "10200", "FR") is None


def test_alerte_bienici():
    r = extraction.extraire_annonces({"html": BIENICI, "text": "[https://www.bienici.com/annonce/iad-france-2144051?signedRecipient=secret]"})
    assert [(a["commune"], a["code_postal"], a["prix"], a["surface"], a["type_bien"]) for a in r] == [
        ("Villerupt", "54190", 170000, 80, "maison"), ("Thionville", "57100", 215000, 89, "appartement")]
    assert r[0]["url"] == "https://www.bienici.com/annonce/iad-france-2144051"
    assert r[0]["id_externe"] == "iad-france-2144051"


def test_reparations(conn):
    vide = bien(conn, "[", "Bien'ici")
    sans = bien(conn, "157 000 € Appartement - 1 chambre Metz", prix=157000)
    faux = bien(conn, "… Hagondange (57300) 194.000 € · 80 m² Voir l'annonce".replace("…", "·"), "PAP",
                commune="Voir l'annonce", prix=194000, surface=80, titre="Appartement – 80 m² – Voir l'annonce")
    homonyme = bien(conn, commune="Gilsdorf", pays="DE", lat=50.4, lon=6.6, trajet_voiture_min=145, prix=300000)
    redange = bien(conn, commune="Redange", pays="LU", lat=49.7646, lon=5.8906, prix=320000)
    main = bien(conn, commune="Gilsdorf", pays="DE", lat=50.4, lon=6.6, champs_modifies="commune", prix=310000)
    absurde = bien(conn, commune="Esch-sur-Alzette", pays="LU", type_bien="appartement", surface=2858, prix=387077)
    d1 = bien(conn, commune="Longwy", pays="FR", prix=190000, surface=72, chambres=2)
    d2 = bien(conn, commune="Longwy", pays="FR", prix=190000, surface=72, chambres=2, terrasse=1)
    autre = bien(conn, commune="Longwy", pays="FR", prix=190000, surface=72, chambres=3)
    controle.reparer(conn)
    assert lire(conn, vide) is None
    assert lire(conn, sans)["commune"] == "Metz" and lire(conn, sans)["lat"]
    assert lire(conn, faux)["commune"] == "Hagondange" and lire(conn, faux)["titre"] == "Appartement – 80 m² – Hagondange"
    assert lire(conn, homonyme)["pays"] == "LU" and lire(conn, homonyme)["trajet_voiture_min"] is None
    assert lire(conn, main)["lat"] == 50.4
    assert (lire(conn, redange)["pays"], lire(conn, redange)["lat"]) == ("LU", 49.7646)
    assert lire(conn, absurde)["surface"] is None
    assert lire(conn, d2) is None and lire(conn, d1)["terrasse"] == 1 and lire(conn, autre)
    assert conn.execute("SELECT count(*) FROM annonces WHERE bien_id = ?", (d1,)).fetchone()[0] == 2
    rapport, grave = controle.verifier(conn)
    assert not grave and rapport["corrigees"]["doublons_regroupes"] == 1
    assert controle.resume(conn)
    rapport, _ = controle.verifier(conn)  # deuxième passage : plus rien à corriger
    assert rapport["corrigees"] == {}


def test_liste_videe_d_un_coup_bloque_la_publication(conn):
    for i in range(60):
        bien(conn, commune="Longwy", pays="FR", prix=100000 + i * 1000, surface=70)
    assert not controle.verifier(conn)[1]
    conn.execute("UPDATE biens SET statut = 'retiré' WHERE id > 10")
    rapport, grave = controle.verifier(conn)
    assert grave and rapport["etat"] == "BLOQUE"
    assert controle._lire(conn, "_controle")["biens_visibles"] == 60  # la référence saine est gardée


def test_une_reparation_en_panne_n_arrete_pas_les_autres(conn, monkeypatch):
    def panne(_):
        raise RuntimeError("x")
    monkeypatch.setattr(controle, "REPARATIONS", (("panne", panne), ("communes_retrouvees", controle._communes_manquantes)))
    i = bien(conn, "157 000 € Appartement - 1 chambre Metz", prix=157000)
    controle.reparer(conn)
    assert lire(conn, i)["commune"] == "Metz"
    assert controle._restantes(conn)["erreurs_24h"] == 1
