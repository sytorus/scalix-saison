# Scalix Saison und COT

Saisonalität und COT-Positionierung für 28 FX-Paare, NQ und GER40. GitHub Actions lädt jede Nacht neue Daten und baut `index.html`, GitHub Pages zeigt die Seite.

## Einrichten

1. Neues **öffentliches** Repository anlegen, z. B. `scalix-saison`.
2. Alle Dateien aus diesem Ordner hochladen. Der versteckte Ordner `.github` geht beim Hochladen gern verloren: dann in GitHub "Create new file" wählen, als Namen `.github/workflows/update.yml` eintippen und den Inhalt einfügen.
3. Settings > Actions > General > Workflow permissions: "Read and write permissions".
4. Settings > Pages: "Deploy from a branch", Branch `main`, Ordner `/ (root)`.
5. Actions > Daten-Update > "Run workflow". Danach erscheinen auch NQ und GER40.

Adresse: `https://DEIN-NAME.github.io/scalix-saison/`

Fällt eine Quelle aus, bleiben ihre letzten Daten stehen, der Lauf wird rot und GitHub kann dir eine Mail schicken. Sind Daten zu alt, warnt die Seite selbst.

## Dateien

- `build.py`: Daten laden, Seite bauen (nur Python-Standardbibliothek)
- `template.html`: Oberfläche und Berechnungen
- `data.json`: letzter Datenstand
- `.github/workflows/update.yml`: Zeitplan
