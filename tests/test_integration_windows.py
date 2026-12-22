"""Tests de l'intégration Windows : préférences, démarrage auto (dans une clé de
registre de test, jamais la vraie clé « Run »), géométrie et détection du dock."""
import json
import sys
import uuid

import pytest

from ui.integration_windows import (
    PREFERENCES_PAR_DEFAUT,
    charger_preferences,
    commande_demarrage,
    definir_demarrage_auto,
    enregistrer_preferences,
    geometrie_dock,
    lire_demarrage_auto,
    ordre_valide,
    reparer_demarrage_auto,
    souris_au_bord_gauche,
)


def test_preferences_absentes_donnent_les_valeurs_par_defaut(tmp_path):
    assert charger_preferences(tmp_path / "absent.json") == PREFERENCES_PAR_DEFAUT


def test_preferences_aller_retour(tmp_path):
    fichier = tmp_path / "preferences.json"
    enregistrer_preferences({"mode_dock": True}, fichier)
    assert charger_preferences(fichier)["mode_dock"] is True


def test_preferences_illisibles_ou_mal_typees_ignorees(tmp_path):
    fichier = tmp_path / "preferences.json"
    fichier.write_text("{pas du json", encoding="utf-8")
    assert charger_preferences(fichier) == PREFERENCES_PAR_DEFAUT
    fichier.write_text(json.dumps({"mode_dock": "oui", "inconnu": 1}), encoding="utf-8")
    assert charger_preferences(fichier) == PREFERENCES_PAR_DEFAUT


def test_ordre_menu_vide_donne_l_ordre_d_origine():
    assert ordre_valide([], ["a", "b", "c"]) == ["a", "b", "c"]


def test_ordre_menu_nettoie_inconnus_doublons_et_ajoute_les_manquants():
    assert ordre_valide(["c", "supprime", "c", 3, ["x"], "a"], ["a", "b", "c"]) == ["c", "a", "b"]


def test_commande_demarrage_entre_guillemets():
    assert commande_demarrage(r"C:\Mes outils\AideTek\AideTek.exe") == (
        r'"C:\Mes outils\AideTek\AideTek.exe" --demarrage'
    )


def test_souris_au_bord_gauche():
    # Écran principal de 1920x1040 commençant en (0, 0)
    assert souris_au_bord_gauche(0, 500, 0, 0, 1040)
    assert souris_au_bord_gauche(1, 500, 0, 0, 1040)
    assert not souris_au_bord_gauche(5, 500, 0, 0, 1040)
    assert not souris_au_bord_gauche(0, 1040, 0, 0, 1040)  # sous l'écran
    # Écran dont le bord gauche n'est pas à 0 (second écran)
    assert souris_au_bord_gauche(1920, 10, 1920, 0, 1080)


def test_geometrie_dock_carte_collee_au_bord():
    geo = geometrie_dock(gauche=0, haut=0, hauteur=1040, largeur_fenetre=600, marge_ombre=20)
    assert geo["x_visible"] == -20          # l'ombre déborde, la carte touche le bord
    assert geo["x_cache"] == -600           # entièrement hors de l'écran
    assert geo["y"] == -20 and geo["hauteur"] == 1080


@pytest.mark.skipif(sys.platform != "win32", reason="registre Windows uniquement")
def test_demarrage_auto_dans_une_cle_de_test():
    import winreg
    cle = rf"Software\AideTek_tests_{uuid.uuid4().hex}"
    try:
        assert lire_demarrage_auto(cle) is None
        assert definir_demarrage_auto(True, r"C:\A\AideTek.exe", cle)
        assert lire_demarrage_auto(cle) == r'"C:\A\AideTek.exe" --demarrage'
        # L'exe a changé d'emplacement : la valeur est remise à jour
        reparer_demarrage_auto(r"C:\B\AideTek.exe", cle)
        assert lire_demarrage_auto(cle) == r'"C:\B\AideTek.exe" --demarrage'
        assert definir_demarrage_auto(False, r"C:\B\AideTek.exe", cle)
        assert lire_demarrage_auto(cle) is None
        # Désactivée : la réparation ne la réactive surtout pas
        reparer_demarrage_auto(r"C:\C\AideTek.exe", cle)
        assert lire_demarrage_auto(cle) is None
    finally:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, cle)
        except OSError:
            pass
