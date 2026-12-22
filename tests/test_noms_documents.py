"""Tests de l'aide-mémoire "Nom docs" (fonctions pures, pas de dépendance à Qt)."""
from datetime import date, datetime

from ui.noms_documents_widget import (
    DOCUMENTS,
    exemple_nom_fichier,
    modele_nom_fichier,
    nom_fichier,
    normaliser_nom_patient,
)


def test_modele_prefixe_simple_sans_espace():
    doc = {"prefixe": "ORD_", "a_annee": False, "motif": "nom"}
    assert modele_nom_fichier(doc) == "ORD_NOM PRENOM"


def test_modele_prefixe_avec_annee_garde_un_espace_avant_le_nom():
    doc = {"prefixe": "MUT_", "a_annee": True, "motif": "nom"}
    assert modele_nom_fichier(doc) == "MUT_AAAA NOM PRENOM"


def test_modele_motif_avec_date():
    doc = {"prefixe": "REL_", "a_annee": False, "motif": "nom_date"}
    assert modele_nom_fichier(doc) == "REL_NOM PRENOM JJ MM AAAA"


def test_exemple_sans_annee_colle_directement_au_prefixe():
    doc = {"prefixe": "ORD_", "a_annee": False, "motif": "nom"}
    assert exemple_nom_fichier(doc) == "ORD_DUPONT MARIE"


def test_exemple_avec_annee_reprend_l_annee_du_jour():
    doc = {"prefixe": "MUT_", "a_annee": True, "motif": "nom"}
    aujourdhui = datetime(2026, 9, 21)
    assert exemple_nom_fichier(doc, aujourdhui) == "MUT_2026 DUPONT MARIE"


def test_exemple_avec_date_reprend_le_jour_et_le_mois_du_jour():
    doc = {"prefixe": "REL_", "a_annee": False, "motif": "nom_date"}
    aujourdhui = datetime(2026, 3, 5)
    assert exemple_nom_fichier(doc, aujourdhui) == "REL_DUPONT MARIE 05 03 2026"


def test_nom_fichier_met_en_majuscules_et_nettoie_les_espaces():
    doc = {"prefixe": "ORD_", "a_annee": False, "motif": "nom"}
    assert nom_fichier(doc, "  dupont   marie ", date(2026, 12, 4)) == "ORD_DUPONT MARIE"


def test_nom_fichier_retire_les_caracteres_interdits_windows():
    doc = {"prefixe": "ORD_", "a_annee": False, "motif": "nom"}
    assert nom_fichier(doc, 'dupont: ma/rie?', date(2026, 12, 4)) == "ORD_DUPONT MARIE"


def test_nom_fichier_avec_annee_utilise_l_annee_de_la_date_choisie():
    doc = {"prefixe": "MUT_", "a_annee": True, "motif": "nom"}
    assert nom_fichier(doc, "martin louise", date(2025, 1, 15)) == "MUT_2025 MARTIN LOUISE"


def test_nom_fichier_avec_date_utilise_la_date_choisie():
    doc = {"prefixe": "REL_", "a_annee": False, "motif": "nom_date"}
    assert nom_fichier(doc, "Dupont Marie", date(2026, 3, 5)) == "REL_DUPONT MARIE 05 03 2026"


def test_normaliser_garde_les_accents():
    assert normaliser_nom_patient("lefèvre hélène") == "LEFÈVRE HÉLÈNE"


def test_liste_de_documents_bien_formee():
    for doc in DOCUMENTS:
        assert doc["prefixe"].endswith("_")
        assert doc["motif"] in ("nom", "nom_date")
        assert doc["type_document"]


def test_prefixes_tous_differents():
    prefixes = [doc["prefixe"] for doc in DOCUMENTS]
    assert len(prefixes) == len(set(prefixes))
