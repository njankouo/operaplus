"""
Calcul sûr des formules (remplace eval() dans models.py — faille C1).

Seuls sont acceptés : nombres, listes / tuples de nombres, + - * / // % **, comparaisons, and/or/not,
« x if condition else y », None/True/False, les variables fournies et une liste FERMÉE de fonctions.
Tout le reste (attributs, imports, chaînes, lambdas, compréhensions, indices…) est refusé avant tout calcul.
Les formules légitimes de la plateforme donnent exactement le même résultat qu'avec eval().
"""
import ast
import math
import operator

LONGUEUR_MAX = 5000          # caractères
NOEUDS_MAX = 3000            # taille de l'arbre de la formule
LISTE_MAX = 100_000          # éléments dans une liste
PUISSANCE_MAX = 64           # exposant maximal
ABS_MAX = 1e15               # valeur maximale manipulée


class FormuleRefusee(ValueError):
    """La formule contient quelque chose qui n'est pas un calcul autorisé."""


def _avg(elts):
    elts = list(elts)
    return sum(elts) / len(elts) if elts else 0


def _product(elts):
    r = 1
    for e in elts:
        r *= e
    return r


def _variance(elts):
    elts = list(elts)
    return sum(e * e for e in elts) - _avg(elts) * _avg(elts)      # même définition que dans models.py


def _is_null(elts):
    return all(e is None for e in elts)


def _borne(x):
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, (int, float)):
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return x
        if abs(x) > ABS_MAX:
            raise FormuleRefusee("résultat trop grand")
        return x
    if isinstance(x, (list, tuple)):
        if len(x) > LISTE_MAX:
            raise FormuleRefusee("liste trop longue")
        return x
    raise FormuleRefusee(f"type non autorisé : {type(x).__name__}")


FONCTIONS = {
    'sum': lambda e: sum(e), 'min': min, 'max': max, 'len': len, 'abs': abs, 'round': round,
    'int': int, 'float': float, 'sqrt': math.sqrt, 'log': math.log, 'exp': math.exp,
    'avg': _avg, 'mean': _avg, 'moyenne': _avg, 'product': _product, 'variance': _variance,
    'e_type': lambda e: math.sqrt(_variance(e)), 'is_null': _is_null,
}
CONSTANTES = {'None': None, 'True': True, 'False': False, 'none': None, 'true': True, 'false': False, 'pi': math.pi}

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNAIRE = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_}
_COMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
         ast.Gt: operator.gt, ast.GtE: operator.ge}


def evaluer(expression, variables=None, fonctions=None):
    """Calcule `expression` sans jamais exécuter de code. Lève FormuleRefusee si la formule sort du cadre."""
    if not isinstance(expression, str):
        raise FormuleRefusee("la formule doit être un texte")
    if len(expression) > LONGUEUR_MAX:
        raise FormuleRefusee("formule trop longue")
    try:
        arbre = ast.parse(expression.strip(), mode='eval')
    except SyntaxError as e:
        raise FormuleRefusee(f"formule mal écrite : {e.msg}") from None
    if sum(1 for _ in ast.walk(arbre)) > NOEUDS_MAX:
        raise FormuleRefusee("formule trop complexe")

    noms = dict(CONSTANTES)
    noms.update(variables or {})
    fcts = dict(FONCTIONS)
    fcts.update(fonctions or {})

    def calc(n):
        if isinstance(n, ast.Expression):
            return calc(n.body)
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) or n.value is None:
                return _borne(n.value)
            raise FormuleRefusee("seuls les nombres sont acceptés")
        if isinstance(n, ast.Name):
            if n.id in noms:
                return _borne(noms[n.id])
            raise FormuleRefusee(f"nom inconnu : {n.id}")
        if isinstance(n, (ast.List, ast.Tuple)):
            if len(n.elts) > LISTE_MAX:
                raise FormuleRefusee("liste trop longue")
            return [calc(e) for e in n.elts]
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            g, d = calc(n.left), calc(n.right)
            if isinstance(n.op, ast.Pow):
                if not isinstance(d, (int, float)) or abs(d) > PUISSANCE_MAX:
                    raise FormuleRefusee("exposant trop grand")
            if isinstance(n.op, ast.Mult) and (isinstance(g, list) or isinstance(d, list)):
                raise FormuleRefusee("multiplication de liste interdite")
            return _borne(_BIN[type(n.op)](g, d))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UNAIRE:
            return _borne(_UNAIRE[type(n.op)](calc(n.operand)))
        if isinstance(n, ast.BoolOp):
            vals = [calc(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Compare) and all(type(o) in _COMP for o in n.ops):
            g = calc(n.left)
            for op, droite in zip(n.ops, n.comparators):
                d = calc(droite)
                if not _COMP[type(op)](g, d):
                    return False
                g = d
            return True
        if isinstance(n, ast.IfExp):
            return calc(n.body) if calc(n.test) else calc(n.orelse)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            f = fcts.get(n.func.id)
            if f is None:
                raise FormuleRefusee(f"fonction non autorisée : {n.func.id}")
            return _borne(f(*[calc(a) for a in n.args]))
        raise FormuleRefusee(f"élément non autorisé : {type(n).__name__}")

    return calc(arbre)


def nombre(valeur):
    """Texte saisi -> nombre (comme int() de l'ancien code, en acceptant aussi les décimaux « 3,5 »)."""
    if isinstance(valeur, (int, float)):
        return valeur
    t = str(valeur).strip().replace('\u202f', '').replace(' ', '').replace(',', '.')
    f = float(t)
    return int(f) if f.is_integer() else f
