"""
Raccourci « Planifier une tâche » (OPERAPLUS).

L'utilisateur choisit une tâche de son institution, puis la méthode :
  - jalons : ouvre directement la saisie de l'opération et de ses jalons (/planifier/jalons/<id>/) :
              la page de la tâche est servie avec sa fenêtre de saisie DÉJÀ ouverte (aucun bouton à cliquer)
  - étapes : ouvre le formulaire par étapes (/planifier/etapes/<id>/ → la vue define_etape)
Après l'enregistrement, une carte « Opération enregistrée : tâche suivante ? » ramène ici (retour automatique),
avec la tâche suivante déjà sélectionnée : on enchaîne les tâches sans repasser par le menu.
Ainsi il n'a plus à descendre la liste des entités (programme → action → … → tâche).

La page reçoit toutes les tâches en une fois (JSON) : recherche, filtres et tri sont instantanés côté navigateur.
À placer dans ctn_bpf/ ; brancher urls_planifier.py dans les urls du projet.
"""
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render

from .models import (Entity, EntityHierachie, EtapeOperation, InsitutionEntities, JalonOperation, Operation,
                     Structure, Tache)

MODES = ('jalons', 'etapes')
MAX_TACHES = 3000          # garde-fou : au-delà, la page reste utilisable (recherche), mais n'envoie que les plus récentes


def _basis(request):
    from .views import basis            # import tardif : évite l'import circulaire avec views.py
    return basis(request)


def taches_de_institution(institution):
    """Toutes les tâches dont le type est déclaré dans l'institution active (cloisonnement fail-closed)."""
    types = InsitutionEntities.objects.filter(
        m_institution=institution, m_entity_type__is_tache=True
    ).values_list('m_entity_type_id', flat=True)
    return Tache.objects.filter(m_type_entity_id__in=list(types))


def url_formulaire(tache_id, mode):
    if mode == 'etapes':
        return f'/planifier/etapes/{tache_id}/'
    return f'/planifier/jalons/{tache_id}/'


def _nom(entite):
    try:
        nom = (entite.get_name() or '').strip(' -')
    except Exception:
        nom = ''
    return nom or (entite.m_nom or '').strip() or f'Élément n° {entite.id}'


def _chemins(ids):
    """{id tâche: [noms des parents, du plus haut au plus proche]} en une requête par niveau (pas une par tâche)."""
    parent = {}
    a_voir, vus = set(ids), set()
    while a_voir:
        vus |= a_voir
        suivants = set()
        for sub, sup in (EntityHierachie.objects.filter(m_sub_entity_id__in=a_voir, m_sup_entity__isnull=False)
                         .order_by('id').values_list('m_sub_entity_id', 'm_sup_entity_id')):
            if sub not in parent:
                parent[sub] = sup
                if sup not in vus:
                    suivants.add(sup)
        a_voir = suivants
    noms = {e.id: _nom(e) for e in Entity.objects.filter(id__in=set(parent.values())).select_related('m_type_entity')}
    resultat = {}
    for i in ids:
        chemin, courant, garde = [], parent.get(i), 0
        while courant and garde < 20:                 # garde : une boucle dans la hiérarchie ne bloque pas la page
            chemin.append(noms.get(courant, ''))
            courant, garde = parent.get(courant), garde + 1
        resultat[i] = [c for c in reversed(chemin) if c]
    return resultat


def donnees_taches(taches):
    taches = list(taches)
    ids = [t.id for t in taches]
    n_ops = dict(Operation.objects.filter(tache_id__in=ids).values('tache_id')
                 .annotate(n=Count('id')).values_list('tache_id', 'n'))
    n_jal = dict(JalonOperation.objects.filter(operation__tache_id__in=ids, actif=True)
                 .values('operation__tache_id').annotate(n=Count('operation_id', distinct=True))
                 .values_list('operation__tache_id', 'n'))
    n_eta = dict(EtapeOperation.objects.filter(operation__tache_id__in=ids)
                 .values('operation__tache_id').annotate(n=Count('operation_id', distinct=True))
                 .values_list('operation__tache_id', 'n'))
    chemins = _chemins(ids)
    return [{
        'id': t.id,
        'nom': _nom(t),
        'chemin': chemins.get(t.id, []),
        'structure': t.structure_id or 0,
        'structure_nom': t.structure.nom if t.structure_id and t.structure else '',
        'ops': n_ops.get(t.id, 0),
        'jalons': n_jal.get(t.id, 0),
        'etapes': n_eta.get(t.id, 0),
        'ordre': i,                                    # ordre « récemment modifiées d'abord »
    } for i, t in enumerate(taches)]


def _entier(valeur):
    valeur = str(valeur or '').strip()
    return int(valeur) if valeur.isdigit() else None


@login_required(login_url='/log_account')
def planifier_taches(request):
    context = _basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return redirect('/no_institution/')

    taches = taches_de_institution(institution)
    tache_id = _entier(request.GET.get('tache'))
    fait = _entier(request.GET.get('fait'))          # tâche qui vient d'être planifiée (retour automatique)
    mode = request.GET.get('mode') if request.GET.get('mode') in MODES else ''

    # « Ouvrir » : redirection vers le bon formulaire, uniquement pour une tâche de l'institution
    erreur = ''
    if request.GET.get('aller'):
        if tache_id and mode and taches.filter(id=tache_id).exists():
            return redirect(url_formulaire(tache_id, mode))
        if not tache_id or not taches.filter(id=tache_id).exists():
            erreur = "Choisissez d'abord une tâche dans la liste."
        else:
            erreur = "Choisissez la méthode : par jalons ou par étapes."

    liste = taches.select_related('structure', 'm_type_entity').order_by('-m_date_modif', '-id')
    total = liste.count()
    donnees = donnees_taches(liste[:MAX_TACHES])

    context.update({
        'plx_donnees': donnees,
        'plx_total': total,
        'plx_tronque': total > MAX_TACHES,
        'plx_structures': list(Structure.objects.filter(institution=institution).order_by('nom').values('id', 'nom')),
        'plx_tache': tache_id or '',
        'plx_mode': mode,
        'plx_erreur': erreur,
        'plx_fait': fait if fait and any(d['id'] == fait for d in donnees) else '',
        'plx_kpi': {
            'taches': total,
            'a_planifier': sum(1 for d in donnees if not d['ops']),
            'jalons': sum(d['jalons'] for d in donnees),
            'etapes': sum(d['etapes'] for d in donnees),
        },
    })
    return render(request, 'planifier-taches.html', context)


# ------------------------------------------------------------------ saisie par jalons, ouverte d'office
# Script ajouté à la page de la tâche rendue par views.ges_taches : il ouvre la fenêtre #monModal (saisie rapide :
# opération + jalons) dès que la page est lue, en pleine page, puis remet l'adresse /taches/<id>/ (un rechargement
# après l'enregistrement revient donc sur la page normale de la tâche). Fonctionne quel que soit le gabarit utilisé.
OUVERTURE_JALONS = """
<style id="plx-saisie-jalons">
  html.plx-saisie-jalons #monModal::backdrop { background: var(--lm-canvas, #f3f4f6); -webkit-backdrop-filter: none; backdrop-filter: none; }
  html.plx-saisie-jalons #monModal { margin-top: 18px; box-shadow: 0 30px 70px -40px rgba(15, 23, 42, .45); }
</style>
<script>
(function () {
  var racine = document.documentElement, fait = false;
  racine.classList.add('plx-saisie-jalons');
  function ouvrir() {
    if (fait) return; fait = true;
    try { history.replaceState(null, '', '/taches/__ID__/'); } catch (e) {}
    var fen = document.getElementById('monModal');
    if (!fen) { racine.classList.remove('plx-saisie-jalons'); return; }
    fen.addEventListener('close', function () { racine.classList.remove('plx-saisie-jalons'); }, { once: true });
    if (!fen.open) { try { fen.showModal(); } catch (e) { fen.setAttribute('open', ''); } }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ouvrir); else ouvrir();
})();
</script>
"""


# Script de retour : repère l'enregistrement réussi (/save_operation/ ou /save_operation_step/), puis affiche dans la
# fenêtre de succès une carte « Opération enregistrée : tâche suivante ? » avec un retour automatique vers /planifier/.
# La redirection automatique d'origine vers /taches/<id>/ (formulaire par étapes) est neutralisée pendant ce retour.
RETOUR_APRES_SAISIE = r"""
<style id="plx-retour-style">
  .plx-retour { position: relative; overflow: hidden; margin-top: 16px; padding: 14px 16px 16px; border-radius: 14px; background: #fff; color: #101828;
                border: 1px solid #e6e9ef; box-shadow: 0 14px 30px -22px rgba(16, 24, 40, .5); font: 14px/1.45 inherit; text-align: left;
                display: flex; flex-wrap: wrap; align-items: center; gap: 12px 16px; animation: plxRetour .35s cubic-bezier(.22, 1, .36, 1); }
  .plx-retour.flottante { position: fixed; z-index: 2147483000; left: 50%; bottom: 22px; transform: translateX(-50%); width: min(560px, calc(100vw - 24px)); margin: 0; }
  @keyframes plxRetour { from { opacity: 0; translate: 0 8px; } }
  .plx-retour-ic { width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; flex: none; background: #e8f5f2; color: #2A8A7D; }
  .plx-retour-ic svg { width: 20px; height: 20px; }
  .plx-retour-tx { flex: 1 1 220px; min-width: 0; }
  .plx-retour-tx b { display: block; font-size: 14.5px; font-weight: 750; }
  .plx-retour-tx span { font-size: 13px; color: #667085; }
  .plx-retour-tx em { font-style: normal; font-weight: 700; color: #101828; font-variant-numeric: tabular-nums; }
  .plx-retour-bt { display: flex; gap: 8px; flex-wrap: wrap; }
  .plx-retour-bt button { height: 38px; padding: 0 14px; border-radius: 10px; font: inherit; font-size: 13.5px; font-weight: 700; cursor: pointer; }
  .plx-retour-go { border: 0; background: var(--nav-bg-color, #123A37); color: #fff; }
  .plx-retour-go:hover { filter: brightness(1.12); }
  .plx-retour-reste { border: 1px solid #e6e9ef; background: #fff; color: #344054; }
  .plx-retour-reste:hover { border-color: #98a2b3; }
  .plx-retour-barre { position: absolute; left: 0; bottom: 0; height: 3px; width: 100%; background: var(--primary-color, #E48B0C); transform-origin: left; }
  @media (prefers-reduced-motion: reduce) { .plx-retour { animation: none; } }
</style>
<script>
(function () {
  var ID = __ID__, MODE = '__MODE__', DUREE = 8, arme = false, montre = false;
  var CIBLE = '/planifier/?fait=' + ID + '&mode=' + MODE;
  var fetch0 = window.fetch, minuterie0 = window.setTimeout;
  if (fetch0) window.fetch = function (ressource) {
    var url = String((ressource && ressource.url) || ressource || ''), promesse = fetch0.apply(this, arguments);
    if (/\/save_operation(_step)?\/?(\?|$)/.test(url)) {
      promesse.then(function (r) {                // ce rappel passe AVANT celui de la page : la redirection d'origine est déjà neutralisée
        if (!r.ok) return;
        arme = true;
        r.clone().json().then(function (d) { if (d && d.status === 'success') attendre(); else arme = false; })
                        .catch(function () { arme = false; });
      }).catch(function () {});
    }
    return promesse;
  };
  window.setTimeout = function (fn) {              // pendant le retour : la redirection d'origine vers /taches/ est ignorée
    if (arme && typeof fn === 'function' && String(fn).indexOf('/taches/') > -1) return 0;
    return minuterie0.apply(window, arguments);
  };
  function hote() {
    var d = document.getElementById('meal-opera');
    if (d && d.open) return d.querySelector(':scope > div') || d;
    var s = document.getElementById('statusModal');
    if (s && !s.classList.contains('hidden')) return s.querySelector(':scope > div') || s;
    return null;
  }
  function attendre() {
    var essais = 0;
    (function boucle() {
      if (montre) return;
      var h = hote();
      if (h) return carte(h);
      if (++essais > 120) return carte(null);          // ~24 s sans fenêtre de succès : carte flottante
      minuterie0(boucle, 200);
    })();
  }
  function carte(h) {
    montre = true;
    var c = document.createElement('div'); c.className = 'plx-retour' + (h ? '' : ' flottante'); c.setAttribute('role', 'status');
    c.innerHTML = '<span class="plx-retour-ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg></span>'
      + '<span class="plx-retour-tx"><b>Opération enregistrée</b><span>On planifie la tâche suivante ? Retour automatique dans <em>' + DUREE + '</em> s.</span></span>'
      + '<span class="plx-retour-bt"><button type="button" class="plx-retour-go">Tâche suivante</button>'
      + '<button type="button" class="plx-retour-reste">' + (MODE === 'etapes' ? 'Voir la tâche' : 'Rester ici') + '</button></span>'
      + '<i class="plx-retour-barre" aria-hidden="true"></i>';
    (h || document.body).appendChild(c);
    var reste = DUREE, pause = false, em = c.querySelector('em'), barre = c.querySelector('.plx-retour-barre');
    barre.animate([{ transform: 'scaleX(1)' }, { transform: 'scaleX(0)' }], { duration: DUREE * 1000, fill: 'forwards' });
    var anim = barre.getAnimations()[0];
    var tic = setInterval(function () {
      if (pause) return;
      reste -= 1; em.textContent = Math.max(reste, 0);
      if (reste <= 0) { clearInterval(tic); location.href = CIBLE; }
    }, 1000);
    c.addEventListener('mouseenter', function () { pause = true; if (anim) anim.pause(); });
    c.addEventListener('mouseleave', function () { pause = false; if (anim) anim.play(); });
    c.querySelector('.plx-retour-go').addEventListener('click', function () { clearInterval(tic); location.href = CIBLE; });
    c.querySelector('.plx-retour-reste').addEventListener('click', function () {
      clearInterval(tic); arme = false;
      if (MODE === 'etapes') { location.href = '/taches/' + ID + '/'; return; }
      c.remove();
    });
    c.querySelector('.plx-retour-go').focus({ preventScroll: true });
  }
})();
</script>
"""


def injecter(reponse, bloc):
    """Ajoute un bloc juste avant </body> d'une réponse HTML complète."""
    if getattr(reponse, 'streaming', False) or reponse.status_code != 200 or 'html' not in reponse.get('Content-Type', 'text/html'):
        return reponse
    charset = reponse.charset or 'utf-8'
    html = reponse.content.decode(charset)
    i = html.lower().rfind('</body>')
    html = html[:i] + bloc + html[i:] if i >= 0 else html + bloc
    reponse.content = html.encode(charset)
    if reponse.has_header('Content-Length'):
        reponse['Content-Length'] = str(len(reponse.content))
    return reponse


def _retour(tache_id, mode):
    return RETOUR_APRES_SAISIE.replace('__ID__', str(int(tache_id))).replace('__MODE__', mode)


def injecter_ouverture(reponse, tache_id):
    """Saisie par jalons : ouverture immédiate de la fenêtre + retour automatique après l'enregistrement."""
    return injecter(reponse, OUVERTURE_JALONS.replace('__ID__', str(int(tache_id))) + _retour(tache_id, 'jalons'))


@login_required(login_url='/log_account')
def planifier_jalons(request, tache_id):
    context = _basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return redirect('/no_institution/')
    if not taches_de_institution(institution).filter(id=tache_id).exists():       # fail-closed
        return redirect('/planifier/')
    from .views import ges_taches               # la vraie page de la tâche, avec son formulaire et ses droits
    return injecter_ouverture(ges_taches(request, tache_id), tache_id)


@login_required(login_url='/log_account')
def planifier_etapes(request, tache_id):
    context = _basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return redirect('/no_institution/')
    if not taches_de_institution(institution).filter(id=tache_id).exists():       # fail-closed
        return redirect('/planifier/')
    from .views import define_etape             # le vrai formulaire par étapes
    return injecter(define_etape(request, tache_id), _retour(tache_id, 'etapes'))
