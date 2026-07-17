# Politique de sécurité

Relay est un projet expérimental : il ne doit pas être utilisé comme contrôle
de sécurité ni comme gestionnaire de secrets.

## Signaler une vulnérabilité

N’ouvrez pas d’issue publique avec un prompt privé, un token, une clé ou un
journal contenant des données sensibles. Utilisez le signalement privé de
vulnérabilité GitHub pour ce dépôt lorsqu’il est disponible, ou contactez le
mainteneur par un canal privé convenu. Incluez une reproduction minimale, la
version concernée, l’impact et une proposition de mitigation si vous en avez
une.

## Limites connues

- La détection de secrets est heuristique ; elle n’est ni exhaustive ni une
  solution de DLP.
- Le routeur ne remplace pas les contrôles des fournisseurs, du système ou du
  dépôt ciblé.
- Seul l’état Codex que Relay crée est isolé dans le projet. L’authentification
  et les services natifs de Claude Code restent sous la responsabilité de
  Claude Code.
- Le téléchargement d’un modèle est volontairement une action réseau explicite;
  l’inférence optionnelle est limitée à une URL HTTP littérale de boucle locale.
