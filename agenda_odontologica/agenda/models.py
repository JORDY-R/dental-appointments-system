# agenda/models.py
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import models
from django.conf import settings
from django.utils import timezone


def _local_tz() -> ZoneInfo:
    name = (
        getattr(settings, "LOCAL_TIME_ZONE", None)
        or getattr(settings, "TIME_ZONE", None)
        or "America/Guayaquil"
    )
    return ZoneInfo(name)


class Cita(models.Model):
    ESTADOS = [
        ("pendiente", "Pendiente"),
        ("reprogramada", "Reprogramada"),
        ("cancelada", "Cancelada"),
        ("no_asistido", "No asistió"),
        ("finalizada", "Finalizada"),
    ]

    # 👇 nuevo: métodos de pago
    METODO_PAGO_CHOICES = [
        ("efectivo", "Efectivo"),
        ("tarjeta", "Tarjeta"),
        ("transferencia", "Transferencia"),
    ]
    es_nueva = models.BooleanField(default=False, db_index=True)
    
    paciente   = models.ForeignKey("pacientes.Paciente", on_delete=models.CASCADE)
    odontologo = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    fecha_hora_inicio = models.DateTimeField()
    fecha_hora_fin    = models.DateTimeField(null=True, blank=True)

    estado         = models.CharField(max_length=20, choices=ESTADOS, default="pendiente")
    motivo         = models.CharField(max_length=200, blank=True)
    origen         = models.CharField(max_length=20, blank=True)
    creado_en      = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-fecha_hora_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["odontologo", "fecha_hora_inicio"],
                name="uniq_doctor_inicio",
            ),
        ]

    @staticmethod
    def _as_local(dt):
        if dt is None:
            return None
        tz = _local_tz()
        if timezone.is_naive(dt):
            return timezone.make_aware(dt, tz)
        return timezone.localtime(dt, tz)

    @staticmethod
    def _now_local(now=None):
        tz = _local_tz()
        base = now or timezone.now()
        return (
            timezone.localtime(base, tz)
            if timezone.is_aware(base)
            else timezone.make_aware(base, tz)
        )

    def save(self, *args, **kwargs):
        if not self.fecha_hora_fin and self.fecha_hora_inicio:
            self.fecha_hora_fin = self.fecha_hora_inicio + timedelta(minutes=30)
        super().save(*args, **kwargs)

    # -----------------------------
    # Estado visual corregido
    # -----------------------------
    def estado_runtime(self, now=None) -> str:
        estado = (self.estado or "pendiente")

        # Respeta estados finales
        if estado in {"finalizada", "no_asistido", "cancelada", "reprogramada"}:
            return estado

        if not self.fecha_hora_inicio or not self.fecha_hora_fin:
            return estado

        tz_now = self._now_local(now)
        ini = self._as_local(self.fecha_hora_inicio)
        fin = self._as_local(self.fecha_hora_fin)

        if tz_now < ini:
            return "pendiente"
        if ini <= tz_now < fin:
            return "proceso"

        # Si ya pasó la hora y no tiene estado final → mostrar Finalizada
        return "finalizada"

    @property
    def estado_visual(self) -> str:
        return self.estado_runtime()

    # campos extra (sin cambios, salvo el nuevo metodo_pago)
    descripcion       = models.TextField(blank=True)
    procedimiento     = models.CharField(max_length=200, blank=True)
    precio_aplicado   = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    # 👇 nuevo campo: por ahora todo sale como “Efectivo”
    metodo_pago = models.CharField(
        max_length=20,
        choices=METODO_PAGO_CHOICES,
        default="efectivo",
    )

    proximo_paso      = models.CharField(max_length=200, blank=True)
    observaciones     = models.TextField(blank=True)
    inicio_atencion   = models.DateTimeField(null=True, blank=True)
    fin_atencion      = models.DateTimeField(null=True, blank=True)
    duracion_real_min = models.PositiveIntegerField(null=True, blank=True)
