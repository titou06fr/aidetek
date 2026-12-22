"""
Widget de notes libres : plusieurs notes nommées (ajout via "+" ou Ctrl+T, renommage
par double-clic ou F2, suppression via clic droit ou Ctrl+W avec possibilité d'annuler),
chacune sauvegardée automatiquement sur disque (fichier notes.json, écriture atomique)
et rechargée à l'ouverture de l'application. Correcteur orthographique français
(soulignement rouge + suggestions) et vérifications de grammaire/typographie courantes
par règles (soulignement bleu + corrections) intégrés. Barre de recherche pour filtrer
les notes par titre ou contenu.
"""
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QTimer, QRegularExpression, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QColor
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.dialogues import demander_confirmation, demander_texte

try:
    from spellchecker import SpellChecker
except ImportError:
    SpellChecker = None

# Un "mot" est une suite de lettres (accents inclus) éventuellement reliées par des
# tirets (ex : "peut-être") ; l'apostrophe sert de séparateur ("l'ordinateur" -> "l", "ordinateur").
_MOTIF_MOT = QRegularExpression(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*")

# Règles de grammaire/typographie françaises courantes (pas d'analyse grammaticale complète,
# juste des motifs mécaniques à haute confiance pour éviter les faux positifs).
_LETTRE = r"A-Za-zÀ-ÖØ-öø-ÿ"
_MOTIF_MOTS_DOUBLES = re.compile(rf"\b(\w+)([ \t]+)(\1)\b", re.IGNORECASE)
_MOTIF_ESPACES_MULTIPLES = re.compile(r"[ \t]{2,}")
_MOTIF_ESPACE_AVANT_PONCTUATION = re.compile(r"[ \t]+([,.])")
_MOTIF_PONCTUATION_REPETEE = re.compile(r"[,;:]{2,}|(?<!\.)\.\.(?!\.)")
_MOTIF_ESPACE_MANQUANTE_APRES_PONCTUATION = re.compile(rf"([,;:.!?])(?=[{_LETTRE}])")
_MOTIF_FIN_DE_PHRASE = re.compile(rf"([.!?])(\s+)([a-zà-ÿ])")

DELAI_BANNIERE_ANNULATION_MS = 6000


def _charger_correcteur():
    """Charge le dictionnaire français hors-ligne. Retourne None si la librairie
    ou le dictionnaire est indisponible, pour que l'appli fonctionne sans planter."""
    if SpellChecker is None:
        return None
    try:
        return SpellChecker(language="fr")
    except Exception:
        return None


def _mot_precedent(texte: str, index: int) -> str:
    """Retourne le mot alphabétique se terminant juste avant `index` dans `texte`."""
    fin = index
    debut = fin
    while debut > 0 and texte[debut - 1].isalpha():
        debut -= 1
    return texte[debut:fin]


def analyser_grammaire(texte: str):
    """Détecte des problèmes de grammaire/syntaxe/typographie courants par des règles
    simples (mots répétés, espacement autour de la ponctuation, ponctuation répétée,
    majuscule manquante en début de phrase). Ce n'est pas une analyse grammaticale
    complète (pas de détection des homophones a/à, et/est, etc., qui nécessiterait une
    vraie analyse syntaxique) : uniquement des motifs mécaniques peu susceptibles de
    faux positifs. Retourne une liste de (debut, fin, correction, description)."""
    problemes = []

    for correspondance in _MOTIF_MOTS_DOUBLES.finditer(texte):
        mot = correspondance.group(1)
        problemes.append((correspondance.start(), correspondance.end(), mot, f"Mot répété : « {mot} »"))

    for correspondance in _MOTIF_ESPACES_MULTIPLES.finditer(texte):
        problemes.append((correspondance.start(), correspondance.end(), " ", "Espaces multiples"))

    for correspondance in _MOTIF_ESPACE_AVANT_PONCTUATION.finditer(texte):
        problemes.append(
            (correspondance.start(), correspondance.end(), correspondance.group(1), "Espace superflu avant la ponctuation")
        )

    for correspondance in _MOTIF_PONCTUATION_REPETEE.finditer(texte):
        problemes.append(
            (correspondance.start(), correspondance.end(), correspondance.group(0)[0], "Ponctuation répétée")
        )

    for correspondance in _MOTIF_ESPACE_MANQUANTE_APRES_PONCTUATION.finditer(texte):
        ponctuation = correspondance.group(1)
        problemes.append(
            (correspondance.start(), correspondance.end(), ponctuation + " ", f"Espace manquant après « {ponctuation} »")
        )

    for correspondance in _MOTIF_FIN_DE_PHRASE.finditer(texte):
        ponctuation = correspondance.group(1)
        # Après un point, on ignore les mots d'une seule lettre avant (ex : "M.", "p.") :
        # ce sont très probablement des abréviations, pas de vraies fins de phrase.
        if ponctuation == "." and len(_mot_precedent(texte, correspondance.start())) <= 1:
            continue
        lettre = correspondance.group(3)
        debut_lettre = correspondance.start(3)
        problemes.append((debut_lettre, debut_lettre + 1, lettre.upper(), "Majuscule attendue en début de phrase"))

    problemes.sort(key=lambda p: p[0])
    return problemes


def _repertoire_donnees() -> Path:
    """Dossier de données utilisateur (%APPDATA%\\CalculateursMedicaux), indépendant de
    l'emplacement de l'exécutable : une nouvelle version de l'application (nouveau .exe,
    déplacé dans un autre dossier, ou copié seul sur un autre poste) retrouve toujours
    les mêmes notes, puisqu'elles ne sont plus stockées "à côté" de l'exe mais dans le
    profil Windows de l'utilisateur."""
    base = os.environ.get("APPDATA") or str(Path.home())
    repertoire = Path(base) / "CalculateursMedicaux"
    repertoire.mkdir(parents=True, exist_ok=True)
    return repertoire


def _repertoire_application() -> Path:
    """Ancien emplacement de stockage (à côté de l'exécutable en mode PyInstaller, ou à
    côté du code source en développement), conservé uniquement comme source de
    migration pour les installations mises à jour depuis une version antérieure à
    l'introduction du dossier %APPDATA% (voir `_repertoire_donnees`)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _fichier_notes() -> Path:
    return _repertoire_donnees() / "notes.json"


def _fichier_notes_ancien_emplacement() -> Path:
    """notes.json à l'ancien emplacement (à côté de l'exe/du code) : source de migration
    pour les installations mises à jour depuis une version antérieure à %APPDATA%."""
    return _repertoire_application() / "notes.json"


def _fichier_notes_ancien() -> Path:
    """Encore plus ancien : version à note unique (notes.txt), avant même notes.json."""
    return _repertoire_application() / "notes.txt"


def _sauvegarder_copie_corrompue(fichier: Path):
    """Renomme un fichier de notes illisible/corrompu détecté au chargement, pour ne pas
    perdre une éventuelle possibilité de récupération manuelle avant qu'il soit remplacé
    par un fichier neuf (sinon la prochaine sauvegarde l'écraserait silencieusement)."""
    try:
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
        fichier.replace(fichier.with_name(f"{fichier.stem}_corrompu_{horodatage}{fichier.suffix}"))
    except OSError:
        pass


def _charger_toutes_les_notes() -> list:
    """Charge la liste des notes depuis notes.json (dossier %APPDATA%). Si ce fichier
    n'existe pas encore mais qu'un notes.json à l'ancien emplacement (à côté de l'exe/du
    code, version antérieure à %APPDATA%) existe, ses données sont migrées : lues, puis
    immédiatement réécrites dans le nouvel emplacement, pour que la migration soit
    effective dès ce premier chargement même si l'utilisateur ne modifie rien. À défaut,
    si un très ancien notes.txt (version à note unique) existe, son contenu devient la
    première note. Si notes.json (nouvel emplacement) existe mais est illisible/corrompu,
    le fichier est renommé (voir `_sauvegarder_copie_corrompue`) plutôt qu'écrasé en
    silence. Retourne toujours au moins une note."""
    fichier = _fichier_notes()
    if fichier.exists():
        try:
            donnees = json.loads(fichier.read_text(encoding="utf-8"))
            if isinstance(donnees, list) and donnees:
                return donnees
            raise ValueError("notes.json ne contient pas une liste de notes non vide.")
        except (OSError, ValueError):
            _sauvegarder_copie_corrompue(fichier)

    ancien_fichier = _fichier_notes_ancien_emplacement()
    if ancien_fichier.exists():
        try:
            donnees = json.loads(ancien_fichier.read_text(encoding="utf-8"))
            if isinstance(donnees, list) and donnees:
                _sauvegarder_toutes_les_notes(donnees)
                return donnees
        except (OSError, ValueError):
            pass  # ancien fichier illisible : on ignore, pas de renommage (emplacement abandonné)

    contenu_migre = ""
    ancien_txt = _fichier_notes_ancien()
    if ancien_txt.exists():
        try:
            contenu_migre = ancien_txt.read_text(encoding="utf-8")
        except OSError:
            pass

    notes = [{"id": str(uuid.uuid4()), "titre": "Note 1", "contenu": contenu_migre}]
    _sauvegarder_toutes_les_notes(notes)
    return notes


def _sauvegarder_toutes_les_notes(notes: list):
    """Écrit l'état des notes sur le disque de façon atomique : on écrit d'abord dans un
    fichier temporaire, puis on le renomme à la place du fichier final (`Path.replace`,
    atomique sur un même volume). Si l'application est interrompue pendant l'écriture
    (plantage, coupure), le fichier notes.json existant reste intact plutôt que d'être
    tronqué/corrompu à mi-chemin."""
    fichier = _fichier_notes()
    fichier_temporaire = fichier.with_suffix(fichier.suffix + ".tmp")
    try:
        fichier_temporaire.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
        fichier_temporaire.replace(fichier)
    except OSError:
        pass


class SurligneurOrthographe(QSyntaxHighlighter):
    """Souligne en rouge ondulé les mots absents du dictionnaire français, et en bleu
    ondulé les problèmes de grammaire/typographie détectés par `analyser_grammaire`."""

    def __init__(self, document, correcteur):
        super().__init__(document)
        self._correcteur = correcteur

        self._format_erreur = QTextCharFormat()
        self._format_erreur.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self._format_erreur.setUnderlineColor(QColor("#C0392B"))

        self._format_grammaire = QTextCharFormat()
        self._format_grammaire.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self._format_grammaire.setUnderlineColor(QColor("#4F7CFF"))

    def highlightBlock(self, texte: str):
        # La grammaire est appliquée en premier, l'orthographe ensuite : en cas de
        # chevauchement (ex : un mot répété qui est aussi mal orthographié), le rouge
        # (orthographe) reste visible sur le mot et le bleu reste visible autour.
        for debut, fin, _correction, _description in analyser_grammaire(texte):
            self.setFormat(debut, fin - debut, self._format_grammaire)

        if self._correcteur is not None:
            iterateur = _MOTIF_MOT.globalMatch(texte)
            while iterateur.hasNext():
                correspondance = iterateur.next()
                mot = correspondance.captured()
                if len(mot) < 2:
                    continue
                if mot.lower() not in self._correcteur:
                    self.setFormat(
                        correspondance.capturedStart(), correspondance.capturedLength(), self._format_erreur
                    )


class ZoneTexteOrthographe(QPlainTextEdit):
    """Zone de texte dont le menu contextuel propose des suggestions de correction
    orthographique et des corrections de grammaire/typographie, en plus des actions
    standard (couper/copier/coller)."""

    NB_SUGGESTIONS_MAX = 5

    def __init__(self, correcteur, parent=None):
        super().__init__(parent)
        self._correcteur = correcteur

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        action_standard = menu.actions()[0] if menu.actions() else None
        premiere_action = action_standard

        # Suggestions orthographiques pour le mot cliqué
        if self._correcteur is not None:
            curseur_mot = self.cursorForPosition(event.pos())
            curseur_mot.select(QTextCursor.SelectionType.WordUnderCursor)
            mot = curseur_mot.selectedText()

            if len(mot) > 1 and mot.lower() not in self._correcteur:
                candidats = self._correcteur.candidates(mot.lower()) or set()
                # Les candidats les plus fréquents dans le dictionnaire sont proposés en premier.
                suggestions = sorted(
                    candidats, key=self._correcteur.word_usage_frequency, reverse=True
                )[: self.NB_SUGGESTIONS_MAX]
                for suggestion in reversed(suggestions):
                    action = menu.addAction(f"Remplacer par « {suggestion} »")
                    action.triggered.connect(
                        lambda coche=False, c=curseur_mot, s=suggestion: self._remplacer_mot(c, s)
                    )
                    menu.insertAction(premiere_action, action)
                    premiere_action = action

        # Correction de grammaire/typographie si le clic tombe sur un problème détecté
        curseur_clic = self.cursorForPosition(event.pos())
        bloc = curseur_clic.block()
        position_dans_bloc = curseur_clic.position() - bloc.position()
        for debut, fin, correction, description in analyser_grammaire(bloc.text()):
            if debut - 1 <= position_dans_bloc <= fin + 1:
                action = menu.addAction(f"Corriger : {description}")
                action.triggered.connect(
                    lambda coche=False, p=bloc.position(), d=debut, f=fin, c=correction: self._appliquer_correction(
                        p, d, f, c
                    )
                )
                menu.insertAction(premiere_action, action)
                premiere_action = action
                break  # une seule correction grammaticale proposée à la fois

        if premiere_action is not action_standard:
            menu.insertSeparator(action_standard)

        menu.exec(event.globalPos())

    @staticmethod
    def _remplacer_mot(curseur: QTextCursor, remplacement: str):
        """Remplace le mot sélectionné par la suggestion choisie, en conservant la casse initiale."""
        mot_original = curseur.selectedText()
        if mot_original.istitle():
            remplacement = remplacement.capitalize()
        elif mot_original.isupper():
            remplacement = remplacement.upper()
        curseur.insertText(remplacement)

    def _appliquer_correction(self, position_bloc: int, debut: int, fin: int, correction: str):
        """Remplace la portion [debut, fin) du bloc (paragraphe) cliqué par la correction proposée."""
        curseur = QTextCursor(self.document())
        curseur.setPosition(position_bloc + debut)
        curseur.setPosition(position_bloc + fin, QTextCursor.MoveMode.KeepAnchor)
        curseur.insertText(correction)


class BoutonOnglet(QPushButton):
    """Bouton d'onglet de note : ajoute un signal de double-clic (absent de QPushButton)
    utilisé pour déclencher le renommage de la note."""

    doubleClicked = pyqtSignal()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)


class NotesWidget(QWidget):
    """Onglet de texte libre à notes multiples : une barre d'onglets permet d'ajouter
    (« + » ou Ctrl+T), de sélectionner, de renommer (double-clic ou F2) et de supprimer
    (clic droit ou Ctrl+W, avec possibilité d'annuler quelques secondes) des notes
    indépendantes. Une barre de recherche filtre les onglets par titre ou contenu.
    Chaque note est sauvegardée automatiquement (avec un léger délai après la dernière
    frappe, écriture atomique) dans notes.json et rechargée à chaque ouverture de
    l'application. Correcteur orthographique français et vérifications de
    grammaire/typographie sont intégrés."""

    # Émis à chaque changement d'état de sauvegarde (True = modification en attente
    # d'écriture, False = tout est écrit sur le disque) ; utilisé par la fenêtre
    # principale pour l'indicateur global affiché près du bouton "Épingler".
    etatModifie = pyqtSignal(bool)

    DELAI_SAUVEGARDE_MS = 500

    HAUTEUR_ONGLETS = 44
    HAUTEUR_BARRE_ONGLETS = 10   # identique à QScrollBar:horizontal dans styles.py

    def __init__(self, parent=None):
        super().__init__(parent)
        self._correcteur = _charger_correcteur()
        self._notes = _charger_toutes_les_notes()
        self._id_note_active = self._notes[0]["id"]
        self._id_note_en_attente_activation = None
        self._derniere_suppression = None  # (index, note) pour l'annulation
        self._construire_interface()
        self._rafraichir_onglets()
        self._afficher_note_active()

    def _construire_interface(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(30, 30, 30, 30)
        layout_principal.setSpacing(14)

        titre = QLabel("Notes libres")
        titre.setObjectName("titre")
        layout_principal.addWidget(titre)

        sous_titre = QLabel("Ce texte est sauvegardé automatiquement sur cet ordinateur.")
        sous_titre.setObjectName("sousTitreApp")
        sous_titre.setWordWrap(True)
        layout_principal.addWidget(sous_titre)

        # Barre de recherche : filtre les onglets par titre ou contenu
        self.champ_recherche = QLineEdit()
        self.champ_recherche.setObjectName("champRecherche")
        self.champ_recherche.setPlaceholderText("Rechercher dans les notes...")
        self.champ_recherche.textChanged.connect(self._rafraichir_onglets)
        layout_principal.addWidget(self.champ_recherche)

        # Barre d'onglets des notes, dans une zone de défilement horizontale pour ne
        # jamais forcer la fenêtre à s'élargir si l'utilisateur crée beaucoup de notes.
        self._zone_onglets = QScrollArea()
        self._zone_onglets.setWidgetResizable(True)
        self._zone_onglets.setFrameShape(QFrame.Shape.NoFrame)
        self._zone_onglets.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._zone_onglets.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._zone_onglets.setFixedHeight(self.HAUTEUR_ONGLETS)
        # La barre de défilement, quand elle apparaît, s'ajoute sous les onglets au lieu
        # d'en couper le bas.
        self._zone_onglets.horizontalScrollBar().rangeChanged.connect(
            lambda _mini, maxi: self._zone_onglets.setFixedHeight(
                self.HAUTEUR_ONGLETS + (self.HAUTEUR_BARRE_ONGLETS if maxi > 0 else 0)
            )
        )
        self._onglet_actif = None
        self._zone_onglets.horizontalScrollBar().rangeChanged.connect(
            lambda *_: self._montrer_onglet_actif()
        )

        conteneur_onglets = QWidget()
        self._layout_onglets = QHBoxLayout(conteneur_onglets)
        self._layout_onglets.setContentsMargins(0, 4, 0, 4)
        self._layout_onglets.setSpacing(6)
        self._zone_onglets.setWidget(conteneur_onglets)

        self.bouton_ajouter_note = QPushButton("+")
        self.bouton_ajouter_note.setObjectName("boutonAjouterNote")
        self.bouton_ajouter_note.setFixedSize(30, 30)
        self.bouton_ajouter_note.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_ajouter_note.setToolTip("Ajouter une nouvelle note (Ctrl+T)")
        self.bouton_ajouter_note.clicked.connect(self._ajouter_note)

        ligne_onglets = QHBoxLayout()
        ligne_onglets.setSpacing(8)
        ligne_onglets.addWidget(self._zone_onglets, stretch=1)
        colonne_ajouter = QVBoxLayout()  # « + » aligné sur les onglets, barre visible ou non
        colonne_ajouter.setContentsMargins(0, (self.HAUTEUR_ONGLETS - 30) // 2, 0, 0)
        colonne_ajouter.addWidget(self.bouton_ajouter_note)
        colonne_ajouter.addStretch()
        ligne_onglets.addLayout(colonne_ajouter)
        layout_principal.addLayout(ligne_onglets)

        # Bannière d'annulation, masquée par défaut, affichée après une suppression
        self.banniere_annulation = QFrame()
        self.banniere_annulation.setObjectName("banniereAnnulation")
        layout_banniere = QHBoxLayout(self.banniere_annulation)
        layout_banniere.setContentsMargins(12, 6, 8, 6)
        self.label_banniere = QLabel("")
        self.label_banniere.setWordWrap(True)
        self.label_banniere.setStyleSheet("background: transparent;")
        bouton_annuler = QPushButton("Annuler")
        bouton_annuler.setObjectName("boutonAnnulerSuppression")
        bouton_annuler.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_annuler.clicked.connect(self._annuler_suppression)
        layout_banniere.addWidget(self.label_banniere, stretch=1)
        layout_banniere.addWidget(bouton_annuler)
        self.banniere_annulation.hide()
        layout_principal.addWidget(self.banniere_annulation)

        self._minuteur_banniere = QTimer(self)
        self._minuteur_banniere.setSingleShot(True)
        self._minuteur_banniere.timeout.connect(self._masquer_banniere)

        self.zone_texte = ZoneTexteOrthographe(self._correcteur)
        self.zone_texte.setObjectName("zoneNotes")
        self.zone_texte.setPlaceholderText("Écrivez ici vos notes...")
        layout_principal.addWidget(self.zone_texte, stretch=1)

        self._surligneur = SurligneurOrthographe(self.zone_texte.document(), self._correcteur)

        # Statut de sauvegarde, discret, sous l'éditeur
        ligne_statut = QHBoxLayout()
        ligne_statut.addStretch()
        self.label_statut = QLabel("Enregistré")
        self.label_statut.setObjectName("statutSauvegarde")
        ligne_statut.addWidget(self.label_statut)
        layout_principal.addLayout(ligne_statut)

        # Sauvegarde différée : on attend une courte pause dans la frappe avant
        # d'écrire sur le disque, pour éviter une écriture à chaque caractère tapé.
        self._minuteur_sauvegarde = QTimer(self)
        self._minuteur_sauvegarde.setSingleShot(True)
        self._minuteur_sauvegarde.setInterval(self.DELAI_SAUVEGARDE_MS)
        self._minuteur_sauvegarde.timeout.connect(self._ecrire_sur_disque)
        self.zone_texte.textChanged.connect(self._sur_texte_modifie)

        # Bascule différée simple-clic / double-clic sur les onglets : un simple clic
        # n'active la note qu'après le délai système du double-clic, pour laisser le
        # temps à un double-clic (renommage) d'annuler cette activation.
        self._minuteur_clic_onglet = QTimer(self)
        self._minuteur_clic_onglet.setSingleShot(True)
        self._minuteur_clic_onglet.timeout.connect(self._activer_note_en_attente)

        # Raccourcis clavier, actifs uniquement quand le focus est sur cet onglet Notes
        # (contexte WidgetWithChildrenShortcut) pour ne pas interférer avec IMC/Compteur.
        # Conservés en attributs pour ne pas être détruits par le ramasse-miettes Python.
        self._raccourci_nouvelle_note = QShortcut(QKeySequence("Ctrl+T"), self)
        self._raccourci_nouvelle_note.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._raccourci_nouvelle_note.activated.connect(self._ajouter_note)

        self._raccourci_renommer = QShortcut(QKeySequence("F2"), self)
        self._raccourci_renommer.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._raccourci_renommer.activated.connect(self._renommer_note_active)

        self._raccourci_supprimer = QShortcut(QKeySequence("Ctrl+W"), self)
        self._raccourci_supprimer.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._raccourci_supprimer.activated.connect(self._supprimer_note_active)

    def showEvent(self, event):
        """Donne le focus à l'éditeur quand la page Notes redevient visible, pour que
        les raccourcis clavier (contexte WidgetWithChildrenShortcut) fonctionnent
        immédiatement sans avoir à cliquer d'abord dans la zone de texte."""
        super().showEvent(event)
        self.zone_texte.setFocus()

    # -- Gestion des onglets ------------------------------------------------

    def _trouver_note(self, id_note: str):
        for note in self._notes:
            if note["id"] == id_note:
                return note
        return None

    def _rafraichir_onglets(self):
        """Reconstruit la barre d'onglets à partir de l'état actuel de self._notes,
        filtrée par le terme de recherche (titre ou contenu) s'il y en a un."""
        self._onglet_actif = None
        while self._layout_onglets.count():
            item = self._layout_onglets.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # hide() est immédiat, contrairement à deleteLater() dont la destruction
                # réelle est différée : sans ça, l'ancien bouton reste visible à l'écran
                # (juste retiré du layout) jusqu'au prochain passage de la boucle d'événements.
                widget.hide()
                widget.deleteLater()

        terme = self.champ_recherche.text().strip().lower()
        notes_visibles = [
            note for note in self._notes
            if not terme or terme in note["titre"].lower() or terme in note["contenu"].lower()
        ]

        for note in notes_visibles:
            bouton = BoutonOnglet(note["titre"])
            bouton.setObjectName("ongletNote")
            bouton.setCursor(Qt.CursorShape.PointingHandCursor)
            bouton.setProperty("actif", note["id"] == self._id_note_active)
            bouton.setToolTip("Double-clic ou F2 pour renommer, clic droit pour plus d'options")
            bouton.clicked.connect(lambda coche=False, i=note["id"]: self._sur_clic_onglet(i))
            bouton.doubleClicked.connect(lambda i=note["id"]: self._sur_double_clic_onglet(i))
            bouton.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            bouton.customContextMenuRequested.connect(
                lambda position, i=note["id"], b=bouton: self._menu_onglet(i, b, position)
            )
            self._layout_onglets.addWidget(bouton)
            if note["id"] == self._id_note_active:
                self._onglet_actif = bouton
                QTimer.singleShot(0, self._montrer_onglet_actif)  # une fois la barre mise en page

        if terme and not notes_visibles:
            indice = QLabel("Aucune note ne correspond à la recherche.")
            indice.setObjectName("statutSauvegarde")
            self._layout_onglets.addWidget(indice)

        self._layout_onglets.addStretch()

    def _montrer_onglet_actif(self):
        """Fait défiler la barre d'onglets jusqu'à la note ouverte."""
        if self._onglet_actif is not None:
            self._layout_onglets.activate()
            self._zone_onglets.ensureWidgetVisible(self._onglet_actif, 20, 0)

    def _menu_onglet(self, id_note: str, bouton: QPushButton, position):
        menu = QMenu(self)
        action_renommer = menu.addAction("Renommer")
        action_supprimer = menu.addAction("Supprimer")
        action_supprimer.setEnabled(len(self._notes) > 1)
        action_choisie = menu.exec(bouton.mapToGlobal(position))
        if action_choisie == action_renommer:
            self._renommer_note(id_note)
        elif action_choisie == action_supprimer:
            self._supprimer_note(id_note)

    def _ajouter_note(self):
        self._enregistrer_contenu_actif()
        nouvel_id = str(uuid.uuid4())
        self._notes.append({"id": nouvel_id, "titre": f"Note {len(self._notes) + 1}", "contenu": ""})
        self._id_note_active = nouvel_id
        self.champ_recherche.clear()  # sinon la nouvelle note pourrait rester filtrée/invisible
        self._ecrire_sur_disque()
        self._rafraichir_onglets()
        self._afficher_note_active()

    def _sur_clic_onglet(self, id_note: str):
        """Un simple clic n'active la note qu'après le délai système du double-clic,
        pour laisser une chance à un double-clic de déclencher le renommage à la place
        (sinon le premier clic du double-clic activait la note et reconstruisait la
        barre d'onglets avant même que le double-clic soit détecté)."""
        self._id_note_en_attente_activation = id_note
        intervalle = QApplication.instance().styleHints().mouseDoubleClickInterval()
        self._minuteur_clic_onglet.start(intervalle)

    def _sur_double_clic_onglet(self, id_note: str):
        self._minuteur_clic_onglet.stop()
        self._id_note_en_attente_activation = None
        self._renommer_note(id_note)

    def _activer_note_en_attente(self):
        if self._id_note_en_attente_activation is not None:
            self._activer_note(self._id_note_en_attente_activation)
            self._id_note_en_attente_activation = None

    def _activer_note(self, id_note: str):
        if id_note == self._id_note_active:
            return
        self._enregistrer_contenu_actif()
        self._id_note_active = id_note
        self._rafraichir_onglets()
        self._afficher_note_active()

    def _renommer_note_active(self):
        self._renommer_note(self._id_note_active)

    def _renommer_note(self, id_note: str):
        note = self._trouver_note(id_note)
        if note is None:
            return
        nouveau_titre = demander_texte(self, "Renommer la note", "Nom de la note :", note["titre"])
        nouveau_titre = (nouveau_titre or "").strip()
        if nouveau_titre:
            note["titre"] = nouveau_titre
            self._ecrire_sur_disque()
            self._rafraichir_onglets()

    def _supprimer_note_active(self):
        self._supprimer_note(self._id_note_active)

    def _supprimer_note(self, id_note: str):
        if len(self._notes) <= 1:
            return
        index = next((i for i, n in enumerate(self._notes) if n["id"] == id_note), None)
        if index is None:
            return

        note_supprimee = self._notes[index]
        if not demander_confirmation(self, "Supprimer la note",
                                     f"Supprimer la note « {note_supprimee['titre']} » ?"):
            return

        self._enregistrer_contenu_actif()
        self._notes.pop(index)
        self._derniere_suppression = (index, note_supprimee)
        if self._id_note_active == id_note:
            self._id_note_active = self._notes[0]["id"]
        # Afficher AVANT d'écrire : l'écriture recopie le texte de l'éditeur dans la note
        # active. Dans l'ordre inverse, le texte de la note supprimée écrasait la
        # première note (perte de données corrigée en 1.16.3).
        self._afficher_note_active()
        self._ecrire_sur_disque()
        self._rafraichir_onglets()
        self._afficher_banniere_annulation(note_supprimee["titre"])

    def _afficher_banniere_annulation(self, titre: str):
        self.label_banniere.setText(f"Note « {titre} » supprimée.")
        self.banniere_annulation.show()
        self._minuteur_banniere.start(DELAI_BANNIERE_ANNULATION_MS)

    def _masquer_banniere(self):
        self.banniere_annulation.hide()
        self._derniere_suppression = None

    def _annuler_suppression(self):
        if self._derniere_suppression is None:
            return
        self._enregistrer_contenu_actif()
        index, note = self._derniere_suppression
        index = min(index, len(self._notes))
        self._notes.insert(index, note)
        self._id_note_active = note["id"]
        self._derniere_suppression = None
        self._minuteur_banniere.stop()
        self.banniere_annulation.hide()
        self._afficher_note_active()  # avant l'écriture, voir `_supprimer_note`
        self._ecrire_sur_disque()
        self._rafraichir_onglets()

    # -- Contenu et persistance ----------------------------------------------

    def _afficher_note_active(self):
        """Charge le contenu de la note active dans l'éditeur, sans déclencher de sauvegarde."""
        note = self._trouver_note(self._id_note_active)
        self.zone_texte.blockSignals(True)
        self.zone_texte.setPlainText(note["contenu"] if note else "")
        self.zone_texte.blockSignals(False)
        self.label_statut.setText("Enregistré")

    def _enregistrer_contenu_actif(self):
        """Recopie le texte actuellement affiché dans le modèle de la note active."""
        note = self._trouver_note(self._id_note_active)
        if note is not None:
            note["contenu"] = self.zone_texte.toPlainText()

    def _sur_texte_modifie(self):
        self._enregistrer_contenu_actif()
        self.label_statut.setText("Modifications non enregistrées…")
        self.etatModifie.emit(True)
        self._minuteur_sauvegarde.start()

    def enregistrer_maintenant(self):
        """Écrit tout de suite une modification encore en attente (délai de 500ms),
        utilisé avant un export ou un import des données (voir main.py)."""
        self._minuteur_sauvegarde.stop()
        self._ecrire_sur_disque()

    def _ecrire_sur_disque(self):
        """Écrit l'état actuel de toutes les notes sur le disque."""
        self._enregistrer_contenu_actif()
        _sauvegarder_toutes_les_notes(self._notes)
        self.label_statut.setText("Enregistré")
        self.etatModifie.emit(False)
