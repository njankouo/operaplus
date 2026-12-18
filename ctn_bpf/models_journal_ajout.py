# ===================== À AJOUTER À LA FIN DE models.py (ajout) =====================
# Journal des modifications : qui a changé quelle donnée, quand, avant -> après.
# Puis : python manage.py makemigrations ctn_bpf && python manage.py migrate

class JournalModification(models.Model):
    CREATION, MODIFICATION, SUPPRESSION, CONNEXION = 'creation', 'modification', 'suppression', 'connexion'
    ACTIONS = [(CREATION, "Création"), (MODIFICATION, "Modification"), (SUPPRESSION, "Suppression"), (CONNEXION, "Connexion")]

    date = models.DateTimeField(auto_now_add=True, db_index=True)
    institution = models.ForeignKey(Institution, on_delete=models.SET_NULL, null=True, blank=True, related_name='journal')
    utilisateur = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    nom_utilisateur = models.CharField(max_length=255, blank=True)       # gardé même si le compte est supprimé
    action = models.CharField(max_length=12, choices=ACTIONS, db_index=True)
    modele = models.CharField("type d'objet", max_length=80, db_index=True)
    objet_id = models.CharField(max_length=64, blank=True, db_index=True)
    objet_libelle = models.CharField(max_length=255, blank=True)
    changements = models.JSONField(default=dict, blank=True)              # {champ: [avant, après]}
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    chemin = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-date', '-id']
        indexes = [models.Index(fields=['institution', '-date'])]
        verbose_name = "entrée du journal"
        verbose_name_plural = "journal des modifications"

    def __str__(self):
        return f"{self.date:%d/%m/%Y %H:%M} — {self.nom_utilisateur} — {self.get_action_display()} {self.modele} #{self.objet_id}"
