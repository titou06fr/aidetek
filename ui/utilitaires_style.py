"""
Petits utilitaires de style partagés entre les modules.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QTextCharFormat
from PyQt6.QtWidgets import QDateEdit, QLabel, QSizePolicy

from styles import PALETTE


def libelle_champ(texte: str) -> QLabel:
    """Libellé d'un QFormLayout, avec retour à la ligne et centré en hauteur sur son
    champ (sans la politique Expanding, QFormLayout le colle en haut de la ligne)."""
    libelle = QLabel(texte)
    libelle.setWordWrap(True)
    libelle.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
    return libelle


def habiller_calendrier(champ: QDateEdit):
    """Week-ends lisibles sur fond sombre (Qt les affiche sinon en rouge vif)."""
    format_week_end = QTextCharFormat()
    format_week_end.setForeground(QColor(PALETTE["erreur"]))
    for jour in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        champ.calendarWidget().setWeekdayTextFormat(jour, format_week_end)


def appliquer_categorie_style(cadre, categorie: str):
    """Applique la propriété dynamique 'categorie' à un QFrame#cadreResultat et force
    Qt à réévaluer son style (unpolish/polish), ce qui change sa couleur de fond
    selon la règle QSS `QFrame#cadreResultat[categorie="..."]` correspondante."""
    cadre.setProperty("categorie", categorie)
    cadre.style().unpolish(cadre)
    cadre.style().polish(cadre)
