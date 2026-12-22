import sys
from pathlib import Path

# Permet aux tests d'importer les modules de l'appli (styles, ui.*) sans installation.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
