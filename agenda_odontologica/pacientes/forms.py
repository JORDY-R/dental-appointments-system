from django import forms
from django.core.exceptions import ValidationError
import re

from .models import Paciente

# ----------------- Config comunes -----------------
PERSONAL_DOMAINS = {
    "gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "icloud.com",
    "hotmail.es", "outlook.es", "yahoo.es"
}

def _normalize_ec_phone(raw: str) -> str:
    """
    Acepta:
      - 0999123456   -> +593999123456
      - 593999123456 -> +593999123456
      - +593999123456-> +593999123456
    """
    digits = re.sub(r"\D+", "", raw or "")

    # 0999… -> +593 999…
    if digits.startswith("0") and len(digits) == 10 and digits[1] == "9":
        return f"+593{digits[1:]}"

    # 5939… -> +593 9…
    if digits.startswith("593") and len(digits) == 12 and digits[3] == "9":
        return f"+593{digits[3:]}"

    # +5939…
    if (raw or "").strip().startswith("+593") and len(digits) == 12 and digits[3] == "9":
        return f"+593{digits[3:]}"

    raise ValidationError("Ingresa 09XXXXXXXX o +5939XXXXXXXX (ej.: 0999123456).")


def _validate_personal_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not email:
        return ""
    if " " in email or email.count("@") != 1:
        raise ValidationError("Ingresa un correo válido.")
    local, domain = email.split("@", 1)
    if not re.fullmatch(r"[A-Za-z0-9._%+\-]+", local):
        raise ValidationError("Ingresa un correo válido.")
    if domain not in PERSONAL_DOMAINS:
        raise ValidationError("Solo correos personales (gmail, hotmail, outlook, yahoo, icloud).")
    return email


# ----------------- Validadores de nombre/apellido -----------------
# Cada token permitido: letras (incluye tildes/ñ/ü), guión y apóstrofo, 2–25 chars
NAME_TOKEN_RE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ'-]{2,25}$")

def _normalize_name(value: str, field_label: str) -> str:
    """
    Normaliza y valida nombres/apellidos:
      - sin números ni símbolos extraños
      - máximo DOS palabras
      - cada palabra 2–25 chars; total 2–40
      - devuelve capitalizado (respeta guiones/apóstrofos)
    """
    value = (value or "").strip()
    parts = [p for p in re.split(r"\s+", value) if p]

    if not parts:
        raise ValidationError(f"Ingresa {field_label.lower()}.")
    if len(parts) > 2:
        raise ValidationError(f"Máximo dos {field_label.lower()}.")

    for tok in parts:
        if not NAME_TOKEN_RE.fullmatch(tok):
            raise ValidationError(
                f"{field_label} inválidos. Solo letras (incluye tildes/ñ), guión o apóstrofo. "
                f"Cada palabra entre 2 y 25 caracteres."
            )

    joined = " ".join(parts)
    if not (2 <= len(joined) <= 40):
        raise ValidationError(f"{field_label} deben tener entre 2 y 40 caracteres en total.")

    # Capitaliza cada palabra y sub-palabra separada por guión
    pretty = " ".join("-".join(seg.capitalize() for seg in p.split("-")) for p in parts)
    return pretty


# ----------------- Base para crear/editar -----------------
class _BasePacienteForm(forms.ModelForm):
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={
            "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
            "placeholder": "correo@dominio.com",
            "maxlength": 254,
            "autocomplete": "email",
        })
    )

    class Meta:
        model = Paciente
        # En "editar" sobreescribimos 'fields' para quitar la cédula
        fields = ["nombres", "apellidos", "cedula", "telefono", "email", "sexo", "fecha_nacimiento"]
        widgets = {
            "nombres": forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
                "placeholder": "Jhon / Jhon Felix",
                "maxlength": 40,  # endurecido
                "pattern": r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]{2,40}",
                "title": "Solo letras, espacios, guión o apóstrofo (2–40 caracteres).",
            }),
            "apellidos": forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
                "placeholder": "Bravo / Bravo Torres",
                "maxlength": 40,  # endurecido
                "pattern": r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]{2,40}",
                "title": "Solo letras, espacios, guión o apóstrofo (2–40 caracteres).",
            }),
            "cedula": forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
                "placeholder": "10 dígitos",
                "maxlength": 10,
                "inputmode": "numeric",
                "pattern": r"\d{10}",
                "oninput": 'this.value=this.value.replace(/\\D/g,"").slice(0,10)',
            }),
            "telefono": forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
                "placeholder": "+593991234567  (ingresa 09XXXXXXXX)",
                "inputmode": "tel",
            }),
            "sexo": forms.Select(attrs={
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
            }),
            "fecha_nacimiento": forms.DateInput(attrs={
                "type": "date",
                "class": "w-full rounded-xl border border-slate-300 px-3 py-2",
            }),
        }

    # ——— Normalizaciones / validaciones ———
    def clean_nombres(self):
        return _normalize_name(self.cleaned_data.get("nombres"), "Nombres")

    def clean_apellidos(self):
        return _normalize_name(self.cleaned_data.get("apellidos"), "Apellidos")

    def clean_cedula(self):
        raw = (self.cleaned_data.get("cedula") or "").strip()
        digits = re.sub(r"\D+", "", raw)
        if len(digits) != 10:
            raise ValidationError("La cédula debe tener exactamente 10 dígitos (solo números).")
        return digits

    def clean_telefono(self):
        raw = self.cleaned_data.get("telefono")
        if not raw:
            return ""
        return _normalize_ec_phone(raw)

    def clean_email(self):
        return _validate_personal_email(self.cleaned_data.get("email"))


# ----------------- Crear -----------------
class PacienteCreateForm(_BasePacienteForm):
    """Registro: cédula requerida y única (usa mismas validaciones que la base)."""

    def clean_cedula(self):
        digits = super().clean_cedula()
        if Paciente.objects.filter(cedula=digits).exists():
            raise ValidationError("Ya existe un paciente con esa cédula.")
        return digits

    def clean_fecha_nacimiento(self):
        from datetime import date
        fecha = self.cleaned_data.get("fecha_nacimiento")

        # Si el usuario no envía fecha, se permite vacío
        if not fecha:
            return None

        hoy = date.today()

        if fecha > hoy:
            raise ValidationError("La fecha no puede ser futura.")

        years = hoy.year - fecha.year - (
            (hoy.month, hoy.day) < (fecha.month, fecha.day)
        )
        if years < 5 or years > 120:
            raise ValidationError("La edad permitida es de 5 a 120 años.")

        return fecha

# ----------------- Editar (sin cédula) -----------------
class PacienteEditarForm(_BasePacienteForm):
    class Meta(_BasePacienteForm.Meta):
        fields = ["nombres", "apellidos", "telefono", "email", "sexo", "fecha_nacimiento"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Que no sean obligatorios al editar
        self.fields["sexo"].required = False
        self.fields["fecha_nacimiento"].required = False

    def clean_sexo(self):
        val = self.cleaned_data.get("sexo")
        # Si viene vacío, conserva el valor actual
        if val in (None, ""):
            return getattr(self.instance, "sexo", None)
        return val

    def clean_fecha_nacimiento(self):
        from datetime import date
        val = self.cleaned_data.get("fecha_nacimiento")
        hoy = date.today()

        # Si el usuario no envía nada, usamos la del registro (si existe)
        fecha = val or getattr(self.instance, "fecha_nacimiento", None)
        if not fecha:
            return None  # se permite desconocida

        if fecha > hoy:
            raise ValidationError("La fecha no puede ser futura.")

        years = hoy.year - fecha.year - ((hoy.month, hoy.day) < (fecha.month, fecha.day))
        if years < 5 or years > 120:
            raise ValidationError("La edad permitida es de 5 a 120 años.")

        return fecha
