"""Tests du calcul d'observance (fonctions pures, pas de dépendance à Qt à l'exécution)."""
from datetime import date

import pytest

from ui.compteur_widget import ErreurValidation, valider_et_calculer_observance, valeurs_pour_phrases
from ui.phrases_widget import PHRASE_COMPTEUR_PAR_DEFAUT, espaces_reserves, phrase_utilise_valeurs


def _valeurs_exemple():
    resultats = valider_et_calculer_observance(1000.0, 1186.0, 30, 0)
    return valeurs_pour_phrases(resultats, 30, date(2026, 11, 4), date(2026, 12, 4))


def test_valeurs_pour_phrases_format_francais():
    valeurs = _valeurs_exemple()
    assert valeurs == {
        "heures_jour": "6,2",
        "heures_totales": "186,0",
        "jours": "30",
        "jours_calendaires": "30",
        "date1": "04/11/2026",
        "date2": "04/12/2026",
    }


def test_phrase_compteur_par_defaut_n_utilise_que_des_valeurs_envoyees():
    valeurs = _valeurs_exemple()
    noms = espaces_reserves(PHRASE_COMPTEUR_PAR_DEFAUT)
    assert noms and set(noms) <= set(valeurs)


def test_phrase_utilise_valeurs():
    valeurs = _valeurs_exemple()
    assert phrase_utilise_valeurs("Utilisation de {heures_jour} h/jour.", valeurs)
    assert not phrase_utilise_valeurs("Relevé à {pression} cmH2O.", valeurs)
    assert not phrase_utilise_valeurs("Bonne compliance au traitement.", valeurs)


def test_calcul_nominal():
    resultats = valider_et_calculer_observance(
        compteur1=1000.0, compteur2=1240.0,
        jours_calendaires=30, jours_hospitalisation=0,
    )
    assert resultats["heures_totales"] == 240.0
    assert resultats["jours_effectifs"] == 30
    assert resultats["heures_par_jour_reelles"] == pytest.approx(8.0)


def test_avec_hospitalisation():
    resultats = valider_et_calculer_observance(
        compteur1=1000.0, compteur2=1240.0,
        jours_calendaires=30, jours_hospitalisation=5,
    )
    assert resultats["jours_effectifs"] == 25
    assert resultats["heures_par_jour_reelles"] == pytest.approx(240.0 / 25)


def test_hospitalisation_totale_donne_zero_heure_par_jour():
    resultats = valider_et_calculer_observance(100.0, 200.0, 10, 10)
    assert resultats["jours_effectifs"] == 0
    assert resultats["heures_par_jour_reelles"] == 0.0


def test_valeurs_negatives_rejetees():
    with pytest.raises(ErreurValidation):
        valider_et_calculer_observance(-1.0, 100.0, 10, 0)


def test_compteur2_inferieur_rejete():
    with pytest.raises(ErreurValidation):
        valider_et_calculer_observance(500.0, 400.0, 10, 0)


def test_dates_incoherentes_rejetees():
    with pytest.raises(ErreurValidation):
        valider_et_calculer_observance(100.0, 200.0, 0, 0)


def test_hospitalisation_superieure_aux_jours_rejetee():
    with pytest.raises(ErreurValidation):
        valider_et_calculer_observance(100.0, 200.0, 10, 15)
