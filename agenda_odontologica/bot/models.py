from django.db import models

class ChatState(models.Model):
    phone = models.CharField(max_length=30, unique=True)  # ej: "whatsapp:+593991075018"
    step = models.CharField(max_length=50, default="START")
    data = models.JSONField(default=dict)                 # datos temporales del registro
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.phone} ({self.step})"