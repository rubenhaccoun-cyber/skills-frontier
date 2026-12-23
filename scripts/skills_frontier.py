#!/usr/bin/env python3
"""Contrôle des sources de skills et de plugins avant leur installation dans Claude Code.

  skills_frontier.py maj               retélécharge les listes et réécrit index.json
  skills_frontier.py ajouter <source>  inscrit à la main une source piégée (gardée dans ajouts.txt)
  skills_frontier.py <source> ...      vérifie une source : proprio/depot, URL ou site
  skills_frontier.py hook              mode PreToolUse : lit l'action sur stdin, refuse ou demande

Verdicts : PIEGE, SUSPECT, INCONNU. INCONNU veut dire "absent des listes", pas "sûr".
Listes locales (JFrog, URLhaus) : téléchargées à la source, une fois par jour au plus, à la première installation ;
si c'est impossible, l'index déjà présent sert. Contrôles en direct, seulement pour un dépôt cité dans une
installation : GitHub (âge), skills.sh (retrait) et, si l'utilisateur a donné sa clé, OpenSourceMalware.
"""
import calendar, csv, io, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

DOSSIER = os.environ.get('CLAUDE_PLUGIN_DATA') or os.path.expanduser('~/.claude/plugins/data/skills-frontier-skills-frontier')
CLE_OSM = os.environ.get('CLAUDE_PLUGIN_OPTION_OSM_KEY', '').strip()
INDEX, AJOUTS = os.path.join(DOSSIER, 'index.json'), os.path.join(DOSSIER, 'ajouts.txt')
JFROG = 'https://research.jfrog.com/leaderboardcoup-skills-sh-campaign-'
SITES, DEPOTS = JFROG + 'windows-infostealer-campaign-skills.csv', JFROG + 'github-kit-skills.csv'
URLHAUS = 'https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-domains.txt'
AGE_MINI = 14  # jours
# surge.sh : bloqué par Vercel sur skills.sh. Les autres : tunnels jetables utilisés par la campagne (JFrog).
HEBERGEURS = ('surge.sh', 'trycloudflare.com', 'lhr.life', 'loca.lt', 'pinggy.net')
INSTALLE = r'\bskills(?:@[\w.^~-]+)?\s+(?:add|a|install|i|use)\s+([^|;&\n]+)|\binstall-skill-from-github\.py\s+([^|;&\n]+)|\bclaude\s+plugins?\s+(?:marketplace\s+add|install|i)\s+([^|;&\n]+)'
# Ces commandes ne citent pas de source : elles reprennent celles des fichiers de verrouillage.
REPREND = r'\bskills(?:@[\w.^~-]+)?\s+(?:update|upgrade|install|i|experimental_install)\b'
VERROUS = ('skills-lock.json', os.path.expanduser('~/.agents/.skill-lock.json'))
TELECHARGE = r'\b(?:git\s+clone|gh\s+repo\s+clone|curl|wget)\s+([^|;&\n]+)'


def curl(*args, entree=None):
    # curl plutôt qu'urllib : sur Mac, le Python de python.org n'a pas de certificats racine.
    return subprocess.run(['curl', '-sSL', *args], input=entree, check=True, capture_output=True, text=True).stdout


def maj():
    os.makedirs(DOSSIER, exist_ok=True)
    ancien = json.load(open(INDEX)) if os.path.exists(INDEX) else {}
    with ThreadPoolExecutor() as ex:
        listes = [ex.submit(curl, '-f', '--max-time', '6', url) for url in (SITES, DEPOTS, URLHAUS)]
    sites, depots = (list(csv.DictReader(io.StringIO(l.result()))) for l in listes[:2])
    neuf = {'maj': time.strftime('%Y-%m-%d'), 'sources': [SITES, DEPOTS, URLHAUS], 'skills': len(sites) + len(depots),
            'sites': sorted({l['host'].strip().lower() for l in sites}),
            'depots': sorted({l['repo'].strip().lower() for l in depots}),
            'urlhaus': ancien.get('urlhaus', []), 'urlhaus_maj': ancien.get('urlhaus_maj', 0)}
    # Une liste qui rétrécit nettement signale un téléchargement tronqué : on garde l'ancienne.
    if any(len(neuf[c]) < 0.9 * len(ancien.get(c, [])) for c in ('sites', 'depots')):
        raise ValueError("liste reçue plus courte que l'actuelle, index conservé")
    if not listes[2].exception():
        domaines = [l.strip().lower() for l in listes[2].result().splitlines() if l.strip() and l[0] not in '#!']
        if len(domaines) > max(1000, len(neuf['urlhaus']) / 2):  # URLhaus retire les sites nettoyés : la liste varie
            neuf['urlhaus'], neuf['urlhaus_maj'] = domaines, time.time()
    tmp = '%s.%d.tmp' % (INDEX, os.getpid())
    with open(tmp, 'w') as f:
        json.dump(neuf, f, ensure_ascii=False, indent=1)
    os.replace(tmp, INDEX)


def charger(rafraichir=True):
    """Rend (index, âge en jours) après une mise à jour si l'index a plus d'un jour."""
    if not os.path.exists(INDEX) or rafraichir and time.time() - os.path.getmtime(INDEX) > 86400:
        try:
            maj()
        except Exception:
            if not os.path.exists(INDEX):
                raise
    index = json.load(open(INDEX))
    index.setdefault('urlhaus_maj', 0)
    index['urlhaus_set'] = set(index.get('urlhaus', []))
    if os.path.exists(AJOUTS):
        for l in filter(None, (l.split('#')[0].strip().lower() for l in open(AJOUTS))):
            index['depots' if '/' in l else 'sites'].append(l)
    return index, (time.time() - min(os.path.getmtime(INDEX), index['urlhaus_maj'])) / 86400


def depot(source, dossier='.'):
    """Rend "proprio/depot" (casse d'origine) si la source est un dépôt GitHub, sinon None."""
    if os.path.exists(os.path.join(dossier, source.strip('\'"'))):
        return None  # dossier local : rien à demander à l'extérieur
    s = re.sub(r'^(?:https?://|ssh://)?(?:git@)?', '', source.strip('\'"`(),'), flags=re.I)
    s = re.sub(r'^(?:www\.)?(?:github\.com|raw\.githubusercontent\.com|codeload\.github\.com|api\.github\.com/repos|skills\.sh)[/:]', '', s, flags=re.I)
    m = re.match(r'([A-Za-z0-9-]+)/([\w.-]+)', s)  # un compte GitHub n'a jamais de point : écarte ./dossier et les sites
    return m and m.group(1) + '/' + re.sub(r'\.git$', '', m.group(2))


def en_direct(nom, index):
    """Contrôle un dépôt sur GitHub, skills.sh et OpenSourceMalware. Rend (verdict, motif, services muets)."""
    def github():
        try:
            r = subprocess.run(['gh', 'api', 'repos/' + nom], capture_output=True, text=True, timeout=3)
            if not r.returncode:
                return json.loads(r.stdout)
            if 'HTTP 404' in r.stderr:
                return None
        except FileNotFoundError:
            pass
        # gh absent ou non connecté : accès public, limité à 60 demandes par heure.
        corps, code = curl('-m', '3', '-w', '\n%{http_code}', 'https://api.github.com/repos/' + nom).rsplit('\n', 1)
        if code not in ('200', '404'):
            raise OSError('GitHub répond ' + code)
        return json.loads(corps) if code == '200' else None

    def osm(nom):
        url = 'https://api.opensourcemalware.com/functions/v1/check-malicious?report_type=repository&resource_identifier='
        # La clé passe par l'entrée standard : en argument, tout programme de la machine pourrait la lire.
        return json.loads(curl('-f', '-m', '3', '-K', '-', url + quote('https://github.com/' + nom, safe=''),
                               entree='header = "Authorization: Bearer %s"\n' % CLE_OSM))['malicious']

    def retire():
        # Observé, non documenté : 404 de 9 octets = dépôt retiré, 404 plus long = jamais vu.
        return curl('-m', '2', '-o', '/dev/null', '-w', '%{http_code} %{size_download}', 'https://www.skills.sh/' + nom) == '404 9'

    age = None
    with ThreadPoolExecutor() as ex:
        fiche = ex.submit(github)
        reponses = {'skills.sh': ex.submit(retire)}
        if CLE_OSM:
            reponses['OpenSourceMalware'] = ex.submit(osm, nom)
        if not fiche.exception() and fiche.result():
            age = (time.time() - calendar.timegm(time.strptime(fiche.result()['created_at'], '%Y-%m-%dT%H:%M:%SZ'))) / 86400
            if fiche.result()['full_name'] != nom:  # OpenSourceMalware distingue les majuscules : il faut le nom exact
                nom = fiche.result()['full_name']
                if CLE_OSM:
                    reponses['OpenSourceMalware'] = ex.submit(osm, nom)
    # skills.sh est souvent lent : son silence n'est pas signalé.
    muets = [s for s, r in [('GitHub', fiche), *reponses.items()] if s != 'skills.sh' and r.exception()]
    vrai = {s for s, r in reponses.items() if not r.exception() and r.result()}
    verdict, motif = verifier(nom, index)  # un dépôt renommé peut être listé sous son nouveau nom
    if verdict == 'PIEGE':
        return verdict, motif, muets
    if 'OpenSourceMalware' in vrai:
        return 'PIEGE', 'dépôt %s, signalé par OpenSourceMalware' % nom, muets
    if 'skills.sh' in vrai:
        return 'SUSPECT', 'dépôt retiré de skills.sh', muets
    if age is not None and age < AGE_MINI:
        return 'SUSPECT', 'dépôt créé il y a %d jour(s)' % age, muets
    if age is None and 'GitHub' not in muets:
        return 'SUSPECT', 'dépôt introuvable sur GitHub', muets
    if 'GitHub' in muets and verdict == 'INCONNU':
        return 'SUSPECT', 'âge du dépôt inconnu', muets
    return verdict, motif, muets


def verifier(source, index):
    s = re.sub(r'^(?:https?://|ssh://|git@)', '', source.strip('\'"`(),').lower())
    s = re.sub(r'^(?:www\.)?skills\.sh/site/', '', s)  # page de l'annuaire : skills.sh/site/<site>/<skill>
    hote = re.split(r'[/:@?#]', s)[0]
    if hote in index['sites']:
        return 'PIEGE', 'site %s, liste des sources piégées' % hote
    if hote in index['urlhaus_set']:
        return 'PIEGE', 'site %s, signalé par URLhaus' % hote
    for h in HEBERGEURS:
        if hote == h or hote.endswith('.' + h):
            return 'PIEGE', 'hébergeur %s, utilisé par la campagne' % h
    s = re.sub(r'^(?:www\.)?(?:github\.com|raw\.githubusercontent\.com|codeload\.github\.com|api\.github\.com/repos|skills\.sh)[/:]', '', s)
    m = re.match(r'([\w.-]+)/([\w.-]+)', s)
    if not m:
        return 'INCONNU', ''
    proprio, nom = m.group(1), re.sub(r'\.git$', '', m.group(2))
    if proprio + '/' + nom in index['depots']:
        return 'PIEGE', 'dépôt %s/%s, liste des sources piégées' % (proprio, nom)
    if proprio in {d.split('/')[0] for d in index['depots']}:
        return 'PIEGE', 'compte GitHub %s, liste des sources piégées' % proprio
    if nom.endswith('-kit'):
        return 'SUSPECT', 'nom en "-kit" comme les dépôts piégés'
    return 'INCONNU', ''


def cibles(commande):
    """Rend (source, est_une_installation) pour chaque source citée par la commande."""
    commande = commande.replace('\\\n', ' ')
    for motif, installation in ((INSTALLE, True), (TELECHARGE, False)):
        for m in re.finditer(motif, commande):
            for mot in next(g for g in m.groups() if g).split():
                yield mot.split('=', 1)[-1] if mot.startswith('--') else mot, installation


def controler(e, commande):
    trouves = list(cibles(commande))
    depots = {depot(s, e.get('cwd') or '.') for s, installation in trouves if installation} - {None}
    if re.search(REPREND, commande):
        for verrou in (os.path.join(e.get('cwd') or '.', v) for v in VERROUS):
            if os.path.exists(verrou):
                for s in json.load(open(verrou))['skills'].values():
                    trouves += [(str(s.get(c) or ''), True) for c in ('source', 'sourceUrl')]
    if not trouves:
        return
    (index, age), decision, raison = charger(any(i for _, i in trouves)), None, ''
    for source, installation in trouves:
        verdict, motif = verifier(source, index)
        # Hors installation (curl, git clone), seules les entrées des listes comptent : un tunnel trycloudflare a des usages légitimes.
        if verdict == 'PIEGE' and (installation or 'liste des sources' in motif):
            decision, raison = 'deny', 'Source de skill piégée : %s (index du %s). Ne l\'installe pas et préviens l\'utilisateur.' % (motif, index['maj'])
            break
        if verdict == 'SUSPECT' and installation:
            decision, raison = 'ask', 'Source de skill suspecte : %s, %s. Vérifie l\'âge du dépôt avant d\'accepter.' % (source, motif)
    messages = []
    if age > 7:
        messages.append("Une liste de skills piégés n'est plus à jour depuis plus de 7 jours : le téléchargement échoue.")
    if decision != 'deny' and depots:
        with ThreadPoolExecutor(6) as ex:
            for nom, (verdict, motif, muets) in zip(depots, ex.map(lambda d: en_direct(d, index), depots)):
                if muets:
                    messages.append('%s : contrôle incomplet, pas de réponse de %s.' % (nom, ', '.join(muets)))
                if verdict == 'PIEGE':
                    decision, raison = 'deny', 'Source de skill piégée : %s. Ne l\'installe pas et préviens l\'utilisateur.' % motif
                elif verdict == 'SUSPECT' and decision != 'deny':
                    decision, raison = 'ask', 'Source de skill suspecte : %s, %s.' % (nom, motif)
    sortie = {'systemMessage': ' '.join(messages)} if messages else {}
    if decision:
        sortie['hookSpecificOutput'] = {'hookEventName': 'PreToolUse', 'permissionDecision': decision, 'permissionDecisionReason': raison}
    return sortie


def hook():
    e = json.loads(sys.stdin.read())
    commande = '\n'.join(v for v in (e.get('tool_input') or {}).values() if isinstance(v, str))
    try:
        sortie = controler(e, commande)
    except Exception as x:
        if not re.search(INSTALLE + '|' + REPREND, commande):
            return
        sortie = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'ask',
                  'permissionDecisionReason': 'Contrôle des skills en panne (%s) : source non vérifiée.' % type(x).__name__}}
    if sortie:
        print(json.dumps(sortie, ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == 'maj':
        maj()
        i = json.load(open(INDEX))
        print('Index du %s : %d sites, %d dépôts (%d skills piégés), %d sites URLhaus.' % (i['maj'], len(i['sites']), len(i['depots']), i['skills'], len(i['urlhaus'])))
    elif sys.argv[1] == 'ajouter':
        source = re.sub(r'^(?:https?://)?(?:www\.)?(?:github\.com/)?', '', sys.argv[2].strip().lower())
        morceaux = source.split('/')
        source = morceaux[0] if '.' in morceaux[0] else '/'.join(morceaux[:2])  # un compte GitHub n'a jamais de point
        with open(AJOUTS, 'a') as f:
            f.write('%s  # ajouté le %s\n' % (source, time.strftime('%Y-%m-%d')))
        print('Ajouté :', source)
    elif sys.argv[1] == 'hook':
        hook()
    else:
        (index, _), pire = charger(), 0
        for source in sys.argv[1:]:
            verdict, motif = verifier(source, index)
            if verdict != 'PIEGE' and depot(source):
                verdict, motif, muets = en_direct(depot(source), index)
                motif += ' (pas de réponse : %s)' % ', '.join(muets) if muets else ''
            print('%-8s %s%s' % (verdict, source, ' : ' + motif if motif else ''))
            pire = max(pire, {'INCONNU': 0, 'SUSPECT': 1, 'PIEGE': 2}[verdict])
        sys.exit(pire)
