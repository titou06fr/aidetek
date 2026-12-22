"""
Point d'entrée de l'application - Calculateurs IMC et Compteur d'observance.

Design "verre dépoli" (glassmorphism) : toute la fenêtre est un unique panneau
translucide aux coins arrondis, sans barre de titre native de Windows, avec des
boutons de fenêtre personnalisés façon macOS. Application 100% locale.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from contextlib import contextmanager

from PyQt6.QtCore import (
    QAbstractNativeEventFilter,
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QProcess,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPen
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from styles import FEUILLE_DE_STYLE, PALETTE
from ui.coffre_widget import CoffreFortWidget
from ui.compteur_widget import CompteurWidget
from ui.dialogues import SansTraces, construire_carte_themee
from ui.imc_widget import IMCWidget
from ui.integration_windows import (
    ARGUMENT_DEMARRAGE,
    LIBELLE_RACCOURCI,
    charger_preferences,
    chemin_ressource,
    definir_demarrage_auto,
    demarrage_auto_disponible,
    enregistrer_preferences,
    enregistrer_raccourci_global,
    est_message_raccourci,
    geometrie_dock,
    liberer_raccourci_global,
    lire_demarrage_auto,
    ordre_valide,
    reparer_demarrage_auto,
    souris_au_bord_gauche,
)
from ui.noms_documents_widget import NomsDocumentsWidget
from ui.notes_widget import NotesWidget
from ui.phrases_widget import PhrasesWidget
from ui.sauvegarde_donnees import FICHIERS_DONNEES, ErreurArchive, exporter, importer, lire_archive

VERSION = "1.16.3"

MARGE_REDIMENSIONNEMENT = 10  # zone invisible en bordure de fenêtre pour redimensionner à la souris
MARGE_OMBRE = 20  # marge transparente autour de la carte (ombre portée), voir FenetrePrincipale

# Nom du canal local qui garantit une seule instance d'AideTek par utilisateur : un
# second lancement (double-clic, démarrage auto) demande à la première de s'afficher.
NOM_INSTANCE_UNIQUE = "AideTek-instance-" + (os.environ.get("USERNAME") or "utilisateur")
# « AideTek.exe --quitter » demande à l'instance ouverte de se fermer proprement.
ARGUMENT_QUITTER = "--quitter"
MESSAGE_QUITTER = b"quitter"

# Modules du menu, dans l'ordre d'origine (= ordre des pages). Les clés sont enregistrées
# dans preferences.json (« ordre_menu ») : ne pas les renommer.
MODULES = [
    ("imc", "IMC"),
    ("compteur", "Compteur d'observance"),
    ("phrases", "Phrases types"),
    ("notes", "Notes"),
    ("noms_documents", "Nom docs"),
    ("coffre", "Coffre fort"),
]


def _dossier_sauvegarde() -> Path:
    """Dossier de données utilisateur (%APPDATA%\\CalculateursMedicaux) où Notes,
    Phrases types et le Coffre-fort sont enregistrés (voir `ui/notes_widget.py`,
    `ui/phrases_widget.py` et `ui/coffre_widget.py`, fonction `_repertoire_donnees` —
    dupliquée ici à l'identique, uniquement pour l'infobulle de l'indicateur de
    sauvegarde, sans dépendre des internes de ces modules)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "CalculateursMedicaux"


class BoutonSegment(QPushButton):
    """Bouton du menu principal : un clic ouvre le module, un glisser le déplace dans
    la `BarreNavigation` (demande de l'utilisateur, 2026-12-15)."""

    def __init__(self, texte: str, barre: "BarreNavigation"):
        super().__init__(texte, barre)
        self.setObjectName("segment")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._barre = barre
        self._depart = None      # position de la souris au moment de l'appui
        self._glisse = False     # vrai dès que la souris a assez bougé pour un déplacement

    def mousePressEvent(self, event):
        self._glisse = False
        self._depart = event.position().toPoint() if event.button() == Qt.MouseButton.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._depart is None or not event.buttons() & Qt.MouseButton.LeftButton:
            super().mouseMoveEvent(event)
            return
        position = event.position().toPoint()
        if not self._glisse:
            if (position - self._depart).manhattanLength() < QApplication.startDragDistance():
                super().mouseMoveEvent(event)
                return
            self._glisse = True
            self.setDown(False)  # le relâchement ne comptera pas comme un clic
            self._barre.commencer_deplacement(self, self._depart)
        self._barre.deplacer(self, self.mapToParent(position))

    def mouseReleaseEvent(self, event):
        self._depart = None
        super().mouseReleaseEvent(event)
        if self._glisse and event.button() == Qt.MouseButton.LeftButton:
            self._glisse = False
            self._barre.terminer_deplacement()
            event.accept()


class BarreNavigation(QFrame):
    """Menu principal : deux pilules de trois boutons, réorganisables à la souris.

    Tous les boutons sont les enfants directs de cette barre (une seule grille, les
    deux pilules sont seulement dessinées derrière) : changer un bouton de ligne ne
    change donc pas son parent, ce qui ferait perdre à Qt le suivi de la souris en
    plein déplacement.

    Fond dessiné à la main plutôt que par le border-radius du QSS, qui s'affichait
    carré ici (bug de rendu Qt, 2026-09-21). Ne pas ajouter de règle QSS pour cette
    barre ni appeler super().paintEvent() : Qt pré-remplirait un fond rectangulaire
    visible derrière les coins arrondis."""

    COLONNES = 3
    MARGE = 4          # entre le bord d'une pilule et ses boutons
    ECART_PILULES = 8

    ordreModifie = pyqtSignal(list)

    def __init__(self, modules: list, ordre: list, parent=None):
        """`modules` : liste de (clé, libellé) dans l'ordre d'origine. `ordre` : clés
        dans l'ordre choisi par l'utilisateur (complété/nettoyé par `ordre_valide`)."""
        super().__init__(parent)
        self._cles_origine = [cle for cle, _libelle in modules]
        self.boutons = {cle: BoutonSegment(libelle, self) for cle, libelle in modules}
        self.ordre = ordre_valide(ordre, self._cles_origine)
        self._ordre_avant = None
        self._fantome = None     # image du bouton qui suit la souris
        self._bouton_deplace = None
        self._prise = QPoint()   # point du bouton attrapé par la souris

        self._grille = QGridLayout(self)
        self._grille.setContentsMargins(self.MARGE, self.MARGE, self.MARGE, self.MARGE)
        self._grille.setHorizontalSpacing(self.MARGE)
        self._grille.setVerticalSpacing(2 * self.MARGE + self.ECART_PILULES)
        for colonne in range(self.COLONNES):
            self._grille.setColumnStretch(colonne, 1)
        self._placer_boutons()

    def _placer_boutons(self):
        precedent = None
        for rang, cle in enumerate(self.ordre):
            bouton = self.boutons[cle]
            self._grille.removeWidget(bouton)
            self._grille.addWidget(bouton, rang // self.COLONNES, rang % self.COLONNES)
            if precedent is not None:
                self.setTabOrder(precedent, bouton)  # la touche Tab suit l'ordre affiché
            precedent = bouton

    def paintEvent(self, event):
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        peintre.setPen(QPen(QColor(PALETTE["verre_bordure"]), 1))
        peintre.setBrush(QColor(PALETTE["verre_clair"]))
        for ligne in range(self._grille.rowCount()):
            cellule = self._grille.cellRect(ligne, 0)
            rect = QRectF(0, cellule.top() - self.MARGE, self.width(), cellule.height() + 2 * self.MARGE)
            rect.adjust(0.5, 0.5, -0.5, -0.5)
            rayon = min(20.0, rect.height() / 2)
            peintre.drawRoundedRect(rect, rayon, rayon)

    # --- Déplacement à la souris ---------------------------------------------------------

    def commencer_deplacement(self, bouton: BoutonSegment, prise: QPoint):
        self.terminer_deplacement()  # au cas où un déplacement aurait été interrompu
        self._bouton_deplace = bouton
        self._ordre_avant = list(self.ordre)
        self._prise = prise
        self._fantome = QLabel(self)
        self._fantome.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._fantome.setPixmap(bouton.grab())
        self._fantome.setObjectName("segmentFantome")
        self._fantome.adjustSize()
        self._fantome.show()
        self._marquer(bouton, True)
        # Pointeur imposé à toute l'application : posé sur le seul bouton, il changeait
        # de forme dès que la souris passait au-dessus d'autre chose.
        QApplication.setOverrideCursor(Qt.CursorShape.ClosedHandCursor)

    def deplacer(self, bouton: BoutonSegment, position: QPoint):
        """Le bouton prend la place survolée, les autres se décalent (comme les icônes
        d'un téléphone)."""
        if self._fantome is None:
            return  # déplacement interrompu (fenêtre rangée entre-temps)
        coin = position - self._prise
        self._fantome.move(
            max(0, min(coin.x(), self.width() - self._fantome.width())),
            max(0, min(coin.y(), self.height() - self._fantome.height())),
        )
        # Place calculée sur des cases de taille égale, et non sur le bouton survolé :
        # elle ne dépend que de la souris, donc aucun va-et-vient quand ça se décale.
        lignes = self._grille.rowCount()
        colonne = max(0, min(position.x() * self.COLONNES // self.width(), self.COLONNES - 1))
        ligne = max(0, min(position.y() * lignes // self.height(), lignes - 1))
        rang = min(ligne * self.COLONNES + colonne, len(self.ordre) - 1)
        cle = next(c for c, b in self.boutons.items() if b is bouton)
        if self.ordre.index(cle) != rang:
            self.ordre.remove(cle)
            self.ordre.insert(rang, cle)
            self._placer_boutons()
            self._fantome.raise_()

    def terminer_deplacement(self):
        if self._fantome is None:
            return
        QApplication.restoreOverrideCursor()
        self._fantome.hide()
        self._fantome.deleteLater()
        self._fantome = None
        self._marquer(self._bouton_deplace, False)
        self._bouton_deplace = None
        if self.ordre != self._ordre_avant:
            self.ordreModifie.emit(list(self.ordre))

    def hideEvent(self, event):
        # Fenêtre rangée en plein déplacement : le relâchement de la souris n'arriverait
        # jamais et le pointeur resterait en main fermée.
        self.terminer_deplacement()
        super().hideEvent(event)

    @staticmethod
    def _marquer(bouton: BoutonSegment, deplace: bool):
        """Case d'arrivée en pointillés pendant le déplacement (voir styles.py)."""
        bouton.setProperty("deplace", deplace)
        bouton.style().unpolish(bouton)
        bouton.style().polish(bouton)

    # --- Retour à l'ordre d'origine ------------------------------------------------------

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        action = menu.addAction("Remettre le menu dans l'ordre d'origine")
        action.setEnabled(self.ordre != self._cles_origine)
        action.triggered.connect(self.retablir_ordre)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def retablir_ordre(self):
        self.ordre = list(self._cles_origine)
        self._placer_boutons()
        self.ordreModifie.emit(list(self.ordre))


class FondRedimensionnable(QWidget):
    """Widget de fond transparent : sa marge sert aussi de bordure invisible
    permettant de redimensionner la fenêtre sans cadre natif de Windows."""

    def __init__(self, fenetre, parent=None):
        super().__init__(parent)
        self._fenetre = fenetre
        self.setMouseTracking(True)

    def _bords_sous_curseur(self, position):
        marge = MARGE_REDIMENSIONNEMENT
        rect = self.rect()
        bords = Qt.Edge(0)
        if position.x() <= marge:
            bords |= Qt.Edge.LeftEdge
        elif position.x() >= rect.width() - marge:
            bords |= Qt.Edge.RightEdge
        if position.y() <= marge:
            bords |= Qt.Edge.TopEdge
        elif position.y() >= rect.height() - marge:
            bords |= Qt.Edge.BottomEdge
        return bords

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            bords = self._bords_sous_curseur(event.position().toPoint())
            poignee = self._fenetre.windowHandle()
            if bords and poignee is not None:
                poignee.startSystemResize(bords)
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        bords = self._bords_sous_curseur(event.position().toPoint())
        curseurs_diagonaux = {
            Qt.Edge.LeftEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeFDiagCursor,
            Qt.Edge.RightEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeFDiagCursor,
            Qt.Edge.RightEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeBDiagCursor,
            Qt.Edge.LeftEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeBDiagCursor,
        }
        curseurs_droits = {
            Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor,
            Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
            Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor,
            Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
        }
        if bords in curseurs_diagonaux:
            self.setCursor(curseurs_diagonaux[bords])
        elif bords in curseurs_droits:
            self.setCursor(curseurs_droits[bords])
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)


class PoigneeRedimensionnement(QSizeGrip):
    """QSizeGrip avec un dessin personnalisé (points diagonaux) : la feuille de
    style globale de l'application masque le dessin natif du grip, donc on le
    redessine nous-mêmes, tout en conservant son comportement de redimensionnement."""

    def paintEvent(self, event):
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        peintre.setPen(Qt.PenStyle.NoPen)
        peintre.setBrush(QColor(255, 123, 16, 220))
        espace = 4
        rayon = 1.3
        for colonne in range(3):
            for ligne in range(colonne + 1):
                x = self.width() - espace * (colonne + 1)
                y = self.height() - espace * (ligne + 1)
                peintre.drawEllipse(QPointF(x, y), rayon, rayon)


class BarreDeTitre(QWidget):
    """Barre de titre personnalisée : permet de déplacer la fenêtre (glisser) et de
    l'agrandir/restaurer (double-clic), à la place de la barre native de Windows."""

    def __init__(self, fenetre, parent=None):
        super().__init__(parent)
        self._fenetre = fenetre
        self.setFixedHeight(28)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            poignee = self._fenetre.windowHandle()
            if poignee is not None:
                poignee.startSystemMove()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._fenetre.basculer_agrandir()
            return
        super().mouseDoubleClickEvent(event)


class FenetreInfo(SansTraces, QDialog):
    """Fenêtre générique de contenu textuel (utilisée pour "Info", "À propos" et les
    messages d'export/import), dans le même thème (carte de verre sombre, sans cadre
    natif) que la fenêtre principale : une `QMessageBox` native afficherait un fond
    blanc façon Windows, en rupture avec le reste de l'appli. `actions` : boutons
    supplémentaires optionnels [(libellé, fonction)], sur une ligne au-dessus de OK.
    `options` : cases à cocher optionnelles [(libellé, cochée, disponible, fonction(bool))],
    juste au-dessus des boutons."""

    def __init__(self, parent, texte: str, titre: str = "Fonctionnement de l'application",
                 actions=None, taille=(480, 560), options=None):
        super().__init__(parent)
        self.resize(*taille)
        self.setMinimumSize(*taille)
        layout_carte = construire_carte_themee(self, titre)

        contenu = QLabel(texte)
        contenu.setWordWrap(True)
        contenu.setAlignment(Qt.AlignmentFlag.AlignTop)
        contenu.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        zone.setFrameShape(QFrame.Shape.NoFrame)
        zone.setWidget(contenu)
        layout_carte.addWidget(zone, stretch=1)

        for libelle, coche, disponible, fonction in options or []:
            case = QCheckBox(libelle)
            case.setChecked(coche)
            case.setEnabled(disponible)
            if not disponible:
                case.setToolTip("Disponible uniquement dans l'application compilée (AideTek.exe).")
            case.toggled.connect(fonction)
            layout_carte.addWidget(case)

        if actions:
            ligne_actions = QHBoxLayout()
            for libelle, fonction in actions:
                bouton = QPushButton(libelle)
                bouton.setCursor(Qt.CursorShape.PointingHandCursor)
                bouton.clicked.connect(fonction)
                ligne_actions.addWidget(bouton)
            ligne_actions.addStretch()
            layout_carte.addLayout(ligne_actions)

        bouton_ok = QPushButton("OK")
        bouton_ok.setObjectName("boutonPrincipal")
        bouton_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_ok.clicked.connect(self.accept)
        ligne_bouton = QHBoxLayout()
        ligne_bouton.addStretch()
        ligne_bouton.addWidget(bouton_ok)
        layout_carte.addLayout(ligne_bouton)


class FenetreChoixImport(SansTraces, QDialog):
    """Choix des éléments à importer depuis une sauvegarde (une case par élément
    présent dans l'archive, toutes cochées par défaut), avec les avertissements utiles.
    Sert aussi de confirmation : rien n'est modifié tant qu'on n'a pas cliqué sur
    « Importer et redémarrer »."""

    def __init__(self, parent, contenus: dict, dossier_donnees: Path):
        super().__init__(parent)
        self.resize(480, 600)
        self.setMinimumSize(480, 600)
        layout_carte = construire_carte_themee(self, "Importer une sauvegarde")

        # Un chemin Windows n'a pas d'espace où revenir à la ligne : une espace de
        # largeur nulle après chaque « \ » autorise la coupure sans rien afficher de plus.
        chemin_coupable = str(dossier_donnees).replace("\\", "\\​")
        explication = QLabel(
            "Cochez ce que vous voulez récupérer. Chaque élément coché REMPLACE celui "
            "de cet ordinateur ; les éléments non cochés ne sont pas touchés.\n\n"
            "Par précaution, vos données actuelles remplacées sont d'abord copiées dans "
            f"un dossier « avant_import_… » à l'intérieur de :\n{chemin_coupable}\n\n"
            "L'application redémarre ensuite automatiquement."
        )
        explication.setWordWrap(True)
        layout_carte.addWidget(explication)

        self._cases = {}
        for cle, (_nom, libelle) in FICHIERS_DONNEES.items():
            if cle not in contenus:
                continue
            case = QCheckBox(libelle)
            case.setChecked(True)
            case.toggled.connect(self._actualiser_bouton)
            self._cases[cle] = case
            layout_carte.addWidget(case)

        if "coffre" in contenus:
            note_coffre = QLabel(
                "Le coffre importé s'ouvrira avec le mot de passe maître en vigueur au "
                "moment de l'export (celui de la personne qui l'a fait). Décochez-le si "
                "la sauvegarde vient d'un collègue."
            )
            note_coffre.setWordWrap(True)
            note_coffre.setStyleSheet("color: #A0AEC0; font-size: 12px;")
            layout_carte.addWidget(note_coffre)

        layout_carte.addStretch()

        ligne_boutons = QHBoxLayout()
        ligne_boutons.addStretch()
        bouton_annuler = QPushButton("Annuler")
        bouton_annuler.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_annuler.clicked.connect(self.reject)
        ligne_boutons.addWidget(bouton_annuler)
        self.bouton_importer = QPushButton("Importer et redémarrer")
        self.bouton_importer.setObjectName("boutonPrincipal")
        self.bouton_importer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_importer.clicked.connect(self.accept)
        ligne_boutons.addWidget(self.bouton_importer)
        layout_carte.addLayout(ligne_boutons)

    def _actualiser_bouton(self):
        self.bouton_importer.setEnabled(bool(self.cles_choisies()))

    def cles_choisies(self) -> list:
        return [cle for cle, case in self._cases.items() if case.isChecked()]


class FiltreRaccourciGlobal(QAbstractNativeEventFilter):
    """Intercepte le message Windows WM_HOTKEY du raccourci global (Ctrl+Alt+A,
    réservé par `enregistrer_raccourci_global`) parmi les messages natifs reçus par Qt.
    Doit être conservé en attribut : s'il est détruit, Qt appellerait un objet disparu."""

    def __init__(self, fonction):
        super().__init__()
        self._fonction = fonction

    def nativeEventFilter(self, type_evenement, message):
        if type_evenement == b"windows_generic_MSG" and est_message_raccourci(message):
            # Différé : on ne modifie pas les fenêtres depuis l'intérieur du filtre natif.
            QTimer.singleShot(0, self._fonction)
            return True, 0
        return False, 0


class ControleurDock(QObject):
    """Mode « dock » (à la façon du Dock de macOS, mais à gauche) : la fenêtre est rangée
    contre le bord gauche de l'écran principal, sur toute sa hauteur, et cachée ; elle
    glisse hors du bord quand la souris touche ce bord, et se range à nouveau :
    - quand la souris la quitte, si on l'a seulement survolée (pas cliquée) ;
    - quand on clique ailleurs, si on l'a activée (clic dedans pour taper, raccourci
      clavier) : on peut ainsi écrire sans devoir garder la souris dessus.
    « Épingler » la garde sortie. Rien ne se range tant qu'une fenêtre de dialogue, un
    menu ou un sélecteur de fichier est ouvert.

    Pas de crochet souris global (API Windows bas niveau) : un minuteur relit la position
    du curseur toutes les 100 ms, ce qui est négligeable pour le processeur."""

    INTERVALLE_MS = 100
    DELAI_RANGEMENT_MS = 400      # la souris doit être sortie depuis ce temps avant de ranger
    DUREE_ANIMATION_MS = 180

    def __init__(self, fenetre):
        super().__init__(fenetre)
        self._fenetre = fenetre
        self.actif = False
        self._sortie = False             # fenêtre sortie (visible) ou rangée (cachée)
        self._souris_entree = False      # la souris est passée dessus depuis la sortie
        self._hors_depuis_ms = 0
        self._geometrie_normale = None

        self._minuteur = QTimer(self)
        self._minuteur.setInterval(self.INTERVALLE_MS)
        self._minuteur.timeout.connect(self._surveiller)

        self._animation = QPropertyAnimation(fenetre, b"pos", self)
        self._animation.setDuration(self.DUREE_ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.finished.connect(self._fin_animation)
        self._rangement_en_cours = False

    # --- Activation du mode ------------------------------------------------------------

    def activer(self):
        """Passe en mode dock. La fenêtre est d'abord affichée sortie (pour voir où elle
        s'est rangée), puis se range d'elle-même selon les règles habituelles."""
        if self.actif:
            return
        self.actif = True
        self._geometrie_normale = self._fenetre.geometry()
        self._fenetre.setWindowFlags(self._fenetre.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._fenetre.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.sortir(animer=False)
        self._minuteur.start()

    def desactiver(self):
        """Revient à une fenêtre normale, à son ancienne position et taille."""
        if not self.actif:
            return
        self.actif = False
        self._minuteur.stop()
        self._animation.stop()
        self._fenetre.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        drapeaux = self._fenetre.windowFlags()
        if not self._fenetre.bouton_epingle.isChecked():
            drapeaux &= ~Qt.WindowType.WindowStaysOnTopHint
        self._fenetre.setWindowFlags(drapeaux)
        if self._geometrie_normale is not None:
            self._fenetre.setGeometry(self._geometrie_normale)
        self._sortie = False
        self._fenetre.showNormal()
        self._fenetre.raise_()
        self._fenetre.activateWindow()

    def demarrer_range(self):
        """Mode dock dès le lancement (démarrage avec Windows) : rien ne s'affiche avant
        que la souris touche le bord."""
        self.actif = True
        self._fenetre.setWindowFlags(self._fenetre.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._fenetre.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._sortie = False
        self._minuteur.start()

    # --- Sortie / rangement --------------------------------------------------------------

    def _geometrie(self) -> dict:
        ecran = QApplication.primaryScreen().availableGeometry()
        return geometrie_dock(ecran.left(), ecran.top(), ecran.height(),
                              self._fenetre.width(), MARGE_OMBRE)

    def est_sortie(self) -> bool:
        return self._sortie

    def sortir(self, activer: bool = False, animer: bool = True):
        geo = self._geometrie()
        self._rangement_en_cours = False
        self._souris_entree = False
        self._hors_depuis_ms = 0
        if not self._sortie:
            self._fenetre.setGeometry(geo["x_cache"] if animer else geo["x_visible"], geo["y"],
                                      self._fenetre.width(), geo["hauteur"])
            self._fenetre.show()
        self._sortie = True
        if animer:
            self._animer_vers(geo["x_visible"], geo["y"])
        else:
            self._animation.stop()
            self._fenetre.move(geo["x_visible"], geo["y"])
        if activer:
            self._fenetre.raise_()
            self._fenetre.activateWindow()

    def ranger(self):
        if not self._sortie:
            return
        geo = self._geometrie()
        self._sortie = False
        self._rangement_en_cours = True
        self._animer_vers(geo["x_cache"], self._fenetre.y())

    def _animer_vers(self, x: int, y: int):
        self._animation.stop()
        self._animation.setStartValue(self._fenetre.pos())
        self._animation.setEndValue(QPoint(x, y))
        self._animation.start()

    def _fin_animation(self):
        if self._rangement_en_cours and not self._sortie:
            self._rangement_en_cours = False
            self._fenetre.hide()

    # --- Surveillance -----------------------------------------------------------------

    def _rangement_bloque(self) -> bool:
        """Ne jamais ranger pendant un dialogue (Info, import, sélecteur de fichier
        natif...), un menu ouvert, ou si la fenêtre est épinglée."""
        return (
            self._fenetre.bouton_epingle.isChecked()
            or self._fenetre.dialogues_ouverts > 0
            or QApplication.activeModalWidget() is not None
            or QApplication.activePopupWidget() is not None
        )

    def _surveiller(self):
        if not self.actif:
            return
        position = QCursor.pos()
        ecran = QApplication.primaryScreen().availableGeometry()
        if not self._sortie:
            if souris_au_bord_gauche(position.x(), position.y(), ecran.left(), ecran.top(), ecran.height()):
                self.sortir()
            return

        if self._fenetre.frameGeometry().contains(position):
            self._souris_entree = True
            self._hors_depuis_ms = 0
            return
        if self._rangement_bloque():
            self._hors_depuis_ms = 0
            return
        if self._fenetre.isActiveWindow():
            return  # activée (on y tape) : elle se range quand on clique ailleurs
        if self._souris_entree:
            self._hors_depuis_ms += self.INTERVALLE_MS
            if self._hors_depuis_ms >= self.DELAI_RANGEMENT_MS:
                self.ranger()

    def sur_desactivation(self):
        """Appelé quand la fenêtre perd le focus (clic dans une autre application)."""
        if not (self.actif and self._sortie) or self._rangement_bloque():
            return
        if self._fenetre.frameGeometry().contains(QCursor.pos()):
            return  # la souris est encore dessus : la règle du survol prendra le relais
        self.ranger()


class FenetrePrincipale(SansTraces, QMainWindow):
    """Fenêtre principale : un unique panneau de verre translucide aux coins
    arrondis, sans cadre natif, avec des boutons de fenêtre façon macOS."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Console d'aide techniciens")
        self.setMinimumSize(560, 500)
        self.resize(660, 800)

        # Fenêtre sans cadre natif, avec fond réellement transparent pour ne
        # laisser apparaître que la forme arrondie de la carte de verre.
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._geometrie_avant_agrandissement = None
        # Nombre de fenêtres de dialogue ouvertes (Info, messages...) : le mode dock ne
        # range jamais la fenêtre tant qu'il y en a une (voir `_dialogue`).
        self.dialogues_ouverts = 0
        self.preferences = charger_preferences()
        self._icone_zone_notif = None
        self._serveur_instance = None
        self._filtre_raccourci = None
        self._raccourci_actif = False
        # Le rond rouge range l'appli (près de l'horloge) au lieu de la fermer ; seul
        # « Quitter » (ou un arrêt de Windows, un redémarrage après import) met ce
        # drapeau à vrai et laisse closeEvent fermer réellement la fenêtre.
        self._quitter_vraiment = False
        self._bulle_rangement_montree = False

        fond = FondRedimensionnable(self)
        fond.setObjectName("fondApp")
        self.setCentralWidget(fond)

        layout_fond = QVBoxLayout(fond)
        layout_fond.setContentsMargins(MARGE_OMBRE, MARGE_OMBRE, MARGE_OMBRE, MARGE_OMBRE)

        carte = QFrame()
        carte.setObjectName("cartePrincipale")
        # Pointeur explicite : sans cela, la carte héritait de la double flèche de
        # redimensionnement du fond quand la souris y entrait vite depuis un bord.
        carte.setCursor(Qt.CursorShape.ArrowCursor)
        layout_fond.addWidget(carte)

        ombre = QGraphicsDropShadowEffect(carte)
        ombre.setBlurRadius(45)
        ombre.setOffset(0, 12)
        ombre.setColor(QColor(24, 30, 44, 90))
        carte.setGraphicsEffect(ombre)

        layout_carte = QVBoxLayout(carte)
        layout_carte.setContentsMargins(22, 6, 22, 20)
        layout_carte.setSpacing(10)

        # Barre de titre personnalisée avec les boutons façon macOS
        barre_titre = BarreDeTitre(self)
        layout_barre = QHBoxLayout(barre_titre)
        layout_barre.setContentsMargins(0, 0, 0, 0)
        layout_barre.setSpacing(8)

        self.bouton_fermer = QPushButton("×")
        self.bouton_fermer.setObjectName("pointFermer")
        self.bouton_reduire = QPushButton("–")
        self.bouton_reduire.setObjectName("pointReduire")
        self.bouton_agrandir = QPushButton("+")
        self.bouton_agrandir.setObjectName("pointAgrandir")

        for point in (self.bouton_fermer, self.bouton_reduire, self.bouton_agrandir):
            point.setFixedSize(14, 14)
            point.setCursor(Qt.CursorShape.PointingHandCursor)

        # Bouton "Épingler" : garde la fenêtre au premier plan (au-dessus des autres
        # fenêtres) même quand on clique ailleurs, pratique pour la consulter en
        # travaillant dans une autre application. À gauche de la barre, séparé des
        # boutons de fenêtre façon macOS à droite.
        self.bouton_epingle = QPushButton("Épingler")
        self.bouton_epingle.setObjectName("boutonEpingle")
        self.bouton_epingle.setCheckable(True)
        self.bouton_epingle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_epingle.setToolTip("Garder la fenêtre au premier plan")
        self.bouton_epingle.toggled.connect(self._basculer_premier_plan)

        # Indicateur global de sauvegarde (Notes + Phrases types), juste après "Épingler" :
        # reflète en temps réel si tout est écrit sur le disque ou si une sauvegarde est en
        # attente (voir `NotesWidget.etatModifie`/`PhrasesWidget.etatModifie`, connectés plus
        # bas une fois ces widgets construits). L'infobulle indique l'emplacement exact.
        self.label_sauvegarde = QLabel("")
        self.label_sauvegarde.setObjectName("statutSauvegarde")
        self.label_sauvegarde.setToolTip(
            "Notes, phrases types et coffre-fort enregistrés automatiquement dans :\n"
            + str(_dossier_sauvegarde())
        )
        self._etats_sauvegarde = {"notes": False, "phrases": False, "coffre": False}
        self._mettre_a_jour_indicateur_sauvegarde()

        # Bouton "Info" : ouvre une fenêtre explicative sur le fonctionnement de l'appli
        # (modules disponibles, sauvegarde automatique...). Même style bordé/transparent
        # que "Épingler" (objectName partagé), mais pas d'état bascule : chaque clic
        # rouvre simplement la fenêtre. À droite, juste avant les boutons de fenêtre.
        self.bouton_info = QPushButton("Info")
        self.bouton_info.setObjectName("boutonEpingle")
        self.bouton_info.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_info.setToolTip("Fonctionnement de l'application")
        self.bouton_info.clicked.connect(self._afficher_info)

        # Bouton "À propos" : identité de l'appli (nom, version, technologies). Même
        # style que "Info", juste après lui, avant les boutons de fenêtre.
        self.bouton_a_propos = QPushButton("À propos")
        self.bouton_a_propos.setObjectName("boutonEpingle")
        self.bouton_a_propos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_a_propos.setToolTip("À propos de l'application")
        self.bouton_a_propos.clicked.connect(self._afficher_a_propos)

        # Boutons alignés à droite, dans l'ordre habituel de Windows (réduire, agrandir, fermer)
        layout_barre.addWidget(self.bouton_epingle)
        layout_barre.addWidget(self.label_sauvegarde)
        layout_barre.addStretch()
        layout_barre.addWidget(self.bouton_info)
        layout_barre.addWidget(self.bouton_a_propos)
        layout_barre.addWidget(self.bouton_reduire)
        layout_barre.addWidget(self.bouton_agrandir)
        layout_barre.addWidget(self.bouton_fermer)

        self.bouton_fermer.clicked.connect(self.close)
        self.bouton_reduire.clicked.connect(self.showMinimized)
        self.bouton_agrandir.clicked.connect(self.basculer_agrandir)

        layout_carte.addWidget(barre_titre)

        entete = QLabel("Console d'aide techniciens")
        entete.setObjectName("enteteApp")
        entete.setAlignment(Qt.AlignmentFlag.AlignCenter)
        entete.setWordWrap(True)
        layout_carte.addWidget(entete)

        # Menu principal : deux pilules de trois boutons, que l'utilisateur réorganise en
        # les faisant glisser. L'ordre affiché est indépendant des numéros de page, qui
        # suivent toujours l'ordre de MODULES (et celui des `addWidget` plus bas).
        self.navigation = BarreNavigation(MODULES, self.preferences["ordre_menu"])
        self.navigation.ordreModifie.connect(self._sur_ordre_menu)
        layout_carte.addWidget(self.navigation)

        # Le groupe de boutons doit être conservé en attribut pour ne pas être détruit par Python
        self._groupe_segments = QButtonGroup(self)
        self._groupe_segments.setExclusive(True)
        for index, (cle, _libelle) in enumerate(MODULES):
            self._groupe_segments.addButton(self.navigation.boutons[cle], index)
        self._groupe_segments.idClicked.connect(self._changer_page)

        widget_phrases = PhrasesWidget()
        widget_notes = NotesWidget()
        widget_coffre = CoffreFortWidget()
        widget_phrases.etatModifie.connect(lambda modifie: self._sur_etat_sauvegarde("phrases", modifie))
        widget_notes.etatModifie.connect(lambda modifie: self._sur_etat_sauvegarde("notes", modifie))
        widget_coffre.etatModifie.connect(lambda modifie: self._sur_etat_sauvegarde("coffre", modifie))
        # Widgets qui écrivent sur le disque : forcés à tout enregistrer avant un export
        # ou un import (voir `_enregistrer_tout`).
        self._widgets_persistants = (widget_notes, widget_phrases, widget_coffre)

        # Compteur -> Phrases types : les résultats du compteur remplissent les espaces
        # réservés du composeur, puis on bascule sur l'onglet Phrases types.
        widget_compteur = CompteurWidget()
        widget_compteur.envoyerVersPhrases.connect(
            lambda valeurs: self._envoyer_vers_phrases(widget_phrases, valeurs)
        )

        self.pages = QStackedWidget()
        self.pages.addWidget(self._avec_defilement(IMCWidget()))
        self.pages.addWidget(self._avec_defilement(widget_compteur))
        self.pages.addWidget(self._avec_defilement(widget_phrases))
        self.pages.addWidget(self._avec_defilement(widget_notes))
        self.pages.addWidget(self._avec_defilement(NomsDocumentsWidget()))
        self.pages.addWidget(self._avec_defilement(widget_coffre))
        layout_carte.addWidget(self.pages)

        # L'appli s'ouvre sur la première bulle du menu, selon l'ordre choisi par
        # l'utilisateur (demande du 2026-12-15).
        premier_bouton = self.navigation.boutons[self.navigation.ordre[0]]
        premier_bouton.setChecked(True)
        self._changer_page(self._groupe_segments.id(premier_bouton))

        # Poignée de redimensionnement visible et fiable, en plus des bords invisibles.
        # Le numéro de version est affiché discrètement à côté, pour distinguer les
        # copies de l'exécutable si plusieurs versions finissent par circuler.
        ligne_redim = QHBoxLayout()
        label_version = QLabel(f"v{VERSION}")
        label_version.setObjectName("labelVersion")
        ligne_redim.addWidget(label_version)
        ligne_redim.addStretch()
        poignee_redim = PoigneeRedimensionnement(carte)
        poignee_redim.setFixedSize(16, 16)
        ligne_redim.addWidget(poignee_redim)
        layout_carte.addLayout(ligne_redim)

        self.dock = ControleurDock(self)
        self.setWindowIcon(QIcon(str(chemin_ressource("icone.ico"))))

    # --- Intégration Windows : icône, raccourci, instance unique, dock ---------------------

    def installer_integration(self, serveur_instance: QLocalServer | None, lancement_auto: bool):
        """Branche tout ce qui dépend du système (appelé par `main()`, pas par le
        constructeur : les scripts de test créent la fenêtre sans tout cela)."""
        self._serveur_instance = serveur_instance
        if serveur_instance is not None:
            serveur_instance.newConnection.connect(self._sur_autre_instance)

        self._raccourci_actif = enregistrer_raccourci_global()
        if self._raccourci_actif:
            self._filtre_raccourci = FiltreRaccourciGlobal(self.basculer_affichage)
            QApplication.instance().installNativeEventFilter(self._filtre_raccourci)
        QApplication.instance().aboutToQuit.connect(liberer_raccourci_global)
        # Arrêt ou fermeture de session Windows : on enregistre et on laisse vraiment
        # fermer (sinon le rond rouge « rangé » empêcherait Windows de s'éteindre).
        QApplication.instance().commitDataRequest.connect(self._sur_fin_de_session)

        if QSystemTrayIcon.isSystemTrayAvailable():
            self._installer_icone_zone_notif()

        # Option « démarrer avec Windows » active mais exe déplacé/mis à jour : on la
        # remet à jour sur l'emplacement actuel.
        if demarrage_auto_disponible():
            reparer_demarrage_auto(sys.executable)

        if self.preferences["mode_dock"]:
            if lancement_auto:
                self.dock.demarrer_range()
            else:
                self.dock.activer()
        elif lancement_auto:
            self.showMinimized()
        else:
            self.show()

    def _installer_icone_zone_notif(self):
        """Icône près de l'horloge : clic = afficher/ranger, clic droit = menu."""
        icone = QSystemTrayIcon(self.windowIcon(), self)
        icone.setToolTip(
            "Console d'aide techniciens"
            + (f" — {LIBELLE_RACCOURCI} pour afficher" if self._raccourci_actif else "")
        )
        menu = QMenu(self)
        action_afficher = QAction("Afficher / ranger", menu)
        action_afficher.triggered.connect(self.basculer_affichage)
        menu.addAction(action_afficher)
        menu.addSeparator()
        self._action_dock = QAction("Mode dock (bord gauche de l'écran)", menu, checkable=True)
        self._action_dock.setChecked(self.preferences["mode_dock"])
        self._action_dock.toggled.connect(self._definir_mode_dock)
        menu.addAction(self._action_dock)
        self._action_demarrage = QAction("Démarrer avec Windows", menu, checkable=True)
        self._action_demarrage.setEnabled(demarrage_auto_disponible())
        self._action_demarrage.setChecked(lire_demarrage_auto() is not None)
        self._action_demarrage.toggled.connect(self._definir_demarrage_auto)
        menu.addAction(self._action_demarrage)
        menu.addSeparator()
        action_quitter = QAction("Quitter", menu)
        action_quitter.triggered.connect(self.quitter)
        menu.addAction(action_quitter)
        icone.setContextMenu(menu)
        icone.activated.connect(self._sur_clic_icone)
        icone.show()
        self._icone_zone_notif = icone

    def _sur_clic_icone(self, raison):
        if raison == QSystemTrayIcon.ActivationReason.Trigger:
            self.basculer_affichage()

    def _sur_autre_instance(self):
        """Un second lancement d'AideTek envoie un message à cette instance :
        « afficher » (double-clic sur l'exe alors qu'il tourne déjà) ou « quitter »
        (`AideTek.exe --quitter`, utilisé pour fermer proprement avant une mise à jour)."""
        connexion = self._serveur_instance.nextPendingConnection()
        if connexion is None:
            return
        etat = {"traite": False}

        def traiter():
            if etat["traite"]:
                return
            message = bytes(connexion.readAll())
            if not message and connexion.state() == QLocalSocket.LocalSocketState.ConnectedState:
                return  # rien reçu pour l'instant : on attend la suite
            etat["traite"] = True
            if message.strip() == MESSAGE_QUITTER:
                self.quitter()
            else:
                self.afficher()

        connexion.readyRead.connect(traiter)
        connexion.disconnected.connect(traiter)
        connexion.disconnected.connect(connexion.deleteLater)
        traiter()

    def quitter(self):
        """Ferme vraiment l'application (menu « Quitter » de l'icône près de l'horloge)."""
        self._enregistrer_tout()
        self._quitter_vraiment = True
        QApplication.instance().quit()

    def _sur_fin_de_session(self, _gestionnaire):
        self._enregistrer_tout()
        self._quitter_vraiment = True

    def _ranger_pres_de_l_horloge(self):
        """Rond rouge : l'appli disparaît de l'écran mais continue de tourner (raccourci,
        dock, icône près de l'horloge restent disponibles)."""
        if self.dock.actif:
            self.dock.ranger()
        else:
            self.hide()
        if not self._bulle_rangement_montree and self._icone_zone_notif is not None:
            self._bulle_rangement_montree = True
            raccourci = f" ou {LIBELLE_RACCOURCI}" if self._raccourci_actif else ""
            self._icone_zone_notif.showMessage(
                "AideTek reste ouvert",
                f"Cliquez sur cette icône{raccourci} pour le retrouver. "
                "Pour le fermer : clic droit sur l'icône, puis « Quitter ».",
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )

    def afficher(self):
        if self.dock.actif:
            self.dock.sortir(activer=True)
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def basculer_affichage(self):
        """Raccourci clavier / clic sur l'icône : affiche l'appli, ou la range si elle est
        déjà au premier plan."""
        if self.dock.actif:
            if self.dock.est_sortie():
                self.dock.ranger()
            else:
                self.dock.sortir(activer=True)
        elif self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            self.showMinimized()
        else:
            self.afficher()

    def _definir_mode_dock(self, actif: bool):
        if actif == self.preferences["mode_dock"]:
            return
        self.preferences["mode_dock"] = actif
        enregistrer_preferences(self.preferences)
        self._synchroniser_action(getattr(self, "_action_dock", None), actif)
        # Piège (blocage signalé le 2026-12-04) : activer/désactiver le dock change les
        # drapeaux de la fenêtre (premier plan), ce qui oblige Windows à la recréer. Si la
        # fenêtre Info (modale) est ouverte à ce moment-là, elle perd son lien avec la
        # fenêtre principale et se retrouve DERRIÈRE elle, invisible, tout en bloquant
        # l'appli. On attend donc que tout dialogue soit fermé pour appliquer le changement.
        if self.dialogues_ouverts > 0 or QApplication.activeModalWidget() is not None:
            return  # appliqué par _appliquer_mode_dock à la fermeture du dialogue
        self._appliquer_mode_dock()

    def _appliquer_mode_dock(self):
        """Met le dock dans l'état enregistré dans les préférences (s'il ne l'est pas déjà)."""
        if self.dialogues_ouverts > 0 or QApplication.activeModalWidget() is not None:
            return
        if self.preferences["mode_dock"] and not self.dock.actif:
            self.dock.activer()
        elif not self.preferences["mode_dock"] and self.dock.actif:
            self.dock.desactiver()

    def _definir_demarrage_auto(self, actif: bool):
        if not demarrage_auto_disponible():
            return
        if not definir_demarrage_auto(actif, sys.executable):
            self._message("Option indisponible", "Windows a refusé de modifier le démarrage automatique.")
        self._synchroniser_action(getattr(self, "_action_demarrage", None), lire_demarrage_auto() is not None)

    @staticmethod
    def _synchroniser_action(action, coche: bool):
        if action is not None and action.isChecked() != coche:
            action.blockSignals(True)
            action.setChecked(coche)
            action.blockSignals(False)

    @contextmanager
    def _dialogue(self):
        """Encadre l'ouverture d'une fenêtre de dialogue : le mode dock ne range pas la
        fenêtre principale pendant ce temps (même pour un sélecteur de fichier natif de
        Windows, que Qt ne voit pas comme une fenêtre modale)."""
        self.dialogues_ouverts += 1
        try:
            yield
        finally:
            self.dialogues_ouverts -= 1
            if self.dialogues_ouverts == 0:
                # Une option « Mode dock » cochée dans la fenêtre Info s'applique
                # maintenant (différé : la fenêtre de dialogue doit être fermée).
                QTimer.singleShot(0, self._appliquer_mode_dock)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            # Petit délai : laisse le temps à un dialogue ou un menu qui s'ouvre de
            # devenir la fenêtre active avant de décider de ranger.
            QTimer.singleShot(150, self.dock.sur_desactivation)

    def closeEvent(self, event):
        # Depuis la 1.15.4 (demande de l'utilisateur, après une appli « disparue » fermée
        # par erreur) : le rond rouge range l'appli près de l'horloge au lieu de la
        # fermer. Sans icône près de l'horloge (indisponible, ou scripts de test), on
        # ne peut pas la retrouver : elle se ferme alors vraiment, comme avant.
        # Attention : en Qt 6, QApplication.quit() envoie aussi un closeEvent à la
        # fenêtre ; tout appel à quit() doit donc d'abord mettre _quitter_vraiment à vrai.
        if not self._quitter_vraiment and self._icone_zone_notif is not None:
            event.ignore()
            self._ranger_pres_de_l_horloge()
            return
        super().closeEvent(event)
        QApplication.instance().quit()

    def _changer_page(self, index: int):
        """Change le module affiché selon le bouton du sélecteur cliqué."""
        self.pages.setCurrentIndex(index)

    def _sur_ordre_menu(self, ordre: list):
        self.preferences["ordre_menu"] = ordre
        enregistrer_preferences(self.preferences)

    def _envoyer_vers_phrases(self, widget_phrases, valeurs: dict):
        """Transmet les résultats du Compteur au composeur de Phrases types, puis affiche
        cet onglet remonté tout en haut (là où se trouve le commentaire composé)."""
        widget_phrases.recevoir_valeurs_compteur(valeurs)
        index_phrases = 2
        self._groupe_segments.button(index_phrases).setChecked(True)
        self._changer_page(index_phrases)
        self.pages.widget(index_phrases).verticalScrollBar().setValue(0)

    def _afficher_info(self):
        """Fenêtre explicative : modules disponibles et fonctionnement de la sauvegarde
        automatique. Le chemin est recalculé à chaque clic (jamais figé au démarrage),
        au cas où %APPDATA% différerait d'une session Windows à l'autre."""
        # Espace de largeur nulle après chaque « \\ » : autorise le retour à la ligne dans
        # un chemin long, qui sinon élargissait tout le texte.
        chemin = str(_dossier_sauvegarde()).replace("\\", "\\\u200b")
        texte = (
            f"Console d'aide techniciens — v{VERSION}\n\n"
            "Application 100% locale, sans connexion internet requise.\n\n"
            "Modules disponibles :\n"
            "• IMC — calcul automatique de l'indice de masse corporelle.\n"
            "• Compteur d'observance — calcule les heures d'utilisation réelles par jour "
            "à partir de deux relevés de compteur.\n"
            "• Phrases types — bibliothèque de phrases-modèles organisée par "
            "catégorie, avec un composeur pour cocher plusieurs phrases et assembler "
            "un commentaire complet, prêt à copier.\n"
            "• Notes — bloc-notes multiple, avec correcteur orthographique et "
            "vérifications de grammaire/typographie.\n"
            "• Nom docs — aide-mémoire figé pour renommer les captures de documents "
            "prises au domicile des patients (préfixe + nom/prénom, ± année/date).\n"
            "• Coffre fort — stockage chiffré (AES-256) de texte sensible (mots de "
            "passe, codes...), protégé par un mot de passe maître unique que vous "
            "choisissez à la première ouverture. Aucune récupération possible en cas "
            "d'oubli : notez-le en lieu sûr, en dehors de cet ordinateur.\n\n"
            "Sauvegarde automatique :\n"
            "Les Notes, les Phrases types et le Coffre fort sont enregistrés "
            "automatiquement sur cet ordinateur quelques instants après votre dernière "
            "modification (le Coffre fort uniquement pendant qu'il est déverrouillé, et "
            "toujours sous forme chiffrée). L'indicateur « ✓ Sauvegardé » / "
            "« Enregistrement… », à côté du bouton Épingler, reflète cet état en temps réel.\n\n"
            f"Elles sont stockées dans :\n{chemin}\n\n"
            "Ce dossier est propre à CET ordinateur et à VOTRE compte Windows. Si "
            "l'exécutable est partagé avec d'autres personnes (clé USB, Google Drive...), "
            "chacune aura ses propres notes et phrases, indépendantes des vôtres — rien "
            "n'est synchronisé entre les postes. En revanche, remplacer ou déplacer le "
            "dossier AideTek (mise à jour) sur VOTRE poste ne fait jamais perdre vos "
            "données : elles ne sont pas stockées à côté de l'application.\n\n"
            "Exporter / importer :\n"
            "« Exporter mes données » crée un seul fichier .zip (notes, phrases types et "
            "coffre fort, ce dernier toujours chiffré) à garder en lieu sûr, par exemple "
            "avant un changement de PC. « Importer » le recharge sur cet ordinateur, ou "
            "sur celui d'un collègue (pour partager votre bibliothèque de phrases, par "
            "exemple : on choisit ce qu'on récupère)."
        )
        texte += (
            "\n\nAffichage :\n"
            "• Menu : faites glisser un bouton du menu pour le changer de place, l'ordre "
            "est conservé et l'application s'ouvre sur le premier. Clic droit sur le menu pour revenir à l'ordre d'origine.\n"
            f"• {LIBELLE_RACCOURCI} affiche ou range l'application depuis n'importe où "
            "(aussi en cliquant sur son icône près de l'horloge, clic droit pour le menu).\n"
            "• Le rond rouge range l'application sans la fermer : elle reste disponible "
            "près de l'horloge. Pour la fermer vraiment : clic droit sur l'icône, « Quitter ».\n"
            "• Mode dock : l'application se range contre le bord gauche de l'écran et "
            "apparaît quand la souris touche ce bord. Survolée, elle se range dès que la "
            "souris la quitte ; si vous cliquez dedans pour écrire, elle reste jusqu'à ce "
            "que vous cliquiez ailleurs. « Épingler » la garde sortie.\n"
            "• Démarrer avec Windows : l'application se lance à l'ouverture de session "
            "(déjà rangée si le mode dock est actif)."
        )
        options = [
            ("Mode dock (bord gauche de l'écran)", self.preferences["mode_dock"], True,
             self._definir_mode_dock),
            ("Démarrer avec Windows", lire_demarrage_auto() is not None, demarrage_auto_disponible(),
             self._definir_demarrage_auto),
        ]
        with self._dialogue():
            self._fenetre_info = FenetreInfo(self, texte, actions=[
                ("Exporter mes données…", self._exporter_donnees),
                ("Importer…", self._importer_donnees),
            ], options=options)
            self._fenetre_info.exec()

    def _afficher_a_propos(self):
        """Fenêtre "À propos" : identité de l'application (nom, version, objet,
        technologies utilisées) — complémentaire du bouton "Info", qui détaille plutôt
        le fonctionnement (modules, sauvegarde). Même fenêtre thémée (`FenetreInfo`)."""
        texte = (
            f"Console d'aide techniciens\nVersion {VERSION}\n"
            "Créée par Thierry « T-tøø », avec l'aide de Claude (Anthropic).\n\n"
            "Application de bureau pour le suivi de l'observance et de la santé : "
            "calculateurs (IMC, observance PPC), bibliothèque de phrases types pour les "
            "comptes-rendus, notes, aide-mémoire de nommage des documents, et "
            "coffre-fort chiffré pour les informations sensibles.\n\n"
            "Développée avec Python et PyQt6, compilée en exécutable Windows "
            "autonome avec PyInstaller.\n\n"
            "Application 100% locale : aucune connexion internet n'est requise ni "
            "utilisée pour son fonctionnement. Toutes les données restent sur cet "
            "ordinateur (voir le bouton Info pour le détail de la sauvegarde).\n\n"
            "🙂 PS : l'IAH de cette IA est de 0/h — probablement la seule d'entre nous "
            "deux à avoir une observance parfaite."
        )
        with self._dialogue():
            FenetreInfo(self, texte, titre="À propos").exec()

    def _message(self, titre: str, texte: str):
        """Petit message dans le thème de l'appli (plutôt qu'une QMessageBox blanche)."""
        with self._dialogue():
            FenetreInfo(self, texte, titre=titre, taille=(440, 300)).exec()

    def _enregistrer_tout(self):
        """Écrit immédiatement toute modification encore en attente (délai de 500ms
        des Notes, Phrases types et du Coffre déverrouillé)."""
        for widget in self._widgets_persistants:
            widget.enregistrer_maintenant()

    def _exporter_donnees(self):
        """Exporte Notes, Phrases types et Coffre fort (chiffré) dans un fichier .zip
        choisi par l'utilisateur."""
        self._enregistrer_tout()
        nom_defaut = f"AideTek_sauvegarde_{datetime.now():%Y-%m-%d}.zip"
        chemin, _filtre = QFileDialog.getSaveFileName(
            self, "Exporter mes données", str(Path.home() / "Documents" / nom_defaut),
            "Sauvegarde AideTek (*.zip)",
        )
        if not chemin:
            return
        chemin = Path(chemin)
        if chemin.suffix.lower() != ".zip":
            chemin = chemin.with_suffix(".zip")
        try:
            exportes = exporter(_dossier_sauvegarde(), chemin, VERSION)
        except OSError as erreur:
            self._message("Export impossible", f"Le fichier n'a pas pu être écrit :\n{erreur}")
            return
        if not exportes:
            self._message("Rien à exporter", "Aucune donnée n'est encore enregistrée sur cet ordinateur.")
            return
        liste = "\n".join(f"• {FICHIERS_DONNEES[cle][1]}" for cle in exportes)
        self._message(
            "Export terminé",
            f"Sauvegarde créée :\n{chemin}\n\nContenu :\n{liste}\n\n"
            "Gardez ce fichier en lieu sûr (clé USB, Drive...). Le coffre fort y reste chiffré.",
        )

    def _importer_donnees(self):
        """Importe tout ou partie d'une sauvegarde .zip, puis redémarre l'application
        pour que chaque onglet recharge ses données depuis le disque."""
        chemin, _filtre = QFileDialog.getOpenFileName(
            self, "Importer une sauvegarde", str(Path.home() / "Documents"),
            "Sauvegarde AideTek (*.zip)",
        )
        if not chemin:
            return
        try:
            contenus = lire_archive(Path(chemin))
        except ErreurArchive as erreur:
            self._message("Import impossible", str(erreur))
            return

        choix = FenetreChoixImport(self, contenus, _dossier_sauvegarde())
        if choix.exec() != QDialog.DialogCode.Accepted or not choix.cles_choisies():
            return

        # Toute frappe en attente est écrite AVANT l'import (pour que la copie de
        # sécurité « avant_import_… » soit complète). Ensuite, plus rien ne doit
        # réécrire les anciennes données par-dessus les nouvelles : on redémarre
        # aussitôt, sans repasser par la boucle d'événements.
        self._enregistrer_tout()
        try:
            importer(contenus, choix.cles_choisies(), _dossier_sauvegarde())
        except OSError as erreur:
            self._message("Import impossible", f"Les fichiers n'ont pas pu être écrits :\n{erreur}")
            return
        self._redemarrer()

    def _redemarrer(self):
        """Relance l'application puis ferme celle-ci. PYINSTALLER_RESET_ENVIRONMENT=1 était
        indispensable avec l'ancien exe « un seul fichier » (sans lui, le nouveau processus
        se croyait l'enfant de l'actuel et réutilisait son dossier temporaire, supprimé à
        la fermeture) ; inoffensif avec la version dossier actuelle, gardé par sécurité si
        l'on revenait un jour à un seul fichier."""
        # Sans « --demarrage » : après un import, l'appli doit réapparaître normalement,
        # même si cette instance-ci avait été lancée automatiquement avec Windows.
        arguments_utiles = [a for a in sys.argv[1:] if a != ARGUMENT_DEMARRAGE]
        if getattr(sys, "frozen", False):
            programme, arguments = sys.executable, arguments_utiles
        else:
            programme, arguments = sys.executable, [str(Path(__file__).resolve())] + arguments_utiles
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        # La nouvelle instance doit pouvoir prendre la place de celle-ci tout de suite :
        # on libère le canal d'instance unique et le raccourci clavier AVANT de la lancer
        # (sinon elle croirait AideTek déjà ouvert et s'arrêterait aussitôt).
        if self._serveur_instance is not None:
            self._serveur_instance.close()
        liberer_raccourci_global()
        QProcess.startDetached(programme, arguments)
        self._quitter_vraiment = True
        QApplication.instance().quit()

    def _sur_etat_sauvegarde(self, cle: str, modifie: bool):
        self._etats_sauvegarde[cle] = modifie
        self._mettre_a_jour_indicateur_sauvegarde()

    def _mettre_a_jour_indicateur_sauvegarde(self):
        """Un seul indicateur global pour Notes et Phrases types : "Sauvegardé" si les
        deux ont écrit leur dernier changement sur le disque, "Enregistrement…" si l'un
        des deux a une modification en attente (frappe encore dans le délai de 500ms)."""
        if any(self._etats_sauvegarde.values()):
            self.label_sauvegarde.setText("Enregistrement…")
        else:
            self.label_sauvegarde.setText("✓ Sauvegardé")

    def _basculer_premier_plan(self, actif: bool):
        """Active/désactive le maintien de la fenêtre au premier plan (au-dessus des
        autres fenêtres). Modifier les windowFlags impose de recacher/réafficher la
        fenêtre pour que Windows prenne le changement en compte (sinon la fenêtre
        reste invisible) ; on restaure ensuite le focus dessus. En mode dock, la fenêtre
        est déjà au premier plan : « Épingler » sert alors seulement à l'empêcher de se
        ranger (lu par `ControleurDock`), sans toucher aux drapeaux."""
        if self.dock.actif:
            return
        if actif:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()

    def basculer_agrandir(self):
        """Agrandit la fenêtre à l'espace disponible de l'écran, ou la restaure.

        On évite volontairement le showMaximized() natif de Qt : combiné à une
        fenêtre sans cadre et translucide, il provoque un débordement sous Windows
        (la fenêtre déborde de l'écran/de la barre des tâches).
        """
        if self._geometrie_avant_agrandissement is None:
            self._geometrie_avant_agrandissement = self.geometry()
            self.setGeometry(self.screen().availableGeometry())
        else:
            self.setGeometry(self._geometrie_avant_agrandissement)
            self._geometrie_avant_agrandissement = None

    @staticmethod
    def _avec_defilement(widget):
        """Place un widget dans une zone de défilement pour qu'aucun contenu ne soit
        jamais coupé, même si la fenêtre est réduite en dessous de la taille de son contenu."""
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        zone.setFrameShape(QFrame.Shape.NoFrame)
        zone.setWidget(widget)
        return zone


def _envoyer_a_l_instance(message: bytes) -> bool:
    """Envoie un message à l'AideTek déjà ouvert. Renvoie False s'il n'y en a pas."""
    socket = QLocalSocket()
    socket.connectToServer(NOM_INSTANCE_UNIQUE)
    if not socket.waitForConnected(500):
        return False
    socket.write(message)
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def _prendre_instance_unique() -> QLocalServer | None:
    """Garantit une seule instance d'AideTek. Si une instance tourne déjà, elle reçoit
    un message (elle s'affiche) et la fonction renvoie None : le nouveau lancement doit
    alors s'arrêter. Sinon, renvoie le serveur local qui représente cette instance."""
    if _envoyer_a_l_instance(b"afficher"):
        return None
    # Aucune instance ne répond : un éventuel canal resté d'un plantage est nettoyé.
    QLocalServer.removeServer(NOM_INSTANCE_UNIQUE)
    serveur = QLocalServer()
    serveur.listen(NOM_INSTANCE_UNIQUE)
    return serveur


def main():
    application = QApplication(sys.argv)
    application.setStyleSheet(FEUILLE_DE_STYLE)

    # « AideTek.exe --quitter » : ferme proprement l'instance ouverte (données
    # enregistrées), puis s'arrête sans rien ouvrir. Sert avant une mise à jour.
    if ARGUMENT_QUITTER in sys.argv:
        _envoyer_a_l_instance(MESSAGE_QUITTER)
        sys.exit(0)

    serveur = _prendre_instance_unique()
    if serveur is None:
        sys.exit(0)

    fenetre = FenetrePrincipale()
    fenetre.installer_integration(serveur, lancement_auto=ARGUMENT_DEMARRAGE in sys.argv)

    sys.exit(application.exec())


if __name__ == "__main__":
    main()
