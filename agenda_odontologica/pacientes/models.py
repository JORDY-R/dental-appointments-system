from django.db import models
from datetime import date

class Paciente(models.Model):
    SEXO_CHOICES = [
        ("Masculino", "Masculino"),
        ("Femenino", "Femenino"),
        ("Prefiero no decirlo", "Prefiero no decirlo"),
    ]
    sexo              = models.CharField(max_length=25, choices=SEXO_CHOICES,
                                         default="Prefiero no decirlo", db_index=True)
    fecha_nacimiento  = models.DateField(null=True, blank=True, db_index=True)

    nombres        = models.CharField(max_length=120)
    apellidos      = models.CharField(max_length=120)
    cedula         = models.CharField(max_length=10, blank=True, db_index=True)
    telefono       = models.CharField(max_length=20, blank=True, db_index=True)
    email          = models.EmailField(blank=True, db_index=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, db_index=True)

    # marca si el paciente es nuevo para que parpadee en el panel
    es_nuevo       = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["apellidos", "nombres"]

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}".strip()

    def __str__(self):
        return self.nombre_completo
