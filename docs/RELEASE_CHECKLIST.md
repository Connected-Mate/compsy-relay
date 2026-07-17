# Checklist de release

Avant toute publication, exécuter depuis la racine du dépôt :

```zsh
./bin/bootstrap
./bin/test
./bin/test-package
python3 -m compileall -q src tests tools
python3 tools/audit_release.py
git diff --check
```

Puis vérifier manuellement :

1. aucune donnée privée, clé, journal ou poids de modèle n’est prêt à être
   indexé (`.state/` et `.venv/` doivent rester ignorés) ;
2. la configuration ne propose que des modèles réellement accessibles au compte
   de test, sans promettre un prix ou un gain fixe ;
3. les changements de politique et d’intégration fournisseur ont une revue de
   sécurité ;
4. la CI est verte sur macOS et Linux ;
5. les appels réels aux fournisseurs sont limités à des prompts de test bénins,
   consentis et documentés.

La publication GitHub est une étape séparée : créer un tag seulement après la
CI de la branche `main`, puis joindre les résultats d’évaluation plutôt que des
affirmations non mesurées sur la réduction de tokens.
