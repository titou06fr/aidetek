"""Tests des règles de grammaire/typographie (fonction pure analyser_grammaire)."""
from ui.notes_widget import analyser_grammaire


def _descriptions(texte):
    return [d for _, _, _, d in analyser_grammaire(texte)]


def test_mot_repete():
    assert any("Mot répété" in d for d in _descriptions("Le le chat dort."))


def test_espaces_multiples():
    assert any(d == "Espaces multiples" for d in _descriptions("Un  espace en trop."))


def test_espace_avant_ponctuation():
    assert any("Espace superflu" in d for d in _descriptions("Bonjour , ici."))


def test_ponctuation_repetee():
    assert any("répétée" in d for d in _descriptions("Vraiment,, incroyable."))


def test_espace_manquante_apres_ponctuation():
    assert any("Espace manquant" in d for d in _descriptions("Bonjour,comment allez-vous ?"))


def test_majuscule_manquante():
    assert any("Majuscule" in d for d in _descriptions("Fin de phrase. debut sans majuscule."))


def test_abreviation_courte_non_flaguee():
    # "M." est une abréviation d'une seule lettre : ne doit pas déclencher la règle
    # de majuscule manquante (heuristique anti-faux-positif).
    assert not any("Majuscule" in d for d in _descriptions("M. Dupont est arrivé."))


def test_decimale_non_flaguee():
    assert _descriptions("Le prix est de 3,14 euros.") == []


def test_heure_non_flaguee():
    assert not any("Espace manquant" in d for d in _descriptions("Rendez-vous à 14:37 précises."))


def test_ellipse_non_flaguee_comme_repetition():
    assert not any("répétée" in d for d in _descriptions("Attendons... la suite."))


def test_texte_correct_ne_declenche_rien():
    assert analyser_grammaire("Tout va bien aujourd'hui.") == []


def test_corrections_retournees_sont_utilisables():
    problemes = analyser_grammaire("Un  espace en trop.")
    debut, fin, correction, _description = problemes[0]
    texte = "Un  espace en trop."
    resultat = texte[:debut] + correction + texte[fin:]
    assert resultat == "Un espace en trop."
