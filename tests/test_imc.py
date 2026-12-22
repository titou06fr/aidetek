"""Tests de la catégorisation IMC (fonction pure, pas de dépendance à Qt à l'exécution)."""
from ui.imc_widget import IMCWidget


def test_insuffisance_ponderale():
    categorie, style, _ = IMCWidget._determiner_categorie(17.0)
    assert categorie == "Insuffisance pondérale"
    assert style == "info"


def test_poids_normal():
    categorie, style, _ = IMCWidget._determiner_categorie(22.0)
    assert categorie == "Poids normal"
    assert style == "succes"


def test_surpoids():
    categorie, style, _ = IMCWidget._determiner_categorie(27.0)
    assert categorie == "Surpoids"
    assert style == "attention"


def test_obesite_classe_1():
    categorie, style, _ = IMCWidget._determiner_categorie(32.0)
    assert categorie == "Obésité classe I"
    assert style == "alerte"


def test_obesite_classe_2():
    categorie, style, _ = IMCWidget._determiner_categorie(37.0)
    assert categorie == "Obésité classe II"
    assert style == "danger"


def test_obesite_classe_3():
    categorie, style, _ = IMCWidget._determiner_categorie(42.0)
    assert categorie == "Obésité classe III"
    assert style == "danger"


def test_bornes_exactes_basculent_vers_le_haut():
    # Les seuils sont des inégalités strictes (<) : la valeur pile sur le seuil
    # appartient donc à la catégorie supérieure.
    assert IMCWidget._determiner_categorie(18.5)[0] == "Poids normal"
    assert IMCWidget._determiner_categorie(25.0)[0] == "Surpoids"
    assert IMCWidget._determiner_categorie(30.0)[0] == "Obésité classe I"
    assert IMCWidget._determiner_categorie(35.0)[0] == "Obésité classe II"
    assert IMCWidget._determiner_categorie(40.0)[0] == "Obésité classe III"
