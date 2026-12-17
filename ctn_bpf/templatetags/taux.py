"""Filtre de gabarit (ajout) : convertit un taux stocké en fraction (0.4567) en pourcentage (45.67).

Placer ce fichier dans ctn_bpf/templatetags/taux.py (avec un __init__.py vide dans le même dossier),
puis en haut du gabarit : {% load taux %}
Usage : {{ entity.taux_financier_valide|pourcent|floatformat:'-2' }}  ·  {% if tache.taux_financier|pourcent < 50 %}
"""
from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def pourcent(valeur):
    """Fraction -> pourcentage. Vide, None ou illisible -> 0 (jamais d'erreur à l'affichage)."""
    if valeur in (None, ''):
        return Decimal('0')
    try:
        return Decimal(str(valeur)) * 100
    except (InvalidOperation, ValueError, TypeError):
        return Decimal('0')
