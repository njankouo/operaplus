# =====================================================================================================
#  À AJOUTER dans ctn_bpf/models.py, juste APRÈS la classe JalonOperation,
#  puis :  python manage.py makemigrations ctn_bpf  &&  python manage.py migrate
#
#  Le fil d'un jalon : chaque soumission, validation, rejet et commentaire y est tracé
#  (qui, quand, quel taux). C'est l'historique affiché dans le dossier d'examen du validateur.
# =====================================================================================================

class CommentaireJalon(models.Model):
    SOUMISSION, VALIDATION, REJET, COMMENTAIRE = 'soumission', 'validation', 'rejet', 'commentaire'
    NATURES = [(SOUMISSION, 'Déclaration du réalisé'), (VALIDATION, 'Validation'), (REJET, 'Rejet'), (COMMENTAIRE, 'Commentaire')]

    jalon = models.ForeignKey(JalonOperation, on_delete=models.CASCADE, related_name='commentaires')
    auteur = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='commentaires_jalons')
    nature = models.CharField(max_length=12, choices=NATURES, default=COMMENTAIRE)
    texte = models.TextField(blank=True, default='')
    taux = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)   # taux déclaré au moment de l'échange
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['cree_le', 'id']
        indexes = [models.Index(fields=['jalon', 'cree_le'])]
        verbose_name = "échange sur un jalon"

    def __str__(self):
        return f"{self.get_nature_display()} · {self.jalon_id}"
