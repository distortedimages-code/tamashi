# Tamashi

Le jeu de tamagotchis en gelée, fait avec Faustine. Les créatures sont dessinées et animées en code (physique de corps mou) ; les petites pièces rigides (yeux, becs, pattes, fleurs, accessoires) peuvent venir d'images générées.

- `index.html` : le jeu, une seule page.
- `prompts/` : la direction artistique commune (`style.md`) et une fiche par planche à générer.
- `tools/generate.py` : demande une planche à l'API d'OpenAI (PNG à fond transparent).
- `tools/slice.py` : découpe la planche en morceaux nommés, avec un aperçu numéroté.
- `assets/raw/` : les planches brutes ; `assets/<planche>/<date>/` : les morceaux découpés et `preview.png`.

## Générer une planche

1. Une seule fois : ajouter la clé OpenAI dans *Settings › Secrets and variables › Actions*, secret nommé `OPENAI_API_KEY`. Facultatif : une variable `IMAGE_MODEL` pour imposer un modèle.
2. Onglet *Actions* › *Générer des assets* › *Run workflow* (marche aussi depuis l'app GitHub sur iPhone), choisir la planche, le nombre de variantes et la qualité.
3. Le résultat est enregistré dans `assets/` quelques minutes plus tard. Chaque génération est payante : on ne la lance que quand on l'a décidé.
