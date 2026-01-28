# pacientes/views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q

from django.http import JsonResponse, HttpResponseRedirect  # ← NUEVO
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

import json

from .utils import split_full_name, normalize_ec_phone, format_ec_e164

from django.utils.decorators import method_decorator
from django.views.generic import DetailView, UpdateView, CreateView
from django.utils import timezone
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages

from .models import Paciente
from agenda.models import Cita
from .forms import PacienteEditarForm, PacienteCreateForm
from datetime import datetime, date

# decoradores de roles
from usuarios.decorators import admin_o_recepcionista_required, admin_required


# ===================== PANEL / LISTA =====================

@admin_o_recepcionista_required
def panel(request):
    q = (request.GET.get('q') or '').strip()

    # Solo los pacientes marcados como nuevos (chatbot)
    nuevos_qs = Paciente.objects.filter(es_nuevo=True)
    nuevos_ids = list(nuevos_qs.values_list('id', flat=True))
    nuevos_total = len(nuevos_ids)

    qs = Paciente.objects.all().order_by('-id')
    if q:
        qs = qs.filter(
            Q(nombres__icontains=q) |
            Q(apellidos__icontains=q) |
            Q(cedula__icontains=q) |
            Q(telefono__icontains=q) |
            Q(email__icontains=q)
        )

    total = qs.count()
    paginator = Paginator(qs, 25)
    page_number = request.GET.get('page')
    pacientes = paginator.get_page(page_number)

    for p in pacientes.object_list:
        p.telefono_fmt = format_ec_e164(p.telefono or "")

    context = {
        'pacientes': pacientes,
        'total': total,
        'q': q,
        'nuevos_total': nuevos_total,
        'nuevos_ids': nuevos_ids,
    }

    return render(request, 'pacientes/panel.html', context)



@admin_o_recepcionista_required
def lista(request):
    return panel(request)


# ===================== API PARA CHATBOT =====================

@require_GET
def exists_paciente(request):
    raw = (request.GET.get('cedula') or '')
    cedula = ''.join(ch for ch in raw if ch.isdigit())
    if not cedula:
        return JsonResponse({"ok": False, "exists": False, "error": "cedula required"}, status=400)

    p = Paciente.objects.filter(cedula=cedula).first()
    if not p:
        return JsonResponse({"ok": True, "exists": False})

    full_name = f"{(p.nombres or '').strip()} {(p.apellidos or '').strip()}".strip()
    phone_fmt = format_ec_e164(p.telefono or "")

    return JsonResponse({
        "ok": True,
        "exists": True,
        "full_name": full_name,
        "email": (p.email or "").strip().lower(),
        "phone": phone_fmt
    })


# -------------------- helpers para API y edad --------------------

def _parse_birthdate(s):
    """
    Convierte 'DD/MM/AAAA' o 'YYYY-MM-DD' a date.
    Devuelve None si es inválida o fuera de rango (0..120 años) o futura.
    """
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s, fmt).date()
            if d > date.today():
                return None
            years = date.today().year - d.year - (
                (date.today().month, date.today().day) < (d.month, d.day)
            )
            if years < 0 or years > 120:
                return None
            return d
        except ValueError:
            continue
    return None


def _calc_age(birth_date: date, today: date | None = None) -> int | None:
    """Edad exacta en años (entero) o None si no hay fecha."""
    if not birth_date:
        return None
    today = today or timezone.localdate()
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


def _age_bucket(edad: int | None) -> str:
    """
    Clasificación por etapa de vida:
    - Niño: < 12
    - Adolescente: 12–17
    - Adulto: 18–59
    - Adulto mayor: >= 60
    """
    if edad is None:
        return "—"
    if edad < 12:
        return "Niño"
    if edad < 18:
        return "Adolescente"
    if edad < 60:
        return "Adulto"
    return "Adulto mayor"


@csrf_exempt
def create_paciente_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'method not allowed'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        return JsonResponse({'error': 'invalid json'}, status=400)

    full_name_in = (payload.get('full_name') or '').strip()
    nombres_in   = (payload.get('nombres') or '').strip()
    apellidos_in = (payload.get('apellidos') or '').strip()

    tel_raw  = (payload.get('telefono') or '').strip()
    email    = (payload.get('email') or '').strip().lower()

    cedula_raw = (payload.get('cedula') or '').strip()
    cedula     = ''.join(ch for ch in cedula_raw if ch.isdigit())

    # ------- NUEVOS CAMPOS --------
    sexo_in       = (payload.get('sexo') or payload.get('genero') or '').strip()
    fecha_nac_in  = (payload.get('fecha_nacimiento') or '').strip()

    sexo_valido = {
        "masculino": "Masculino",
        "femenino": "Femenino",
        "prefiero no decirlo": "Prefiero no decirlo",
    }
    sexo = sexo_valido.get(sexo_in.lower(), "Prefiero no decirlo")

    fecha_nacimiento = _parse_birthdate(fecha_nac_in)
    if fecha_nac_in and not fecha_nacimiento:
        return JsonResponse({'error': 'fecha_nacimiento inválida. Usa DD/MM/AAAA o YYYY-MM-DD'}, status=400)
    # --------------------------------

    if full_name_in:
        nombres, apellidos = split_full_name(full_name_in)
    elif nombres_in or apellidos_in:
        base = f"{nombres_in} {apellidos_in}".strip()
        nombres, apellidos = split_full_name(base)
    else:
        return JsonResponse({'error': 'nombres/apellidos o full_name son requeridos'}, status=400)

    if not nombres or not apellidos:
        return JsonResponse({'error': 'Envía nombres y apellidos válidos'}, status=400)

    telefono = ''
    if tel_raw:
        telefono_norm, tel_err = normalize_ec_phone(tel_raw)
        if tel_err:
            return JsonResponse({'error': tel_err}, status=400)
        telefono = telefono_norm

    if cedula and Paciente.objects.filter(cedula=cedula).exists():
        return JsonResponse({'error': 'cedula already exists'}, status=409)

    p = Paciente.objects.create(
        nombres=nombres,
        apellidos=apellidos,
        cedula=cedula,
        telefono=telefono,
        email=email,
        sexo=sexo,                         
        fecha_nacimiento=fecha_nacimiento, 
        es_nuevo=True,                     
    )
    return JsonResponse({'ok': True, 'id': p.id})


# ===================== DETALLE / EDICIÓN / CREACIÓN =====================

@method_decorator(admin_required, name="dispatch")
class PacienteDetalleView(DetailView):
    """
    Solo ADMIN puede ver la ficha del paciente.
    El recepcionista NO debería tener acceso a este detalle.
    """
    model = Paciente
    template_name = "pacientes/detalle.html"
    context_object_name = "paciente"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        qs = (
            Cita.objects
            .select_related("odontologo", "paciente")
            .filter(paciente=self.object)
            .order_by("-fecha_hora_inicio")
        )
        ctx["citas"] = qs
        ctx["now"] = timezone.localtime(timezone.now())

        # ---- Datos adicionales para la ficha ----
        edad = _calc_age(self.object.fecha_nacimiento) if getattr(self.object, "fecha_nacimiento", None) else None
        etapa = _age_bucket(edad)

        ctx["edad"] = edad                 # p.ej. 27 (o None)
        ctx["etapa_vida"] = etapa          # Niño / Adolescente / Adulto / Adulto mayor / —
        ctx["sexo_display"] = (self.object.sexo or "—")

        return ctx


class PacienteEditarView(LoginRequiredMixin, UpdateView):
    model = Paciente
    form_class = PacienteEditarForm
    template_name = "pacientes/editar.html"
    login_url = "usuarios:login"

    def get_success_url(self):
        return reverse_lazy("pacientes:detalle", args=[self.object.pk])


class RolRecepOAdminMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        u = request.user
        ok = getattr(u, "is_staff", False) or getattr(u, "rol", "") in ("admin", "recepcionista")
        if not ok:
            messages.error(request, "No tienes permisos para registrar pacientes.")
            return redirect("pacientes:lista")
        return super().dispatch(request, *args, **kwargs)


class PacienteCreateView(RolRecepOAdminMixin, CreateView):
    """
    Registrar paciente desde la web (admin / recepcionista).
    Estos NO se marcan como 'es_nuevo', así que no parpadean.
    """
    model = Paciente
    form_class = PacienteCreateForm
    template_name = "pacientes/nuevo.html"
    success_url = reverse_lazy("pacientes:lista")

    
# ======= notificacion de nuevos pacientes registrados =====
@require_POST
@login_required
def ack_pacientes_nuevos(request):
    """
    Marca como 'vistos' los pacientes nuevos para que
    dejen de mostrarse como resaltados en el panel.
    """
    Paciente.objects.filter(es_nuevo=True).update(es_nuevo=False)
    return JsonResponse({'ok': True})