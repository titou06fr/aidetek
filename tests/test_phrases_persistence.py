"""Tests de la persistance des phrases types : écriture atomique, structure par
catégories, chargement des valeurs par défaut, migration depuis l'ancien format à
plat (avant les catégories) et depuis l'ancien emplacement (à côté de l'exe/du code)
vers %APPDATA%, récupération après corruption (fonctions module-level de
ui.phrases_widget, sans dépendance à Qt)."""
import json

from ui import phrases_widget as pw


def _isoler_emplacements(monkeypatch, tmp_path):
    """Isole les tests dans deux sous-dossiers de tmp_path (jamais le vrai %APPDATA%
    de la machine) : `nouveau` simule le dossier de données actuel, `ancien` simule
    l'emplacement pré-%APPDATA% (à côté de l'exe/du code) utilisé pour la migration."""
    nouveau = tmp_path / "nouveau"
    ancien = tmp_path / "ancien"
    nouveau.mkdir()
    ancien.mkdir()
    monkeypatch.setattr(pw, "_repertoire_donnees", lambda: nouveau)
    monkeypatch.setattr(pw, "_repertoire_application", lambda: ancien)
    return nouveau, ancien


def _cles(categories: list) -> list:
    return [c["cle"] for c in categories]


def test_sauvegarde_atomique_pas_de_fichier_temporaire_residuel(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    categories = [{"cle": "divers", "nom": "Divers", "phrases": [{"id": "a", "texte": "Le patient suit son traitement."}]}]
    pw._sauvegarder_toutes_les_categories(categories)

    fichier = pw._fichier_phrases()
    assert fichier.exists()
    assert not fichier.with_suffix(fichier.suffix + ".tmp").exists()
    assert json.loads(fichier.read_text(encoding="utf-8")) == categories


def test_chargement_categories_existantes_reconciliees(tmp_path, monkeypatch):
    """Un fichier valide mais ne listant qu'une partie des catégories (édition
    manuelle, ou version future avec moins de catégories) est complété avec les
    catégories manquantes plutôt que de faire échouer le chargement."""
    _isoler_emplacements(monkeypatch, tmp_path)
    categories = [{"cle": "divers", "nom": "Divers", "phrases": [{"id": "a", "texte": "Une phrase personnalisée."}]}]
    pw._sauvegarder_toutes_les_categories(categories)

    resultat = pw._charger_toutes_les_categories()
    assert _cles(resultat) == [cle for cle, _nom in pw.CATEGORIES]
    par_cle = {c["cle"]: c for c in resultat}
    assert par_cle["divers"]["phrases"] == [{"id": "a", "texte": "Une phrase personnalisée."}]
    assert par_cle["intro"]["phrases"] == []


def test_migration_depuis_ancien_format_a_plat(tmp_path, monkeypatch):
    """phrases.json au nouvel emplacement mais encore dans l'ancien format (liste
    plate de {id, texte}, avant les catégories) : les phrases existantes doivent finir
    dans "Divers", les autres catégories démarrant avec les phrases d'exemple
    fourni ; le résultat doit être immédiatement réécrit dans la nouvelle structure."""
    nouveau, _ancien = _isoler_emplacements(monkeypatch, tmp_path)
    anciennes_phrases = [{"id": "a", "texte": "Une phrase personnalisée."}]
    (nouveau / "phrases.json").write_text(json.dumps(anciennes_phrases), encoding="utf-8")

    resultat = pw._charger_toutes_les_categories()
    par_cle = {c["cle"]: c for c in resultat}
    assert par_cle["divers"]["phrases"] == anciennes_phrases
    assert par_cle["intro"]["phrases"]  # peuplée avec les valeurs par défaut
    assert [t["texte"] for t in par_cle["intro"]["phrases"]] == pw.PHRASES_PAR_DEFAUT_CATEGORIES["intro"]

    # La migration doit être effective immédiatement, sans attendre une modification.
    relu = json.loads((nouveau / "phrases.json").read_text(encoding="utf-8"))
    assert _est_forme_categories_test(relu)


def _est_forme_categories_test(donnees) -> bool:
    return isinstance(donnees, list) and all("cle" in item and "phrases" in item for item in donnees)


def test_migration_depuis_ancien_emplacement(tmp_path, monkeypatch):
    """phrases.json existe seulement à l'ancien emplacement (avant %APPDATA%), dans
    l'ancien format à plat : ses données doivent être reprises (dans "Divers") ET
    immédiatement réécrites, au nouvel emplacement, dans la nouvelle structure."""
    nouveau, ancien = _isoler_emplacements(monkeypatch, tmp_path)
    anciennes_phrases = [{"id": "a", "texte": "Une phrase personnalisée."}]
    (ancien / "phrases.json").write_text(json.dumps(anciennes_phrases), encoding="utf-8")

    resultat = pw._charger_toutes_les_categories()
    par_cle = {c["cle"]: c for c in resultat}
    assert par_cle["divers"]["phrases"] == anciennes_phrases

    relu = json.loads((nouveau / "phrases.json").read_text(encoding="utf-8"))
    assert _est_forme_categories_test(relu)


def test_aucun_fichier_retourne_les_categories_par_defaut(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    resultat = pw._charger_toutes_les_categories()

    assert _cles(resultat) == [cle for cle, _nom in pw.CATEGORIES]
    par_cle = {c["cle"]: c for c in resultat}
    # "Divers" conserve les 3 phrases d'origine de l'application, en plus de celles du
    # modèle, pour ne rien perdre lors d'une toute première installation.
    textes_divers = [p["texte"] for p in par_cle["divers"]["phrases"]]
    for texte in pw.PHRASES_PAR_DEFAUT:
        assert texte in textes_divers
    assert [p["texte"] for p in par_cle["intro"]["phrases"]] == pw.PHRASES_PAR_DEFAUT_CATEGORIES["intro"]


def test_categorie_vide_est_une_valeur_valide(tmp_path, monkeypatch):
    """Une catégorie sans phrase (toutes supprimées) est un état valide et ne doit
    jamais ressusciter les phrases par défaut de cette catégorie."""
    _isoler_emplacements(monkeypatch, tmp_path)
    categories = [{"cle": cle, "nom": nom, "phrases": []} for cle, nom in pw.CATEGORIES]
    pw._sauvegarder_toutes_les_categories(categories)

    resultat = pw._charger_toutes_les_categories()
    assert all(c["phrases"] == [] for c in resultat)


def test_ancien_format_liste_vide_traite_comme_migration(tmp_path, monkeypatch):
    """Une liste vide au nouvel emplacement (résultat d'une suppression complète sous
    l'ancienne version, avant les catégories) doit être traitée comme un ancien format
    à migrer, pas comme des catégories déjà réconciliées : les 5 autres catégories
    doivent être peuplées avec les valeurs par défaut."""
    nouveau, _ancien = _isoler_emplacements(monkeypatch, tmp_path)
    (nouveau / "phrases.json").write_text("[]", encoding="utf-8")

    resultat = pw._charger_toutes_les_categories()
    par_cle = {c["cle"]: c for c in resultat}
    assert par_cle["divers"]["phrases"] == []
    assert par_cle["intro"]["phrases"]


def test_fichier_corrompu_sauvegarde_avant_ecrasement(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    fichier = pw._fichier_phrases()
    fichier.write_text("{ceci n'est pas du json valide", encoding="utf-8")

    resultat = pw._charger_toutes_les_categories()

    fichiers_secours = list(fichier.parent.glob("phrases_corrompu_*.json"))
    assert len(fichiers_secours) == 1
    assert _cles(resultat) == [cle for cle, _nom in pw.CATEGORIES]


def test_fichier_json_de_forme_inattendue_traite_comme_corrompu(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    fichier = pw._fichier_phrases()
    fichier.write_text("{}", encoding="utf-8")  # JSON valide mais ni liste de catégories, ni liste à plat

    resultat = pw._charger_toutes_les_categories()

    assert list(fichier.parent.glob("phrases_corrompu_*.json"))
    assert _cles(resultat) == [cle for cle, _nom in pw.CATEGORIES]


def test_espace_reserve_est_detecte_dans_le_texte():
    noms = pw.MOTIF_ESPACE_RESERVE.findall("Relevé d'observance à {pression} cmH2O, AI {ai_min}-{ai_max}.")
    assert noms == ["pression", "ai_min", "ai_max"]
