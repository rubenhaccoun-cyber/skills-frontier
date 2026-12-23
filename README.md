# skills-frontier

En décembre 2026, JFrog a trouvé 488 dépôts GitHub et 33 sites piégés qui se faisaient passer pour des skills sur skills.sh. J'ai voulu que Claude Code vérifie la source avant d'installer quoi que ce soit, sans avoir à y penser. C'est ce que fait ce plugin.

## Ce qui se passe à chaque installation

| La source | Claude Code |
|---|---|
| est dans une liste de pièges (JFrog, URLhaus, OpenSourceMalware) | refuse |
| a moins de 14 jours, a disparu de GitHub, a été retirée de skills.sh ou finit en `-kit` | te demande avant |
| n'est dans aucune liste | installe |

Une source absente des listes n'est pas forcément saine. Un piège tout neuf caché dans un vieux dépôt passera.

## Installation

Il faut `python3` et `curl`. Je l'ai testé sur Mac seulement : Linux devrait marcher, Windows je n'en sais rien.

```bash
claude plugin marketplace add rubenhaccoun-cyber/skills-frontier
```

```bash
claude plugin install skills-frontier@skills-frontier
```

Ouvre ensuite une nouvelle session.

La clé OpenSourceMalware est facultative. Elle ajoute une troisième base de signalements, il faut créer la tienne (gratuite) sur [opensourcemalware.com](https://opensourcemalware.com), puis lancer `/plugin configure skills-frontier@skills-frontier` dans Claude Code pour la coller. Claude Code la garde dans son coffre, pas dans tes réglages.

## Mise à jour

Les listes JFrog et URLhaus se retéléchargent toutes seules, une fois par jour au plus, à la première installation de la journée. Sans réseau, la dernière copie sert.

Le plugin lui-même ne se met pas à jour tout seul par défaut : dans `/plugin`, onglet Marketplaces, active la mise à jour automatique de `skills-frontier`.

## Vérifier à la main

Le contrôle porte sur les commandes lancées par Claude. Si tu installes toi-même un skill dans ton terminal, demande d'abord à Claude :

```text
/skills-frontier:verifier proprio/depot
```

## Ce qui sort de ta machine

À chaque installation, le nom du dépôt part chez GitHub et skills.sh, et chez OpenSourceMalware si tu as mis une clé. Rien d'autre.

## Sources

- [JFrog](https://research.jfrog.com/post/leaderboardcoup-skills-sh-campaign-windows-infostealer/) pour la liste de décembre 2026
- [URLhaus](https://urlhaus.abuse.ch/) (abuse.ch), via [malware-filter](https://gitlab.com/malware-filter/urlhaus-filter)
- [OpenSourceMalware](https://opensourcemalware.com), avec ta clé et selon leurs conditions

Le dépôt ne contient aucune de ces listes, ta machine les télécharge directement chez eux.

## Licence

[MIT](LICENSE) : tu peux reprendre le code, le modifier et le partager, sans garantie de ma part.
