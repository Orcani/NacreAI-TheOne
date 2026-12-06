# Charte graphique de NacreAI

L'interface web (`app/`, FastAPI + Jinja2 + HTMX) suit cette charte. Les valeurs vivent dans un seul fichier : [`app/static/css/nacre.css`](../app/static/css/nacre.css). Pour modifier une couleur, change le jeton dans ce fichier, jamais une couleur en dur dans une page.

## Principes

- **La réponse d'abord.** Le verdict est en haut ; les explications se déplient à la demande.
- **L'incertitude se montre.** La confiance est toujours affichée. Sous le seuil (70 %, fixé à l'avance), l'outil répond « Indéterminé », en gris neutre et jamais en rouge, car ce n'est pas une erreur.
- **Rien d'inventé.** Sans résultat du pipeline, la page affiche un état vide. Les valeurs fictives n'apparaissent qu'avec `NACRE_DEMO=1`, et un bandeau le signale sur chaque page.
- **Peu de texte.** En dehors des pages « Pourquoi » et « Méthode », une ligne au plus par bloc ; le détail va dans une infobulle ⓘ.
- **Vocabulaire du métier.** On écrit « bivalve », « gastéropode », « tablettes » ; les termes techniques ont une infobulle.

## Couleurs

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

## Typographie

- Titres et chiffres : **Space Grotesk**, 600 ou 700.
- Texte courant : **Inter**, 400 à 600 ; 16 px, 15 px dans les cartes, 13 px pour les légendes.
- Les deux polices sont sous licence OFL (approuvée par l'OSI). L'app ne les télécharge pas : sans elles, elle utilise la police du système, pour fonctionner hors ligne et sans appel externe.
- Libellés de section : 13 px, majuscules, espacement 0,08 em, couleur `--tx2`.

## L'effet nacré

La nacre est iridescente : sa couleur change quand on l'incline. L'interface reprend ce comportement, **seulement au survol d'une zone avec la souris**.

- Une zone est un élément avec la classe `.zone` (cartes, zones de dépôt).
- Sous le pointeur apparaît un reflet aux cinq teintes de la nacre : `#F2C4D6`, `#F6D8C2`, `#BFE8DA`, `#BFD8F2`, `#D4C8F0`. La teinte tourne avec la position horizontale du pointeur, comme une coquille qu'on incline.
- Le reflet passe **sous le texte**, qui reste net. Son intensité est réglée par thème (`--nacre-strength`).
- **Pas d'effet nacré sur le logo, les icônes ou les illustrations**, et rien d'animé au repos : sans mouvement de la souris, aucun calcul.
- Le bouton **« Effets nacrés »** de la barre latérale coupe l'effet ; le choix est mémorisé. Si le système demande moins d'animations, l'effet est coupé par défaut.
- Sur écran tactile il n'y a pas de survol, donc pas d'effet.

## Composants

| Composant | Classe CSS | Règle |
| --- | --- | --- |
| Carte | `.card` | Rayon 16 px, bordure `--line`, marge intérieure 24 × 28 px |
| Bouton principal | `.btn.primary` | Un seul par écran (« Identifier une nacre », « Lancer l'identification ») |
| Bouton secondaire | `.btn` | Bordure `--line2`, état choisi signalé par `aria-pressed` |
| Infobulle | `.info` (macro `ui.info`) | ⓘ au survol ou au clavier ; une ou deux phrases |
| Pastille | `.pill`, `.pill.ok` | Statuts courts : « ✓ Accord », « Retenu » |
| Jauge de confiance | `.gauge` | Trait vertical = seuil d'abstention appliqué par le modèle |
| État vide | macro `ui.empty` | Titre, une phrase, un lien vers la suite |
| Bandeau | `.banner` | Avertissements : démonstration, source unique |

## Accessibilité

- Cibles cliquables d'au moins 44 px de haut ; contour de focus visible (`--acc`, 2 px).
- Lien « Aller au contenu » en tête de page ; les graphiques SVG ont un `aria-label`.
- La jauge est un `role="meter"` ; les messages d'erreur sont des `role="alert"`.
- Aucune information transmise par la couleur seule (formes ■ ▲ ●, libellés).
