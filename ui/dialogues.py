"""
Fenêtres de dialogue dans le thème de l'application (carte sombre, sans cadre natif).
Remplacent QMessageBox et QInputDialog, qui s'affichent en blanc façon Windows.
"""
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

LARGEUR = 440


class SansTraces:
    """À placer avant QMainWindow/QDialog : redessine toute la fenêtre à chaque
    rafraîchissement au lieu des seules zones modifiées.

    Avec un affichage Windows agrandi (125 %...), Qt arrondit ces zones au pixel et, à
    cause de l'ombre portée de la carte, oubliait des lignes : points orange après un
    déplacement de bouton, ligne fantôme sous une page défilée, bord d'un bouton survolé.

    update() est appelé pendant le traitement de la demande de rafraîchissement : il
    agrandit la zone de celle en cours et n'en provoque pas de nouvelle (pas de boucle,
    vérifié)."""

    def event(self, evenement):
        if evenement.type() == QEvent.Type.UpdateRequest:
            self.update()
        return super().event(evenement)


class _Dialogue(SansTraces, QDialog):
    pass


class BarreDeplacementSimple(QWidget):
    """Zone de déplacement minimale (glisser pour déplacer, sans agrandir/réduire) pour
    une fenêtre secondaire sans cadre natif, comme `FenetreInfo`."""

    def __init__(self, fenetre, parent=None):
        super().__init__(parent)
        self._fenetre = fenetre
        self.setFixedHeight(20)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            poignee = self._fenetre.windowHandle()
            if poignee is not None:
                poignee.startSystemMove()
                return
        super().mousePressEvent(event)


def construire_carte_themee(dialogue: QDialog, titre: str) -> QVBoxLayout:
    """Habille une QDialog sans cadre natif dans le thème de l'appli (carte de verre
    sombre, ombre, petite barre de déplacement avec bouton fermer, titre) et renvoie
    le layout de la carte, où ajouter le contenu."""
    dialogue.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
    dialogue.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    layout_fond = QVBoxLayout(dialogue)
    layout_fond.setContentsMargins(16, 16, 16, 16)

    carte = QFrame()
    carte.setObjectName("cartePrincipale")
    layout_fond.addWidget(carte)

    ombre = QGraphicsDropShadowEffect(carte)
    ombre.setBlurRadius(40)
    ombre.setOffset(0, 10)
    ombre.setColor(QColor(24, 30, 44, 110))
    carte.setGraphicsEffect(ombre)

    layout_carte = QVBoxLayout(carte)
    layout_carte.setContentsMargins(22, 14, 22, 20)
    layout_carte.setSpacing(12)

    barre = BarreDeplacementSimple(dialogue)
    layout_barre = QHBoxLayout(barre)
    layout_barre.setContentsMargins(0, 0, 0, 0)
    bouton_fermer = QPushButton("×")
    bouton_fermer.setObjectName("pointFermer")
    bouton_fermer.setFixedSize(14, 14)
    bouton_fermer.setCursor(Qt.CursorShape.PointingHandCursor)
    bouton_fermer.clicked.connect(dialogue.reject)
    layout_barre.addStretch()
    layout_barre.addWidget(bouton_fermer)
    layout_carte.addWidget(barre)

    label_titre = QLabel(titre)
    label_titre.setObjectName("titre")
    label_titre.setWordWrap(True)
    layout_carte.addWidget(label_titre)
    return layout_carte


def _ajouter_boutons(dialogue: QDialog, layout_carte: QVBoxLayout, libelle_action: str) -> tuple:
    """Ligne « Annuler » / action en bas de la carte. Renvoie les deux boutons."""
    bouton_annuler = QPushButton("Annuler")
    bouton_annuler.clicked.connect(dialogue.reject)
    bouton_action = QPushButton(libelle_action)
    bouton_action.setObjectName("boutonPrincipal")
    bouton_action.clicked.connect(dialogue.accept)
    ligne = QHBoxLayout()
    ligne.addStretch()
    for bouton in (bouton_annuler, bouton_action):
        bouton.setCursor(Qt.CursorShape.PointingHandCursor)
        ligne.addWidget(bouton)
    layout_carte.addLayout(ligne)
    return bouton_annuler, bouton_action


def demander_confirmation(parent: QWidget, titre: str, texte: str, libelle_action: str = "Supprimer") -> bool:
    """Question avant une action définitive. La touche Entrée choisit « Annuler »."""
    dialogue = _Dialogue(parent)
    dialogue.setFixedWidth(LARGEUR)
    layout_carte = construire_carte_themee(dialogue, titre)
    label = QLabel(texte)
    label.setWordWrap(True)
    layout_carte.addWidget(label)
    bouton_annuler, bouton_action = _ajouter_boutons(dialogue, layout_carte, libelle_action)
    bouton_action.setAutoDefault(False)
    bouton_annuler.setDefault(True)
    bouton_annuler.setFocus()
    accepte = dialogue.exec() == QDialog.DialogCode.Accepted
    dialogue.deleteLater()
    return accepte


def demander_texte(parent: QWidget, titre: str, libelle: str, texte: str = "") -> str | None:
    """Saisie d'une ligne de texte. Renvoie None si l'utilisateur annule."""
    dialogue = _Dialogue(parent)
    dialogue.setFixedWidth(LARGEUR)
    layout_carte = construire_carte_themee(dialogue, titre)
    layout_carte.addWidget(QLabel(libelle))
    champ = QLineEdit(texte)
    champ.selectAll()
    layout_carte.addWidget(champ)
    bouton_annuler, bouton_action = _ajouter_boutons(dialogue, layout_carte, "Valider")
    bouton_annuler.setAutoDefault(False)
    bouton_action.setDefault(True)
    champ.setFocus()
    resultat = champ.text() if dialogue.exec() == QDialog.DialogCode.Accepted else None
    dialogue.deleteLater()
    return resultat
