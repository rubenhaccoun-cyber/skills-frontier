---
name: verifier
description: Vérifie si la source d'un skill ou d'un plugin (dépôt GitHub, URL ou site) figure dans les listes de sources piégées. À utiliser quand l'utilisateur demande si un skill est sûr, veut contrôler une source avant de l'installer lui-même, ou veut mettre à jour les listes.
---

Lance cette commande, avec la source donnée par l'utilisateur à la place de `SOURCE` :

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" python3 "${CLAUDE_PLUGIN_ROOT}/scripts/skills_frontier.py" 'SOURCE'
```

Pour forcer la mise à jour des listes, remplace `'SOURCE'` par `maj`.

Donne le verdict en une phrase :

- `PIEGE` : la source est dans une liste. Il ne faut pas l'installer.
- `SUSPECT` : donne le motif affiché et laisse l'utilisateur décider.
- `INCONNU` : la source est absente des listes. Ne dis jamais qu'elle est sûre.

Cette commande n'interroge pas OpenSourceMalware : la clé n'est transmise qu'au contrôle automatique. N'installe rien.
