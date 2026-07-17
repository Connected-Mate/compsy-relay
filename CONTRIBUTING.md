# Contribuer à Compsy Relay

Merci de partir d’une issue ou d’une discussion courte pour tout changement de
politique de routage, d’intégration fournisseur ou de confidentialité : ce sont
des décisions produit, pas seulement du code.

## Préparer une contribution

1. Garder les prompts, clés, journaux et modèles hors du dépôt.
2. Expliquer les hypothèses, les risques et les effets sur la consommation de
   tokens — ne pas promettre d’économie sans mesure reproductible.
3. Ajouter un test déterministe pour toute décision de routage ou garde-fou.
4. Lancer `./bin/test`, la compilation Python et l’audit de release avant une
   pull request.

```zsh
./bin/bootstrap
./bin/test
./bin/test-package
python3 -m compileall -q src tests
python3 tools/audit_release.py
```

Les changements qui envoient un prompt hors de la machine, modifient un état
utilisateur global ou automatisent un modèle sans confirmation exigent une
revue de sécurité explicite.
