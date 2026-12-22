"""Tests du chiffrement du Coffre-fort (fonctions pures, pas de dépendance à Qt)."""
import base64

import pytest

from ui.coffre_widget import (
    SCRYPT_N,
    SCRYPT_N_HERITE,
    SCRYPT_P_HERITE,
    SCRYPT_R_HERITE,
    MotDePasseIncorrect,
    changer_mot_de_passe,
    chiffrer_entrees,
    creer_coffre,
    deriver_cle,
    deverrouiller,
)


def test_creation_puis_deverrouillage_avec_bon_mot_de_passe():
    cle, contenu_fichier = creer_coffre("motdepasse123")
    cle_relue, entrees, n, r, p = deverrouiller("motdepasse123", contenu_fichier)
    assert entrees == []
    assert cle_relue == cle
    assert (n, r, p) == (contenu_fichier["n"], contenu_fichier["r"], contenu_fichier["p"])


def test_deverrouillage_avec_mauvais_mot_de_passe_leve_une_erreur():
    _, contenu_fichier = creer_coffre("motdepasse123")
    with pytest.raises(MotDePasseIncorrect):
        deverrouiller("autre_mot_de_passe", contenu_fichier)


def test_entrees_chiffrees_puis_dechiffrees_sont_identiques():
    cle, contenu_fichier = creer_coffre("motdepasse123")
    sel = base64.b64decode(contenu_fichier["sel"])
    entrees = [{"id": "1", "titre": "Wifi box", "contenu": "s3cr3t!"}]
    contenu_fichier_maj = chiffrer_entrees(cle, sel, entrees, contenu_fichier["n"], contenu_fichier["r"], contenu_fichier["p"])

    _, entrees_relues, _, _, _ = deverrouiller("motdepasse123", contenu_fichier_maj)
    assert entrees_relues == entrees


def test_fichier_altere_leve_une_erreur_plutot_que_de_renvoyer_du_texte_corrompu():
    cle, contenu_fichier = creer_coffre("motdepasse123")
    donnees = bytearray(base64.b64decode(contenu_fichier["donnees"]))
    donnees[-1] ^= 0xFF  # altère le dernier octet du texte chiffré/tag d'authentification
    contenu_fichier["donnees"] = base64.b64encode(bytes(donnees)).decode("ascii")

    with pytest.raises(MotDePasseIncorrect):
        deverrouiller("motdepasse123", contenu_fichier)


def test_deux_coffres_ont_des_sels_differents():
    _, contenu_fichier_1 = creer_coffre("motdepasse123")
    _, contenu_fichier_2 = creer_coffre("motdepasse123")
    assert contenu_fichier_1["sel"] != contenu_fichier_2["sel"]


def test_changement_de_mot_de_passe_conserve_les_entrees():
    cle, contenu_fichier = creer_coffre("ancien_mdp")
    sel = base64.b64decode(contenu_fichier["sel"])
    entrees = [{"id": "1", "titre": "Wifi box", "contenu": "s3cr3t!"}]
    contenu_fichier = chiffrer_entrees(cle, sel, entrees, contenu_fichier["n"], contenu_fichier["r"], contenu_fichier["p"])

    nouvelle_cle, nouveau_sel, nouveau_contenu_fichier = changer_mot_de_passe(
        "ancien_mdp", "nouveau_mdp", contenu_fichier
    )
    assert nouvelle_cle != cle
    assert nouveau_sel != sel

    _, entrees_relues, _, _, _ = deverrouiller("nouveau_mdp", nouveau_contenu_fichier)
    assert entrees_relues == entrees


def test_changement_de_mot_de_passe_refuse_un_mauvais_ancien_mot_de_passe():
    _, contenu_fichier = creer_coffre("ancien_mdp")
    with pytest.raises(MotDePasseIncorrect):
        changer_mot_de_passe("mauvais_mdp", "nouveau_mdp", contenu_fichier)


def test_ancien_mot_de_passe_ne_fonctionne_plus_apres_changement():
    cle, contenu_fichier = creer_coffre("ancien_mdp")
    _, _, nouveau_contenu_fichier = changer_mot_de_passe("ancien_mdp", "nouveau_mdp", contenu_fichier)
    with pytest.raises(MotDePasseIncorrect):
        deverrouiller("ancien_mdp", nouveau_contenu_fichier)


def test_coffre_sans_parametres_scrypt_explicites_reste_dechiffrable():
    """Simule un coffre.json créé avant l'introduction des champs n/r/p (durcissement
    du 2026-09-21) : il doit rester lisible grâce au repli sur les anciens paramètres,
    pour ne pas rendre illisibles les coffres déjà créés par des utilisateurs."""
    sel = b"0" * 16
    cle_heritee = deriver_cle("motdepasse123", sel, SCRYPT_N_HERITE, SCRYPT_R_HERITE, SCRYPT_P_HERITE)
    contenu_fichier = chiffrer_entrees(cle_heritee, sel, [{"id": "1", "titre": "x", "contenu": "y"}])
    del contenu_fichier["n"], contenu_fichier["r"], contenu_fichier["p"]  # simule l'ancien format

    cle_relue, entrees, n, r, p = deverrouiller("motdepasse123", contenu_fichier)
    assert cle_relue == cle_heritee
    assert (n, r, p) == (SCRYPT_N_HERITE, SCRYPT_R_HERITE, SCRYPT_P_HERITE)
    assert entrees == [{"id": "1", "titre": "x", "contenu": "y"}]


def test_changement_de_mot_de_passe_met_a_niveau_les_parametres_scrypt():
    """Un coffre créé avec les anciens paramètres (repli) doit basculer sur les
    paramètres actuels (renforcés) dès qu'on change le mot de passe."""
    sel = b"1" * 16
    cle_heritee = deriver_cle("ancien_mdp", sel, SCRYPT_N_HERITE, SCRYPT_R_HERITE, SCRYPT_P_HERITE)
    contenu_fichier = chiffrer_entrees(cle_heritee, sel, [])
    del contenu_fichier["n"], contenu_fichier["r"], contenu_fichier["p"]

    _, _, nouveau_contenu_fichier = changer_mot_de_passe("ancien_mdp", "nouveau_mdp", contenu_fichier)
    assert nouveau_contenu_fichier["n"] == SCRYPT_N
