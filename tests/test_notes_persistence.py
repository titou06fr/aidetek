"""Tests de la persistance des notes : écriture atomique, migration (depuis l'ancien
notes.txt et depuis l'ancien emplacement à côté de l'exe/du code vers %APPDATA%),
récupération après corruption (fonctions module-level de ui.notes_widget, sans
dépendance à Qt)."""
import json

from ui import notes_widget as nw


def _isoler_emplacements(monkeypatch, tmp_path):
    """Isole les tests dans deux sous-dossiers de tmp_path (jamais le vrai %APPDATA%
    de la machine) : `nouveau` simule le dossier de données actuel, `ancien` simule
    l'emplacement pré-%APPDATA% (à côté de l'exe/du code) utilisé pour la migration."""
    nouveau = tmp_path / "nouveau"
    ancien = tmp_path / "ancien"
    nouveau.mkdir()
    ancien.mkdir()
    monkeypatch.setattr(nw, "_repertoire_donnees", lambda: nouveau)
    monkeypatch.setattr(nw, "_repertoire_application", lambda: ancien)
    return nouveau, ancien


def test_sauvegarde_atomique_pas_de_fichier_temporaire_residuel(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    notes = [{"id": "a", "titre": "Note A", "contenu": "bonjour"}]
    nw._sauvegarder_toutes_les_notes(notes)

    fichier = nw._fichier_notes()
    assert fichier.exists()
    assert not fichier.with_suffix(fichier.suffix + ".tmp").exists()
    assert json.loads(fichier.read_text(encoding="utf-8")) == notes


def test_chargement_notes_existantes(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    notes = [{"id": "a", "titre": "Note A", "contenu": "bonjour"}]
    nw._sauvegarder_toutes_les_notes(notes)

    assert nw._charger_toutes_les_notes() == notes


def test_migration_depuis_ancien_emplacement_json(tmp_path, monkeypatch):
    """notes.json existe seulement à l'ancien emplacement (avant %APPDATA%) : ses
    données doivent être reprises ET immédiatement réécrites dans le nouveau dossier."""
    nouveau, ancien = _isoler_emplacements(monkeypatch, tmp_path)
    notes = [{"id": "a", "titre": "Note A", "contenu": "bonjour"}]
    (ancien / "notes.json").write_text(json.dumps(notes), encoding="utf-8")

    assert nw._charger_toutes_les_notes() == notes
    # La migration doit être effective immédiatement, sans attendre une modification.
    assert json.loads((nouveau / "notes.json").read_text(encoding="utf-8")) == notes


def test_migration_depuis_ancien_notes_txt(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    (tmp_path / "ancien" / "notes.txt").write_text("Contenu de l'ancienne version", encoding="utf-8")

    notes = nw._charger_toutes_les_notes()
    assert len(notes) == 1
    assert notes[0]["titre"] == "Note 1"
    assert notes[0]["contenu"] == "Contenu de l'ancienne version"


def test_fichier_corrompu_sauvegarde_avant_ecrasement(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    fichier = nw._fichier_notes()
    fichier.write_text("{ceci n'est pas du json valide", encoding="utf-8")

    notes = nw._charger_toutes_les_notes()

    fichiers_secours = list(fichier.parent.glob("notes_corrompu_*.json"))
    assert len(fichiers_secours) == 1
    assert len(notes) == 1  # une note de repli est créée, rien ne plante


def test_fichier_json_de_forme_inattendue_traite_comme_corrompu(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    fichier = nw._fichier_notes()
    fichier.write_text("{}", encoding="utf-8")  # JSON valide mais pas une liste de notes

    notes = nw._charger_toutes_les_notes()

    assert list(fichier.parent.glob("notes_corrompu_*.json"))
    assert len(notes) == 1


def test_aucun_fichier_retourne_toujours_au_moins_une_note(tmp_path, monkeypatch):
    _isoler_emplacements(monkeypatch, tmp_path)
    notes = nw._charger_toutes_les_notes()
    assert len(notes) >= 1


def _widget_deux_notes(tmp_path, monkeypatch):
    """Vrai NotesWidget avec deux notes, la seconde affichée, et confirmation automatique."""
    from PyQt6.QtWidgets import QApplication
    from ui import notes_widget

    _isoler_emplacements(monkeypatch, tmp_path)
    monkeypatch.setattr(notes_widget, "demander_confirmation", lambda *_a, **_k: True)
    application = QApplication.instance() or QApplication([])
    widget = notes_widget.NotesWidget()
    widget._application = application  # garde une référence pendant le test
    widget.zone_texte.setPlainText("texte un")
    widget._ajouter_note()
    widget.zone_texte.setPlainText("texte deux")
    return widget


def test_supprimer_la_note_ouverte_n_ecrase_pas_la_premiere(tmp_path, monkeypatch):
    widget = _widget_deux_notes(tmp_path, monkeypatch)
    widget._supprimer_note_active()
    assert [n["contenu"] for n in widget._notes] == ["texte un"]
    assert widget.zone_texte.toPlainText() == "texte un"


def test_annuler_la_suppression_rend_les_deux_textes(tmp_path, monkeypatch):
    widget = _widget_deux_notes(tmp_path, monkeypatch)
    widget._supprimer_note_active()
    widget._annuler_suppression()
    assert [n["contenu"] for n in widget._notes] == ["texte un", "texte deux"]
    assert widget.zone_texte.toPlainText() == "texte deux"
