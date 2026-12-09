# AI Spend Tracker

[🇬🇧 English](README.md) · 🇫🇷 Français

Un [Agent Skill](https://agentskills.io) ouvert qui montre où sont passés vos tokens et votre argent d'IA, par projet et par phase. Vous lui donnez les exports d'usage que vous avez déjà. Il produit un rapport HTML autonome en français, en anglais ou en arabe.

> **Statut : v0.1, début de parcours.** Développé et testé avec Claude. Pas encore testé dans d'autres outils (voir [Testé avec](#testé-avec)).

## Ce qu'il fait

- Additionne l'usage et le coût de l'IA par projet et par phase, à partir des fichiers que vous fournissez.
- Lit un fichier d'abonnements (outil, prix, période, sièges, date de renouvellement) et affiche le total mensuel.
- Avertit quand un projet risque de dépasser son budget. C'est une prévision calculée sur votre propre rythme de dépense, mise à jour à chaque génération du rapport.
- Estime un travail prévu sous forme de fourchette **basse / probable / haute**, d'après vos propres phases passées. Avec moins de 3 phases passées, il indique « historique insuffisant » au lieu de deviner.
- Inclut toujours une section **« Ce que nous n'avons pas pu mesurer »**.

## Ce qu'il ne fait pas

- Il ne se connecte jamais à un fournisseur et n'a besoin d'aucune clé API. Il lit seulement des fichiers.
- Il ne lit jamais les prompts ni le contenu des conversations.
- Il ne tourne pas en arrière-plan. Rien ne se met à jour tant que vous ne le relancez pas.
- Il ne fournit pas de prix. Voir ci-dessous.

## Règles qu'il respecte

- Un modèle sans prix est affiché comme **sans prix**, jamais comme 0 $.
- Chaque chiffre porte un niveau de confiance : réel (le fournisseur l'a indiqué), calculé (tokens × un prix daté), estimé (saisie manuelle) ou non vérifié (données incomplètes).
- L'usage et le coût renvoyés par le fournisseur font foi. Les tokens ne sont pas recomptés.
- L'attribution n'est jamais devinée. Un événement qui correspond à plusieurs phases, ou à aucune, reste « non attribué ».
- Les données de démonstration sont toujours signalées comme telles.

## Prix

Le skill est livré avec une table de prix vide, volontairement, pour qu'une ancienne table ne produise jamais un faux coût « calculé ». Quand vos exports contiennent des tokens mais pas de coût, le skill s'arrête et demande quels prix utiliser. Vous les saisissez, ou vous confirmez des prix lus sur la page officielle du fournisseur. Ils sont enregistrés avec une date et une source, et le rapport vous avertit s'ils ont plus de 90 jours.

## Entrées prises en charge

| Entrée | Statut |
|---|---|
| CSV générique d'événements d'usage (noms de colonnes reconnus par alias) | Implémenté |
| Rapport de coûts Anthropic enregistré en JSON (montants en cents convertis en dollars, USD uniquement) | Implémenté |
| CSV de dépenses Claude Team / Enterprise (il faut indiquer la période couverte) | Implémenté, noms de colonnes non vérifiés sur un export réel |
| CSV d'abonnements | Implémenté |
| Export OpenAI | Pas d'importeur dédié pour l'instant ; utiliser le CSV générique |
| Gemini et autres | CSV générique uniquement |

L'importeur indique quelles lignes ont été ignorées et quelles colonnes n'ont pas été reconnues. Lisez-le avant de vous fier à un total.

## Installation

Le skill est le dossier `skills/ai-spend-tracker/`. Il demande Python 3.9 ou plus récent, bibliothèque standard uniquement, et un accès aux fichiers.

- **Claude :** ajoutez le dossier comme skill (dans Claude Code, copiez-le dans `.claude/skills/` de votre projet ou dans votre dossier de skills personnel ; dans Claude sur le web ou le bureau, importez-le depuis les réglages des skills).
- **Autres outils compatibles avec le format Agent Skills :** copiez le dossier à l'endroit où l'outil lit ses skills (par exemple `.agents/skills/` pour Codex). Consultez la documentation de votre outil pour l'emplacement exact.

Demandez ensuite, par exemple : *« Montre-moi où sont passées mes dépenses d'IA ce mois-ci, par projet. »*

## L'essayer avec les données de démonstration

Depuis `skills/ai-spend-tracker/` :

```
python scripts/track.py \
  --events data/demo/events.csv --phases data/demo/phases.csv \
  --budgets data/demo/budgets.json --subscriptions data/demo/subscriptions.csv \
  --pricing data/demo/pricing_demo.json --plan-days 14 \
  --as-of 2026-12-09 --lang fr --demo --out rapport.html
```

Les données de démonstration et leurs prix sont inventés, et le rapport est signalé comme démo.

## Vos propres fichiers

- **Phases :** CSV `project,phase,start,end` (dates `AAAA-MM-JJ`, fin incluse).
- **Budgets :** JSON du type `{"Projet": {"limit_usd": "500"}}`.
- **Abonnements :** CSV `tool,price,period,currency,seats,department,renewal_date`.

## Testé avec

| Outil | Statut |
|---|---|
| Python 3.9, 3.10, 3.11, 3.12, 3.13 | Testé automatiquement à chaque modification (GitHub Actions) |
| Claude | Développé et testé |
| ChatGPT / Codex | Non testé |
| Outils Google | Non testé |
| Outils Microsoft | Non testé |

Si vous l'essayez ailleurs, ouvrez une issue et dites ce qui a fonctionné.

## Tests

```
python -m unittest discover -s tests
```

## Contact

Mahmoud Hajri, Tunis · [LinkedIn](https://www.linkedin.com/in/mahmoud-hajri/)

## Avertissement

Projet indépendant, non affilié à OpenAI, Anthropic, Google ou Microsoft, ni approuvé ou sponsorisé par eux. Les noms de produits appartiennent à leurs propriétaires. Les chiffres du rapport dépendent des fichiers et des prix que vous fournissez ; vérifiez-les avec la facturation de votre fournisseur avant de vous y fier.

## Licence

[Apache-2.0](LICENSE)
