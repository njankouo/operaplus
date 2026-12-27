"""
Retire de ctn_bpf/urls.py (et des autres fichiers d'URL) les routes des anciennes vues « transaction »,
puis vérifie que chaque views.xxx cité dans les URL existe bien dans views.py.

À lancer à la racine du projet (là où se trouve manage.py) :
    python nettoyer_urls.py
Une copie de sauvegarde de chaque fichier modifié est faite à côté (…py.avant-jalons).
"""
import ast
import pathlib
import re
import shutil

APP = pathlib.Path('ctn_bpf')
VUES_SUPPRIMEES = {
    'transactions', 'ValidTransaction', 'UpdateTransaction', 'supprimer_transaction', 'count_transaction_a_valider',
    'send_mail_relance', 'retard_transaction_personnel', 'transaction', 'validation_transaction', 'count_transaction',
    'send_transaction', 'save_transaction', 'get_transaction_data', 'add_transaction', 'save_transaction_ajax',
}
fichiers_urls = sorted(p for p in APP.glob('urls*.py'))

# 1. retirer les lignes path(...) qui pointent vers une vue supprimée
motif = re.compile(r'^\s*path\(.*\bviews\.(' + '|'.join(sorted(VUES_SUPPRIMEES, key=len, reverse=True)) + r')\b.*$')
for f in fichiers_urls:
    lignes = f.read_text(encoding='utf-8').splitlines(keepends=True)
    gardees = [l for l in lignes if not motif.match(l)]
    if len(gardees) != len(lignes):
        shutil.copy(f, f.with_suffix('.py.avant-jalons'))
        f.write_text(''.join(gardees), encoding='utf-8')
        for l in lignes:
            if motif.match(l):
                print(f'{f} : retiré  {l.strip()}')

# 2. vérifier que toutes les vues citées existent
arbre = ast.parse((APP / 'views.py').read_text(encoding='utf-8'))
noms = set()
for n in arbre.body:
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        noms.add(n.name)
    elif isinstance(n, (ast.Import, ast.ImportFrom)):
        noms |= {(a.asname or a.name).split('.')[0] for a in n.names}
    elif isinstance(n, ast.Assign):
        noms |= {x.id for x in n.targets if isinstance(x, ast.Name)}

manquantes = 0
for f in fichiers_urls:
    for i, l in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
        if l.strip().startswith('#'):
            continue
        for nom in re.findall(r'\bviews\.(\w+)', l):
            if nom not in noms:
                manquantes += 1
                print(f'⚠ {f}:{i} : views.{nom} n\'existe pas  →  {l.strip()}')
print('URL : chaque vue citée existe.' if not manquantes else f'URL : {manquantes} référence(s) à corriger (voir ci-dessus).')

# 3. gabarits qui pointent encore vers une adresse supprimée (sinon : NoReverseMatch ou page 404)
NOMS_SUPPRIMES = ['transactions', 'valid-transaction', 'update_transaction', 'supprimer-transaction', 'count_transaction_a_valider',
                  'send-mail', 'details-retard-transaction', 'transaction', 'validation_transaction', 'count_transaction',
                  'send-transaction', 'save_transaction', 'transaction-data', 'add_transaction', 'transaction-rapport']
url_tag = re.compile(r"""{%\s*url\s+['"](""" + '|'.join(map(re.escape, NOMS_SUPPRIMES)) + r""")['"]""")
chemin = re.compile(r"""['"/](transactions?|valid-transaction|update_transaction|supprimer-transaction|count_transaction_a_valider|"""
                    r"""relancer_transaction|details-retard-transaction|validation_transaction|send-transaction|save_transaction|"""
                    r"""add_transaction|transaction-rapport|api/transactions)/""")
a_corriger = 0
for g in sorted(pathlib.Path('.').rglob('*.html')):
    if 'node_modules' in g.parts or 'staticfiles' in g.parts:
        continue
    for i, l in enumerate(g.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
        if url_tag.search(l) or chemin.search(l):
            a_corriger += 1
            print(f'✎ {g}:{i} : {l.strip()[:140]}')
print('Gabarits : aucun lien vers une adresse supprimée.' if not a_corriger
      else f'Gabarits : {a_corriger} ligne(s) à corriger ou gabarit(s) à supprimer (voir ci-dessus).')
