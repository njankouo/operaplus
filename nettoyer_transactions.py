# -*- coding: utf-8 -*-
"""
Ménage des « transactions » dans les gabarits. À lancer à la RACINE du projet (là où est manage.py) :

    python nettoyer_transactions.py            # montre ce qui sera fait, ne touche à rien
    python nettoyer_transactions.py --appliquer

1. details-operation.html et planification/results_fragment.html : la vue envoie désormais « jalons »
   (et non plus « transaction ») → le nom de variable est remplacé, une copie .avant-jalons est gardée.
   Les lignes qui lisent un CHAMP d'une ancienne transaction (t.valeur, t.date…) sont listées :
   envoyez-moi ces deux fichiers si la liste n'est pas vide, je fais la correspondance avec les champs des jalons.
2. Les 6 anciens gabarits de transactions sont DÉPLACÉS (pas supprimés) dans _corbeille_transactions/,
   seulement si plus aucun fichier .py ou .html ne les cite.
"""
import pathlib, re, shutil, sys

APPLIQUER = '--appliquer' in sys.argv
RACINE = pathlib.Path('.').resolve()
A_RENOMMER = ['details-operation.html', 'results_fragment.html']
OBSOLETES = ['transaction.html', 'transactions.html', 'validation-transaction.html', 'transaction_valid.html',
             'retard_transaction.html', 'delay-transaction.html']
IGNORER = {'_corbeille_transactions', 'node_modules', '.git', 'venv', '.venv', 'env', 'staticfiles', 'media'}

def fichiers(motif):
    for f in RACINE.rglob(motif):
        if not IGNORER.intersection(f.parts):
            yield f

# variable de gabarit « transaction » (pas « etat_transaction », pas « db_transaction », pas « transactions »)
VAR = re.compile(r'(?<![\w.])transaction(?![\w])')
CHAMP = re.compile(r'\b(t|tr|trans|transaction|item|x)\.(valeur|value|montant|date|date_transaction|etat|m_value|commentaire)\b')

print('== 1. Variable « transaction » → « jalons » ==')
for nom in A_RENOMMER:
    for f in fichiers(nom):
        texte = f.read_text(encoding='utf-8')
        lignes = [(i, l.strip()) for i, l in enumerate(texte.splitlines(), 1) if VAR.search(l) and ('{{' in l or '{%' in l)]
        if not lignes:
            print(f'  {f.relative_to(RACINE)} : rien à changer'); continue
        print(f'  {f.relative_to(RACINE)} : {len(lignes)} ligne(s)')
        for i, l in lignes:
            print(f'     l.{i}: {l[:120]}')
        suspects = [(i, l.strip()) for i, l in enumerate(texte.splitlines(), 1) if CHAMP.search(l)]
        for i, l in suspects:
            print(f'     ⚠ champ d’une ancienne transaction, l.{i}: {l[:120]}')
        if APPLIQUER:
            shutil.copy2(f, f.with_suffix(f.suffix + '.avant-jalons'))
            nouveau = re.sub(r'(\{\{[^}]*\}\}|\{%[^%]*%\})', lambda m: VAR.sub('jalons', m.group(0)), texte)
            f.write_text(nouveau, encoding='utf-8')
            print('     → remplacé (copie : .avant-jalons)')

print('\n== 2. Anciens gabarits de transactions ==')
sources = {p: p.read_text(encoding='utf-8', errors='ignore') for ext in ('*.py', '*.html') for p in fichiers(ext)}   # lus une fois
for nom in OBSOLETES:
    for f in fichiers(nom):
        if 'templates' not in f.parts:
            continue
        motif = re.compile(r'(?<![\w-])' + re.escape(nom))          # « transaction.html » ≠ « delay-transaction.html »
        cites = [s for s, txt in sources.items() if s != f and s.name not in OBSOLETES and motif.search(txt)]
        if cites:
            print(f'  {f.relative_to(RACINE)} : GARDÉ, encore cité par ' + ', '.join(str(c.relative_to(RACINE)) for c in cites[:4]))
            continue
        cible = RACINE / '_corbeille_transactions' / f.relative_to(RACINE)
        print(f'  {f.relative_to(RACINE)} → {cible.relative_to(RACINE)}')
        if APPLIQUER:
            cible.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(f), str(cible))

if not APPLIQUER:
    print('\nRien n’a été modifié. Relancez avec --appliquer.')
