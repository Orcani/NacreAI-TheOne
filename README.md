<p align="center">
  <img src="frontend/public/brand/nacreai-mark.png" alt="NacreAI nacre-inspired mark" width="132">
</p>

<h1 align="center">NACREAI</h1>

<p align="center">
  <strong>Local-first, specimen-aware computer vision for nacre research.</strong><br>
  Audit image collections, inspect visual measurements, and evaluate reviewed labels without sending source images to a cloud service.
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-7ED4C1?style=flat-square"></a>
  <img alt="Python 3.11 to 3.13" src="https://img.shields.io/badge/python-3.11--3.13-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Node.js 22" src="https://img.shields.io/badge/node.js-22-339933?style=flat-square&logo=nodedotjs&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/react-19-149ECA?style=flat-square&logo=react&logoColor=white">
  <img alt="Research preview" src="https://img.shields.io/badge/status-research%20preview-64748B?style=flat-square">
</p>

> **Research preview:** no challenge dataset or annotations are included. NacreAI does not claim biological classifications, benchmark scores, specimen-level findings, or energy measurements until those results have been produced from authorized data under a reviewed protocol.

## What is NacreAI?

NacreAI is a desktop-first research workspace for preparing and exploring nacre image datasets. It combines a React interface with a local FastAPI service and CPU-first image-processing tools. Source images stay on the user's machine; audit reports and experiment outputs are written to local directories.

The project is designed to make data provenance and scientific limitations visible—not to present unverified model output as a result.

## Highlights

- **Local dataset audit** — image dimensions, file hashes, selected non-GPS camera metadata, and readable/unreadable file counts.
- **Duplicate screening** — exact SHA-256 matches and perceptual near-duplicate candidates for manual review; files are never removed automatically.
- **Descriptive image measurements** — color, texture, and frequency summaries for exploration, not biological identification.
- **Challenge workbook importer** — local Excel ingestion, conservative image matching, and an enriched manifest with unresolved matches flagged.
- **Image laboratory** — searchable image catalog, zoom and pan, full-screen viewing, display-only filters, and side-by-side feature comparisons.
- **Specimen-aware baselines** — grouped holdout and grouped cross-validation keep images from the same specimen together.
- **Exploratory modality support** — reviewed micro/macro filtering and a patch-based micrograph descriptor; not yet validated on challenge data.
- **Reproducible records** — experiment outputs include the reviewed manifest hash, seed, split protocol, class support, and metrics.
- **Privacy-conscious defaults** — no cloud image upload, analytics, or external model service is required.

## Project status

| Area | Status |
| --- | --- |
| Local image upload and descriptive feature extraction | Implemented |
| Dataset audit, metadata, quality indicators, and duplicate screening | Implemented |
| Searchable gallery and interactive image comparison | Implemented |
| Grouped baseline runner and experiment viewer | Implemented; requires a reviewed annotation manifest |
| Challenge workbook import and conservative image matching | Implemented; synthetic fixtures only, real workbook pending |
| Modality-filtered baselines and experimental micro-patch features | Partial; unvalidated on challenge data |
| Calibrated predictions, hierarchical identification, and final evaluation | Not implemented |
| Measured energy reporting | Not implemented |

No example images or fabricated labels are shipped as challenge data. Synthetic images used in tests are technical fixtures only.
See [PROJECT_STATUS.md](PROJECT_STATUS.md) for implemented, partial, and pending challenge integration details.

## Architecture

```mermaid
flowchart LR
    Browser["React + TypeScript UI"] <-->|"Local REST API"| API["FastAPI"]
    API --> Audit["Audit background job"]
    API --> Import["Workbook import background job"]
    API --> Features["Image feature extraction"]
    API --> Processed["data/processed<br/>local uploads"]
    CLI["Local CLI scripts"] --> Audit
    CLI --> Importer["Workbook importer"]
    CLI --> Baselines["Grouped baseline runner"]
    Raw["data/raw<br/>read-only source data"] --> Audit
    Workbook["Dataset_nacre.xlsx"] --> Importer
    Images["Extracted Images/"] --> Importer
    Import --> Importer
    Importer --> Enriched["Enriched manifest + import report"]
    Enriched -. "human review / label selection" .-> Reviewed["Reviewed label CSV"]
    Reviewed --> Baselines
    Raw --> Baselines
    Baselines --> Modality["Optional modality filter<br/>experimental micro-patch features"]
    Audit --> Reports["data/reports"]
    Baselines --> Experiments["artifacts/experiments"]
    Experiments --> API
```

Audit and workbook import run as in-process background jobs. Job state is held in memory and does not survive an API restart. See [the architecture notes](docs/architecture.md) for implementation details.

## Quick start

### Requirements

- Python **3.11–3.13**
- Node.js **22** and npm
- Docker Compose is optional

### Windows PowerShell

From the repository root:

```powershell
.\scripts\setup.ps1
```

The script creates the root `.venv`, installs the backend test dependencies, and runs `npm ci` for the frontend. Then start the API and UI in separate terminals.

**Terminal 1 — API**

```powershell
.\.venv\Scripts\python.exe -m uvicorn nacreai.main:app --app-dir backend\src --reload --port 8000
```

**Terminal 2 — frontend**

```powershell
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) { $npm = Join-Path $env:ProgramFiles "nodejs\npm.cmd" }
$env:Path = "$(Split-Path -Parent $npm);$env:Path"
& $npm --prefix frontend run dev
```

Open <http://localhost:5173>. The API health check is at <http://localhost:8000/api/health>, and interactive API documentation is at <http://localhost:8000/docs>.

If PowerShell cannot find `npm` or `node`, install Node.js 22 LTS and restart VS Code. The frontend command above adds the directory containing `npm.cmd` to `PATH` so child tools can find `node.exe`.

### macOS and Linux

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e "backend[test]"
python -m uvicorn nacreai.main:app --app-dir backend/src --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

### Docker Compose

With Docker installed and running:

```bash
docker compose up --build
```

The frontend is served at <http://localhost:8080>; the API is at <http://localhost:8000>. Raw images are mounted read-only in the backend container. Stop the services with `docker compose down`.

## Workflow before training

### 1. Add authorized images

Copy only files permitted by the challenge agreement into `data/raw/`. This directory is ignored by Git. Do not commit challenge images or upload them to a third-party service. For the organizer workbook importer, use this layout:

```text
data/raw/challenge-2026/
├── Dataset_nacre.xlsx
└── Images/
    ├── micro/
    └── macro/
```

In the Dataset Explorer, choose **Import workbook**. This creates `data/manifests/nacre_manifest.csv` and `data/reports/nacre_import_report.json`; it does not change source files. Ambiguous associations stay unassigned. Review the report and every questionable match before using metadata in an experiment. You can also run the importer directly:

```powershell
.\.venv\Scripts\python.exe experiments\import_challenge_dataset.py `
  --workbook data\raw\challenge-2026\Dataset_nacre.xlsx `
  --images data\raw\challenge-2026\Images
```

### 2. Run the local audit

```powershell
.\.venv\Scripts\python.exe experiments\run_audit.py --data data\raw
```

The audit does not rewrite source images. It writes the following under `data/reports/`:

- `audit_summary.json`
- `dataset_manifest.csv`
- `image_dimensions.csv`
- `class_distribution.csv`
- `duplicate_report.csv`
- `quality_report.csv`
- `audit_report.md`

Near-duplicate matches use a 64-bit difference hash and are **screening candidates**, not proof of duplicate content. Review candidates and provenance manually. Brightness, clipping, contrast, and Laplacian-variance measurements are descriptive screening indicators—not calibrated image-quality labels.

### 3. Review the annotation schema

Map only organizer-provided annotations after confirming image-to-specimen relationships, taxonomy, permissions, and class support. The baseline runner expects a reviewed CSV with this header:

```csv
image_path,specimen_id,label
```

Use paths relative to the image root when possible. Keep the original annotations and images unchanged. Follow the [dataset integration checklist](docs/DATASET_INTEGRATION_CHECKLIST.md) before training.

### 4. Run grouped baselines

```powershell
.\.venv\Scripts\python.exe experiments\run_baselines.py `
  --manifest data\manifests\reviewed_labels.csv `
  --images data\raw\challenge-2026\Images `
  --features fusion `
  --seed 42
```

The runner evaluates a `GroupShuffleSplit` holdout and, by default, 5-fold grouped cross-validation. It compares a majority baseline, linear and RBF SVMs, logistic regression, and random forest. Reports include image- and specimen-level metrics and per-class support; JSON results are written to `artifacts/experiments/`.

The reviewed CSV may include a `modality` column (`micro`/`macro`) to filter experiments. For micrographs, `--features micro_patch --modality micro` computes mean and standard deviation of fusion descriptors from up to 16 deterministic 512×512 patches per image. This is exploratory; the macro workflow still uses generic image descriptors and does not model exposure or lighting angle. Do not compare modalities as if acquisition conditions were controlled.

All images from a specimen remain in the same partition. The holdout requires at least two distinct specimens per class. Cross-validation is skipped with an explicit reason when a class has fewer specimens than the requested fold count; use `--cv-folds` to change that count. These baselines are exploratory and are not a substitute for an independently justified final evaluation.

## Interface and API

The frontend provides:

- **Overview** — local workspace status and scientific-integrity notes.
- **Dataset explorer** — workbook import/status, audit controls, searchable/paginated image catalog, and duplicate-candidate filtering.
- **Image laboratory** — upload or inspect local images, zoom/pan/full screen, compare two images, and inspect descriptive features.
- **Experiments** — browse saved holdout and grouped cross-validation results.

API endpoints include `/api/health`, `/api/system/info`, `/api/dataset/*`, `/api/audit/*`, `/api/images/*`, `/api/experiments/*`, and `/api/reports`. Browse the full schema at `/docs` while the API is running.

## Charte graphique

L'interface web (`app/`, FastAPI + Jinja2 + HTMX) suit cette charte. Les valeurs vivent dans un seul fichier : [`app/static/css/nacre.css`](app/static/css/nacre.css). Pour modifier une couleur, change le jeton dans ce fichier, jamais une couleur en dur dans une page.

### Principes

- **La réponse d'abord.** Le verdict est en haut ; les explications se déplient à la demande.
- **L'incertitude se montre.** La confiance est toujours affichée. Sous le seuil (fixé en validation), l'outil répond « Indéterminé », en gris neutre et jamais en rouge, car ce n'est pas une erreur.
- **Rien d'inventé.** Sans résultat du pipeline, la page affiche un état vide. Les valeurs fictives n'apparaissent qu'avec `NACRE_DEMO=1`, et un bandeau le signale sur chaque page.
- **Peu de texte.** En dehors des pages « Pourquoi » et « Méthode », une ligne au plus par bloc ; le détail va dans une infobulle ⓘ.
- **Vocabulaire du métier.** On écrit « bivalve », « gastéropode », « tablettes » ; les termes techniques ont une infobulle.

### Couleurs

Deux thèmes, Nuit (par défaut) et Jour, choisis dans la barre latérale et mémorisés dans le navigateur. Au premier passage, le thème suit le réglage du système.

| Jeton | Rôle | Nuit | Jour |
| --- | --- | --- | --- |
| `--bg` | Fond de page | `#0E1416` | `#F3F6F7` |
| `--surf` | Cartes, barre latérale | `#151D20` | `#FFFFFF` |
| `--surf2` | Encarts dans une carte | `#1C272B` | `#EAF0F2` |
| `--line` / `--line2` | Bordures fines / marquées | `#22303A` / `#3A4A52` | `#D7E0E3` / `#B3C0C5` |
| `--tx` | Texte principal | `#E8EEF0` | `#142024` |
| `--tx2` | Texte secondaire | `#9AA9AE` | `#4E5F65` |
| `--link` | Liens, validations | `#7FD1C0` | `#1D7364` |
| `--acc` | Bouton principal (texte `#0E1416`) | `#7FD1C0` | `#7FD1C0` |

Couleurs des classes : chaque classe a **une forme en plus de la couleur**, pour rester lisible par les personnes daltoniennes et à l'impression.

| Classe | Forme | Barres et points | Texte nuit | Texte jour |
| --- | --- | --- | --- | --- |
| Bivalve | ■ | `#5B9BD5` | `#7DB3E3` | `#2F6DA8` |
| Gastéropode | ▲ | `#E0A458` | `#E0A458` | `#94560F` |
| Indéterminé | ● | `#8A9499` | `#AAB4B8` | `#5E686D` |

Contrastes mesurés (texte sur carte, WCAG 2.1) : tous au-dessus de 4,5:1, le niveau AA. Le plus faible est le texte bivalve en mode jour, à 5,4:1 ; le bouton principal est à 10,4:1.

### Typographie

- Titres et chiffres : **Space Grotesk**, 600 ou 700.
- Texte courant : **Inter**, 400 à 600 ; 16 px, 15 px dans les cartes, 13 px pour les légendes.
- Les deux polices sont sous licence OFL (approuvée par l'OSI). L'app ne les télécharge pas : sans elles, elle utilise la police du système, pour fonctionner hors ligne et sans appel externe.
- Libellés de section : 13 px, majuscules, espacement 0,08 em, couleur `--tx2`.

### L'effet nacré

La nacre est iridescente : sa couleur change quand on l'incline. L'interface reprend ce comportement, **seulement au survol d'une zone avec la souris**.

- Une zone est un élément avec la classe `.zone` (cartes, zones de dépôt).
- Sous le pointeur apparaît un reflet aux cinq teintes de la nacre : `#F2C4D6`, `#F6D8C2`, `#BFE8DA`, `#BFD8F2`, `#D4C8F0`. La teinte tourne avec la position horizontale du pointeur, comme une coquille qu'on incline.
- Le reflet passe **sous le texte**, qui reste net. Son intensité est réglée par thème (`--nacre-strength`).
- **Pas d'effet nacré sur le logo, les icônes ou les illustrations**, et rien d'animé au repos : sans mouvement de la souris, aucun calcul.
- Le bouton **« Effets nacrés »** de la barre latérale coupe l'effet ; le choix est mémorisé. Si le système demande moins d'animations, l'effet est coupé par défaut.
- Sur écran tactile il n'y a pas de survol, donc pas d'effet.

### Composants

| Composant | Classe CSS | Règle |
| --- | --- | --- |
| Carte | `.card` | Rayon 16 px, bordure `--line`, marge intérieure 24 × 28 px |
| Bouton principal | `.btn.primary` | Un seul par écran (« Identifier une nacre », « Lancer l'identification ») |
| Bouton secondaire | `.btn` | Bordure `--line2`, état choisi signalé par `aria-pressed` |
| Infobulle | `.info` (macro `ui.info`) | ⓘ au survol ou au clavier ; une ou deux phrases |
| Pastille | `.pill`, `.pill.ok` | Statuts courts : « ✓ Accord », « Retenu » |
| Jauge de confiance | `.gauge` | Trait vertical = seuil, affiché seulement s'il vient de la validation |
| État vide | macro `ui.empty` | Titre, une phrase, un lien vers la suite |
| Bandeau | `.banner` | Avertissements : démonstration, source unique |

### Accessibilité

- Cibles cliquables d'au moins 44 px de haut ; contour de focus visible (`--acc`, 2 px).
- Lien « Aller au contenu » en tête de page ; les graphiques SVG ont un `aria-label`.
- La jauge est un `role="meter"` ; les messages d'erreur sont des `role="alert"`.
- Aucune information transmise par la couleur seule (formes ■ ▲ ●, libellés).

## Development

Run the backend tests from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Run frontend tests and create a production build in PowerShell:

```powershell
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) { $npm = Join-Path $env:ProgramFiles "nodejs\npm.cmd" }
if (-not (Test-Path $npm)) { throw "Install Node.js 22 LTS, then retry." }
$env:Path = "$(Split-Path -Parent $npm);$env:Path"
& $npm --prefix frontend test
& $npm --prefix frontend run build
```

On macOS or Linux:

```bash
npm --prefix frontend test
npm --prefix frontend run build
```

The frontend tests use Vitest. The Python test suite uses pytest and synthetic technical fixtures; passing tests do not represent biological validation.

### Repository layout

```text
backend/       FastAPI service, image processing, audits, and baselines
frontend/      React + TypeScript application
experiments/   Local audit and baseline command-line entry points
docs/          Architecture, methodology, security, and integration guidance
data/raw/      Authorized source images (local; Git-ignored)
data/processed/ Local uploads (local; Git-ignored)
data/manifests/ Generated and reviewed manifests (local; Git-ignored)
data/reports/  Generated audit reports (local; Git-ignored)
artifacts/     Experiment outputs (local; Git-ignored)
```

## Configuration

Backend settings use the `NACREAI_` prefix:

| Variable | Default | Purpose |
| --- | --- | --- |
| `NACREAI_DATA_DIR` | `data` | Root for local data directories |
| `NACREAI_CHALLENGE_WORKBOOK` | `data/raw/challenge-2026/Dataset_nacre.xlsx` | Optional explicit organizer workbook path |
| `NACREAI_CHALLENGE_IMAGES` | `data/raw/challenge-2026/Images` | Optional explicit extracted image-root path |
| `NACREAI_UPLOAD_MAX_BYTES` | 20 MiB | Maximum upload size |
| `NACREAI_MAX_IMAGE_PIXELS` | 40,000,000 | Maximum decoded image pixel count |
| `NACREAI_ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins |

The frontend variable `VITE_API_BASE_URL` defaults to `http://localhost:8000`.

## Scientific and privacy boundaries

- Image descriptors characterize decoded photographs; they do not measure nacre nanostructure or establish biological origin.
- Preview filters affect only browser display. Analysis uses the original decoded image.
- No taxonomy is inferred, and no model is considered validated by this repository alone.
- The API is intended for local development. Do not expose it to untrusted networks without authentication, rate limiting, and operational hardening.
- Review data permissions, challenge rules, and dependency licenses before publishing derived results.

Read [the methodology](docs/methodology.md), [security guidance](docs/security.md), [scientific assumptions](docs/scientific_assumptions.md), and [environmental measurement notes](docs/environmental_impact.md) before interpreting or sharing results.

## Contributing

Issues and pull requests are welcome. Keep changes reproducible, add focused tests for new behavior, and never include private challenge data, generated reports containing protected information, or credentials in a contribution. Scientific claims should be supported by traceable data and a documented evaluation protocol.

## License

NacreAI is distributed under the [MIT License](LICENSE). This license does not grant rights to challenge datasets, images, annotations, or third-party model weights; check their individual terms.
