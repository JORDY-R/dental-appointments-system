from django.contrib import admin
from .models import Paciente

@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):
    list_display = ("id", "nombres", "apellidos", "cedula", "telefono", "email", "fecha_creacion")
    search_fields = ("nombres", "apellidos", "cedula", "telefono", "email")
    list_filter = ("fecha_creacion",)
    ordering = ("-id",)
