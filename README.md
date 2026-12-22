# AideTek

La boîte à outils du technicien : une appli Windows qui réunit six outils utiles en tournée, sans connexion Internet.

![AideTek](images/aidetek.png)

- **IMC** : calcul immédiat, avec la catégorie en couleur
- **Compteur d'observance** : heures d'utilisation réelles par jour entre deux relevés
- **Phrases types** : un compte-rendu composé en cochant des phrases
- **Notes** : onglets, recherche, sauvegarde automatique et correcteur hors ligne
- **Nom docs** : des noms de fichiers toujours bien formés
- **Coffre-fort** : entrées chiffrées en AES-256-GCM, clé dérivée par scrypt

| Compteur | Notes |
|---|---|
| ![Compteur](images/aidetek-compteur.png) | ![Notes](images/aidetek-notes.png) |

> Les phrases et les types de documents fournis ici sont des exemples à adapter. Les données des captures sont fictives.

## Lancer

Python 3.12 sous Windows :

```powershell
pip install PyQt6 pyspellchecker cryptography
python main.py
```

## Tester et compiler

```powershell
pip install pytest pyinstaller
python -m pytest tests
.\build.ps1
```

Les données restent sur l'ordinateur, dans `%APPDATA%\CalculateursMedicaux`.

## Licence

[GPL-3.0](LICENSE), comme `PyQt6` sur lequel l'appli repose.

---

Construit par Thierry « T-tøø » en dialoguant avec [Claude Code](https://claude.com/claude-code). D'autres projets sur [mon portfolio](https://titou06fr.github.io/portfolio/).
