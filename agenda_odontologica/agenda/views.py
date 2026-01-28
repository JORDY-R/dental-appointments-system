from datetime import date, datetime, time, timedelta
import json  # ← IMPRESCINDIBLE para que el API de n8n no rompa

from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView

from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from django.db.models.functions import TruncDate, TruncMonth
from django.db.models import Case, When, IntegerField
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.conf import settings
from django.utils.formats import date_format

from .models import Cita
from pacientes.models import Paciente

# para el formulario web de agendamiento
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponse

# los detalles de la cita en cada cita de pacientes
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string
from django.contrib.auth.decorators import user_passes_test
from django.views.decorators.http import require_GET

# Dashboard
from django.db.models import Count, Sum
from django.utils.safestring import mark_safe
from collections import Counter
from decimal import Decimal

from usuarios.decorators import admin_required, admin_o_recepcionista_required

# -------- LISTA POR DÍA (con selector de meses) --------
@method_decorator(login_required(login_url='usuarios:login'), name="dispatch")
class CitasPorDiaView(ListView):
    template_name = "agenda/lista.html"
    context_object_name = "citas"

    def _parse_month(self, s: str):
        try:
            y, m = s.split("-")
            return int(y), int(m)
        except Exception:
            return None

    def _parse_date(self, s: str):
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except Exception:
            return None

    def get_queryset(self):
        tz = timezone.get_current_timezone()
        now = timezone.localtime(timezone.now())

        # --- Mes seleccionado (o mes actual) ---
        month_q = (self.request.GET.get("month") or "").strip()
        parsed = self._parse_month(month_q)
        if parsed:
            year, month = parsed
            first_of_month = date(year, month, 1)
        else:
            first_of_month = timezone.localdate().replace(day=1)

        self.first_of_month = first_of_month

        # Rango [inicio_mes, inicio_mes_siguiente)
        start_month = timezone.make_aware(
            datetime(first_of_month.year, first_of_month.month, 1), tz
        )
        if first_of_month.month == 12:
            next_month_date = date(first_of_month.year + 1, 1, 1)
        else:
            next_month_date = date(first_of_month.year, first_of_month.month + 1, 1)
        end_month = timezone.make_aware(
            datetime(next_month_date.year, next_month_date.month, 1), tz
        )

        # Días del mes que tienen citas
        days_qs = (
            Cita.objects
            .filter(fecha_hora_inicio__gte=start_month,
                    fecha_hora_inicio__lt=end_month)
            .annotate(d=TruncDate("fecha_hora_inicio"))
            .values_list("d", flat=True)
            .distinct()
            .order_by("d")
        )
        self.available_days = list(days_qs)

        # 🔔 Días del mes con citas NUEVAS
        new_days_qs = (
            Cita.objects
            .filter(es_nueva=True,
                    fecha_hora_inicio__gte=start_month,
                    fecha_hora_inicio__lt=end_month)
            .annotate(d=TruncDate("fecha_hora_inicio"))
            .values_list("d", flat=True)
            .distinct()
            .order_by("d")
        )
        self.new_days = list(new_days_qs)

        # Día seleccionado
        date_q = (self.request.GET.get("date") or "").strip()
        self.selected_day = (
            self._parse_date(date_q) or
            (self.available_days[0] if self.available_days else None)
        )

        if not self.selected_day:
            self.citas_nuevas_ids = []
            return Cita.objects.none()

        # Rango del día seleccionado
        start_day = timezone.make_aware(
            datetime(self.selected_day.year, self.selected_day.month, self.selected_day.day, 0, 0),
            tz
        )
        end_day = start_day + timedelta(days=1)

        qs = (
            Cita.objects
            .select_related("paciente", "odontologo")
            .filter(fecha_hora_inicio__gte=start_day,
                    fecha_hora_inicio__lt=end_day)
        )

        # IDs de citas nuevas SOLO de este día
        self.citas_nuevas_ids = list(
            qs.filter(es_nueva=True).values_list("id", flat=True)
        )

        # Ordenar por estado (proceso / pendiente / finalizada)
        orden_estado = Case(
            When(fecha_hora_inicio__lte=now, fecha_hora_fin__gt=now, then  = 0),  # proceso
            When(fecha_hora_inicio__gt=now, then=1),                               # pendiente
            default=2,                                                             # finalizada
            output_field=IntegerField()
        )
        return qs.order_by(orden_estado, "fecha_hora_inicio")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        # --- Construir lista de meses (3 meses “ventana”) ---
        months = []
        base = self.first_of_month
        for i in range(3):
            y = base.year + ((base.month - 1 + i) // 12)
            m = ((base.month - 1 + i) % 12) + 1
            d = date(y, m, 1)

            # 🔔 ¿Hay alguna cita nueva en este mes?
            tiene_nueva = Cita.objects.filter(
                es_nueva=True,
                fecha_hora_inicio__year=y,
                fecha_hora_inicio__month=m,
            ).exists()

            months.append({
                "label": date_format(d, "F Y", use_l10n=True).capitalize(),
                "value": f"{d.year:04d}-{d.month:02d}",
                "is_active": (d.year == self.first_of_month.year and d.month == self.first_of_month.month),
                "has_new": tiene_nueva,
            })

        # Navegación entre días con citas
        prev_day = next_day = None
        if self.selected_day and self.available_days:
            idx = self.available_days.index(self.selected_day) if self.selected_day in self.available_days else -1
            if idx > 0:
                prev_day = self.available_days[idx - 1]
            if idx >= 0 and idx < len(self.available_days) - 1:
                next_day = self.available_days[idx + 1]

        # ===== Navegación entre meses =====
        current_month = self.first_of_month.month
        current_year = self.first_of_month.year

        # Mes anterior
        if current_month == 1:
            prev_month = 12
            prev_year = current_year - 1
        else:
            prev_month = current_month - 1
            prev_year = current_year

        prev_month_first_day = date(prev_year, prev_month, 1)

        # Mes siguiente
        if current_month == 12:
            next_month = 1
            next_year = current_year + 1
        else:
            next_month = current_month + 1
            next_year = current_year

        next_month_first_day = date(next_year, next_month, 1)


        ctx.update({
            "months": months,
            "selected_month": f"{self.first_of_month.year:04d}-{self.first_of_month.month:02d}",
            "selected_day": self.selected_day,
            "available_days": self.available_days,
            "new_days": self.new_days,                     # 👈 días con citas nuevas
            "citas_nuevas_ids": self.citas_nuevas_ids,     # 👈 ids de citas nuevas del día
            "prev_day": prev_day,
            "next_day": next_day,
            "today": timezone.localdate(),
            "prev_month": f"{prev_year:04d}-{prev_month:02d}",
            "next_month": f"{next_year:04d}-{next_month:02d}",
            "prev_month_first_day": prev_month_first_day,
            "next_month_first_day": next_month_first_day,
        })        
        return ctx
    
@csrf_exempt
@require_POST
@login_required(login_url='usuarios:login')
def ack_cita_nueva(request):
    """
    Marca una cita como NO nueva (es_nueva = False)
    cuando el usuario hace clic en la fila resaltada.
    """
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return JsonResponse({"ok": False, "error": "json inválido"}, status=400)

    cita_id = payload.get("id")
    if not cita_id:
        return JsonResponse({"ok": False, "error": "id requerido"}, status=400)

    try:
        cita = Cita.objects.get(pk=cita_id)
    except Cita.DoesNotExist:
        return JsonResponse({"ok": False, "error": "cita no encontrada"}, status=404)

    cita.es_nueva = False
    cita.save(update_fields=["es_nueva"])

    return JsonResponse({"ok": True})

# -------- API: SLOTS DISPONIBLES --------
SLOTS_MANANA = ["08:30","09:00","09:30","10:00","10:30","11:00","11:30"]
SLOTS_TARDE  = ["14:00","14:30","15:00","15:30","16:00","16:30","17:00"]

def _parse_fecha_any(s: str):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


# Codigo para agendar citas desde la app web
# ==== helper reutilizable de slots para la UI ====
def _slots_disponibles(d, dur=30, turno=""):
    """
    Retorna lista de HH:MM disponibles para la fecha d (date),
    respetando mañana/tarde y evitando choques con citas existentes.
    """
    tz = timezone.get_current_timezone()
    ahora = timezone.localtime(timezone.now())

    # No mostrar horarios si el día ya pasó
    if d < ahora.date():
        return []

    base = []
    turno = (turno or "").lower()
    if turno == "manana":
        base = SLOTS_MANANA
    elif turno == "tarde":
        base = SLOTS_TARDE
    else:
        base = SLOTS_MANANA + SLOTS_TARDE

    # Rango del día
    ini_naive = datetime.combine(d, time(0, 0))
    fin_naive = ini_naive + timedelta(days=1)
    ini_dia = timezone.make_aware(ini_naive, tz)
    fin_dia = timezone.make_aware(fin_naive, tz)

    ocupadas = Cita.objects.filter(
        fecha_hora_inicio__gte=ini_dia,
        fecha_hora_inicio__lt=fin_dia,
    ).values_list("fecha_hora_inicio", "fecha_hora_fin")

    def libre(hhmm: str) -> bool:
        h, m = map(int, hhmm.split(":"))
        ini = timezone.make_aware(datetime.combine(d, time(h, m)), tz)
        fin = ini + timedelta(minutes=dur)
        # No permitir horas pasadas el mismo día
        if ini.date() == ahora.date() and ini <= ahora:
            return False
        # Choque con citas ya agendadas
        for a, b in ocupadas:
            if a < fin and b > ini:
                return False
        return True

    return [h for h in base if libre(h)]


@require_GET
def api_slots(request):
    fecha_str = (request.GET.get("fecha") or "").strip()
    turno     = (request.GET.get("turno") or "").strip().lower()
    dur_raw   = request.GET.get("duracion", request.GET.get("dur"))

    try:
        dur = int(dur_raw) if dur_raw is not None else 30
    except Exception:
        return JsonResponse({"ok": False, "error": "duracion invalida"}, status=400)

    if not fecha_str:
        return JsonResponse({"ok": False, "error": "Parametro 'fecha' es requerido"}, status=400)

    d = _parse_fecha_any(fecha_str)
    if d is None:
        return JsonResponse({"ok": False, "error": "Fecha invalida"}, status=400)

    # Si es fin de semana, vacía (mismo comportamiento que tenías)
    if d.weekday() > 4:
        # Si la petición viene de HTMX, devuelve <option> vacío
        if request.headers.get("HX-Request") == "true":
            return HttpResponse('<option value="">— No hay horarios disponibles —</option>')
        return JsonResponse({"ok": True, "fecha": d.isoformat(), "turno": turno, "slots": []})

    base = SLOTS_MANANA if turno == "manana" else SLOTS_TARDE if turno == "tarde" else (SLOTS_MANANA + SLOTS_TARDE)

    tz    = timezone.get_current_timezone()
    ahora = timezone.localtime(timezone.now())

    ini_naive = datetime.combine(d, time(0, 0))
    fin_naive = ini_naive + timedelta(days=1)
    ini_dia   = timezone.make_aware(ini_naive, tz)
    fin_dia   = timezone.make_aware(fin_naive, tz)

    ocupadas = Cita.objects.filter(
        fecha_hora_inicio__gte=ini_dia,
        fecha_hora_inicio__lt=fin_dia,
    ).values_list("fecha_hora_inicio", "fecha_hora_fin")

    def libre(hhmm: str) -> bool:
        h, m = map(int, hhmm.split(":"))
        ini  = timezone.make_aware(datetime.combine(d, time(h, m)), tz)
        fin  = ini + timedelta(minutes=dur)
        if ini.date() == ahora.date() and ini <= ahora:
            return False
        for a, b in ocupadas:
            if a < fin and b > ini:
                return False
        return True

    # Calcula los slots una sola vez
    slots_list = [h for h in base if libre(h)]

    # Si viene de HTMX (tu formulario web), responde con <option>…</option>
    if request.headers.get("HX-Request") == "true":
        if slots_list:
            html = "".join(f'<option value="{h}">{h}</option>' for h in slots_list)
        else:
            html = '<option value="">— No hay horarios disponibles —</option>'
        return HttpResponse(html)

    # Si es consumo JSON (otros clientes / chatbot), responde JSON
    return JsonResponse({
        "ok": True,
        "fecha": d.isoformat(),
        "turno": turno,
        "slots": slots_list,
    })


# -------- API: CREAR CITA (para n8n) --------
@csrf_exempt
@require_POST
def api_create(request):
    # CONTRATO COMPATIBLE CON EL CHATBOT
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"ok": False, "error": "JSON inválido"}, status=400)

    cedula   = (payload.get("cedula") or "").strip()
    fecha    = (payload.get("fecha")  or "").strip()   # "YYYY-MM-DD"
    hora     = (payload.get("hora")   or "").strip()   # "HH:MM"
    motivo   = (payload.get("motivo") or "").strip()
    origen   = (payload.get("origen") or "chatbot").strip()
    estado   = (payload.get("estado") or "confirmada").strip()   # ← default que usa tu flujo
    try:
        duracion = int(payload.get("duracion") or 30)
    except Exception:
        return JsonResponse({"ok": False, "error": "Duración inválida"}, status=400)

    if not (cedula and fecha and hora):
        return JsonResponse({"ok": False, "error": "Faltan campos obligatorios"}, status=400)

    try:
        inicio_naive = datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M")
    except Exception:
        return JsonResponse({"ok": False, "error": "Formato de fecha u hora inválido"}, status=400)

    tz = timezone.get_current_timezone()
    inicio = timezone.make_aware(inicio_naive, tz)
    fin    = inicio + timedelta(minutes=duracion)

    pac = Paciente.objects.filter(cedula=cedula).first()
    if not pac:
        return JsonResponse({"ok": False, "error": "Paciente no encontrado"}, status=404)

    User = get_user_model()
    odontologo = None
    oid = getattr(settings, "DEFAULT_ODONTOLOGO_ID", None)
    if oid:
        odontologo = User.objects.filter(pk=oid).first()
    if not odontologo:
        odontologo = User.objects.filter(is_staff=True).first() or User.objects.first()
    if not odontologo:
        return JsonResponse({"ok": False, "error": "No hay odontólogo disponible"}, status=500)

    if Cita.objects.filter(fecha_hora_inicio__lt=fin, fecha_hora_fin__gt=inicio).exists():
        return JsonResponse({"ok": False, "error": "Ese horario ya fue tomado. Elige otro."}, status=409)

    cita = Cita.objects.create(
        paciente=pac,
        odontologo=odontologo,
        fecha_hora_inicio=inicio,
        fecha_hora_fin=fin,
        estado=estado,
        motivo=motivo,
        origen=origen,
        es_nueva=True,
    )

    return JsonResponse({
        "ok": True,
        "id": cita.id,
        "inicio": cita.fecha_hora_inicio.isoformat(),
        "fin": cita.fecha_hora_fin.isoformat(),
        "motivo": motivo,
        "estado": cita.estado,
        "msg": "Cita registrada exitosamente",
    }, status=200)

# bloque de vista de agendar citas de la app web
# ==== Agendar cita desde la web ====
@login_required(login_url='usuarios:login')
def agendar_cita_web(request):
    # Valores por defecto para el formulario
    fecha_str = request.GET.get("fecha") or timezone.localdate().isoformat()
    turno     = (request.GET.get("turno") or "manana").lower()
    duracion  = 30

    # Parseo de fecha segura
    d = _parse_fecha_any(fecha_str) or timezone.localdate()

    # Si es fin de semana, empuja al siguiente lunes
    while d.weekday() > 4:
        d = d + timedelta(days=1)
        fecha_str = d.isoformat()

    # Slots para pintar el formulario (GET) o para re-renderizar en error (POST)
    slots_disp = _slots_disponibles(d, dur=duracion, turno=turno)

    if request.method == "POST":
        cedula = (request.POST.get("cedula") or "").strip()
        fecha_str = (request.POST.get("fecha") or fecha_str).strip()
        turno = (request.POST.get("turno") or turno).lower()
        hora  = (request.POST.get("hora")  or "").strip()
        motivo = (request.POST.get("motivo") or "").strip()
        try:
            duracion = int(request.POST.get("duracion") or 30)
        except Exception:
            duracion = 30

        # Validaciones básicas
        if not cedula or not fecha_str or not hora:
            messages.error(request, "Cédula, fecha y hora son obligatorios.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_disp, "motivo": motivo, "cedula": cedula,
            })

        d = _parse_fecha_any(fecha_str)
        if not d:
            messages.error(request, "Fecha inválida.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_disp, "motivo": motivo, "cedula": cedula,
            })

        if d.weekday() > 4:
            messages.error(request, "Solo se permiten citas de lunes a viernes.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_disp, "motivo": motivo, "cedula": cedula,
            })

        # Paciente existente
        cedula_num = "".join(ch for ch in cedula if ch.isdigit())
        pac = Paciente.objects.filter(cedula=cedula_num).first()
        if not pac:
            messages.error(request, "El paciente no está registrado. Regístralo primero en Pacientes.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_disp, "motivo": motivo, "cedula": cedula,
            })

        # Validar que la hora solicitada siga disponible
        slots_validos = _slots_disponibles(d, dur=duracion, turno=turno)
        if hora not in slots_validos:
            messages.error(request, "Ese horario ya fue tomado o no es válido. Elige otro.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_validos, "motivo": motivo, "cedula": cedula,
            })

        # Construir datetime aware
        tz = timezone.get_current_timezone()
        try:
            inicio = timezone.make_aware(datetime.strptime(f"{fecha_str} {hora}", "%Y-%m-%d %H:%M"), tz)
        except Exception:
            messages.error(request, "Formato de fecha/hora inválido.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_validos, "motivo": motivo, "cedula": cedula,
            })
        fin = inicio + timedelta(minutes=duracion)

        # Odontólogo por defecto (mismo criterio que tu API)
        User = get_user_model()
        odontologo = None
        oid = getattr(settings, "DEFAULT_ODONTOLOGO_ID", None)
        if oid:
            odontologo = User.objects.filter(pk=oid).first()
        if not odontologo:
            odontologo = User.objects.filter(is_staff=True).first() or User.objects.first()
        if not odontologo:
            messages.error(request, "No hay odontólogo disponible para asignar.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_validos, "motivo": motivo, "cedula": cedula,
            })

        # Choque final (doble-check)
        if Cita.objects.filter(fecha_hora_inicio__lt=fin, fecha_hora_fin__gt=inicio).exists():
            messages.error(request, "Ese horario ya fue tomado. Elige otro.")
            return render(request, "agenda/nueva.html", {
                "fecha": fecha_str, "turno": turno, "duracion": duracion,
                "slots": slots_validos, "motivo": motivo, "cedula": cedula,
            })

        # Crear la cita
        cita = Cita.objects.create(
            paciente=pac,
            odontologo=odontologo,
            fecha_hora_inicio=inicio,
            fecha_hora_fin=fin,
            estado="confirmada",
            motivo=motivo,
            origen="web",
        )
    
        messages.success(request, f"Cita #{cita.id} creada para {pac.nombres} el {fecha_str} a las {hora}.")
        # Redirigir a la lista con el día seleccionado (para verla inmediatamente)
        return redirect(f"{reverse('agenda:lista')}?month={inicio.strftime('%Y-%m')}&date={inicio.strftime('%Y-%m-%d')}")

    # GET: pintar formulario
    return render(request, "agenda/nueva.html", {
        "fecha": fecha_str,
        "turno": turno,
        "duracion": duracion,
        "slots": slots_disp,
        "cedula": "",
        "motivo": "",
    })

#========================== Detalles de la cita de cada paciente ====================================
# ========================== Detalles de la cita de cada paciente ====================================

def _es_admin(user):
    return user.is_authenticated and user.is_staff


@login_required(login_url='usuarios:login')
@user_passes_test(_es_admin)
@require_GET
def cita_inline(request, pk: int):

    cita = get_object_or_404(Cita.objects.select_related("paciente", "odontologo"), pk=pk)
    editable = (cita.estado_runtime() == "proceso")
    html = render_to_string("agenda/cita_inline.html", {
        "cita": cita,
        "editable": editable,
    }, request=request)
    return HttpResponse(html)


@login_required(login_url='usuarios:login')
@user_passes_test(_es_admin)
@require_POST
def cita_guardar(request, pk: int):
    """
    Guarda la información clínica de la cita y la marca como FINALIZADA.
    Solo permite guardar cuando la cita está en 'proceso'.
    """
    from decimal import Decimal
    cita = get_object_or_404(Cita, pk=pk)

    # Solo se edita en proceso
    if cita.estado_runtime() != "proceso":
        return JsonResponse(
            {"ok": False, "error": "Solo puedes editar citas en proceso."},
            status=400
        )

    ahora = timezone.localtime(timezone.now())

    # Leer y limpiar campos del POST
    descripcion   = (request.POST.get("descripcion") or "").strip()
    procedimiento = (request.POST.get("procedimiento") or "").strip()
    proximo_paso  = (request.POST.get("proximo_paso") or "").strip()
    observaciones = (request.POST.get("observaciones") or "").strip()
    precio_raw    = (request.POST.get("precio_aplicado") or "").strip()
    metodo_pago   = (request.POST.get("metodo_pago") or "").strip().lower()

    # Validar campos obligatorios
    faltantes = []
    if not descripcion:
        faltantes.append("descripción")
    if not procedimiento:
        faltantes.append("procedimiento")
    if not proximo_paso:
        faltantes.append("próximo paso")
    if not observaciones:
        faltantes.append("observaciones")

    if faltantes:
        return JsonResponse(
            {
                "ok": False,
                "error": "Complete todos los campos obligatorios: "
                         + ", ".join(faltantes) + ".",
            },
            status=400
        )

    # Validar precio obligatorio
    if not precio_raw:
        return JsonResponse(
            {"ok": False, "error": "Ingrese el precio aplicado."},
            status=400
        )

    try:
        precio = Decimal(precio_raw.replace(",", "."))
    except Exception:
        return JsonResponse(
            {"ok": False, "error": "Precio inválido. Use el formato 12.50"},
            status=400
        )

    # Normalizar método de pago
    if metodo_pago not in ("efectivo", "tarjeta", "transferencia"):
        metodo_pago = "efectivo"

    # Si es la primera vez que se guarda, marcar inicio de atención
    if not cita.inicio_atencion:
        cita.inicio_atencion = ahora

    # Asignar valores al modelo
    cita.descripcion     = descripcion
    cita.procedimiento   = procedimiento
    cita.proximo_paso    = proximo_paso
    cita.observaciones   = observaciones
    cita.precio_aplicado = precio
    cita.metodo_pago     = metodo_pago

    # Marcar como finalizada al guardar
    cita.fin_atencion = ahora
    try:
        delta = cita.fin_atencion - cita.inicio_atencion
        cita.duracion_real_min = max(1, int(delta.total_seconds() // 60))
    except Exception:
        cita.duracion_real_min = None

    cita.estado = "finalizada"

    cita.save(update_fields=[
        "inicio_atencion",
        "fin_atencion",
        "duracion_real_min",
        "descripcion",
        "procedimiento",
        "precio_aplicado",
        "metodo_pago",
        "proximo_paso",
        "observaciones",
        "estado",
        "actualizado_en",
    ])

    return JsonResponse({"ok": True, "estado": "finalizada"})


@login_required(login_url='usuarios:login')
@user_passes_test(_es_admin)
@require_POST
def cita_cambiar_estado(request, pk: int):
    """
    Cambia estado SOLO a 'no_asistido'.

    - No asistió:
        * Solo si ya pasaron al menos 10 minutos desde la hora de inicio.
    """
    accion = (request.POST.get("accion") or "").strip()  # 'no_asistido'
    cita = get_object_or_404(Cita, pk=pk)
    ahora = timezone.localtime(timezone.now())

    if accion == "no_asistido":
        # Gracia de 10 min desde el inicio programado
        if ahora < timezone.localtime(cita.fecha_hora_inicio) + timedelta(minutes=10):
            return JsonResponse({"ok": False, "error": "Aún no puedes marcar 'No asistió'."}, status=400)

        cita.estado = "no_asistido"
        cita.save(update_fields=["estado", "actualizado_en"])
        return JsonResponse({"ok": True, "estado": "no_asistido"})

    return JsonResponse({"ok": False, "error": "Acción no válida."}, status=400)



#=================================== Dashboard =========================================
@admin_required
def dashboard(request):
    from .models import Cita
    from pacientes.models import Paciente

    tz = timezone.get_current_timezone()
    today = timezone.localdate()
    now = timezone.localtime(timezone.now())

    # --- Tarjetas (totales globales) ---
    total_pacientes = Paciente.objects.count()
    total_citas     = Cita.objects.count()
    total_citas_mes = Cita.objects.filter(
        fecha_hora_inicio__year=today.year,
        fecha_hora_inicio__month=today.month,
    ).count()

    # --- Barras: estados en "tiempo real" (como Agenda) ---
    qs_all = Cita.objects.all()
    pendientes = qs_all.filter(fecha_hora_inicio__gt=now).count()
    en_proceso = qs_all.filter(
        fecha_hora_inicio__lte=now,
        fecha_hora_fin__gt=now
    ).count()
    no_asist   = qs_all.filter(estado="no_asistido").count()
    finalizadas = qs_all.filter(
        fecha_hora_fin__lte=now
    ).exclude(estado__in=["no_asistido", "cancelada"]).count()

    estados       = ["pendiente", "proceso", "finalizada", "no_asistido"]
    estados_vals  = [pendientes, en_proceso, finalizadas, no_asist]

    # --- Dona: citas por origen (global) ---
    by_origen_qs = Cita.objects.values("origen").annotate(total=Count("id")).order_by()
    origenes      = [row["origen"] or "—" for row in by_origen_qs]
    origenes_vals = [row["total"] for row in by_origen_qs]

    # --- Top 5 motivos (global) ---
    top_motivos_qs = (Cita.objects
                      .values("motivo")
                      .annotate(total=Count("id"))
                      .order_by("-total")[:5])
    motivos      = [row["motivo"] or "—" for row in top_motivos_qs]
    motivos_vals = [row["total"] for row in top_motivos_qs]

    # --- SOLO la serie por día usa rango (?sr=) ---
    sr = (request.GET.get("sr") or "14d").lower()
    range_map = {"today": 1, "7d": 7, "14d": 14, "30d": 30, "90d": 90}
    days = range_map.get(sr, 14)

    start_series = timezone.make_aware(
        datetime.combine(today - timedelta(days=days - 1), time(0, 0)), tz
    )
    end_series = timezone.make_aware(
        datetime.combine(today + timedelta(days=1), time(0, 0)), tz
    )

    series_labels = [(today - timedelta(days=i)).strftime("%d/%m")
                     for i in range(days - 1, -1, -1)]
    series_map = {(today - timedelta(days=i)): 0 for i in range(days - 1, -1, -1)}

    serie_qs = (Cita.objects
                .filter(fecha_hora_inicio__gte=start_series,
                        fecha_hora_inicio__lt=end_series)
                .annotate(d=TruncDate("fecha_hora_inicio"))
                .values("d")
                .annotate(total=Count("id"))
                .order_by("d"))
    for row in serie_qs:
        series_map[row["d"]] = row["total"]

    series_vals = [series_map[today - timedelta(days=i)]
                   for i in range(days - 1, -1, -1)]

    # --- Paquete único para el template ---
    dash = {
        "cards": {
            "total_pacientes": total_pacientes,
            "total_citas": total_citas,
            "total_citas_mes": total_citas_mes,
        },
        "estados":  {"labels": estados,  "values": estados_vals},
        "origenes": {"labels": origenes, "values": origenes_vals},
        "motivos":  {"labels": motivos,  "values": motivos_vals},
        "series":   {"labels": series_labels, "values": series_vals, "sr": sr},
    }

    ctx = {"dash_json": mark_safe(json.dumps(dash))}
    return render(request, "agenda/dashboard.html", ctx)

# ======== Pestaña pacientes ======
# ======== Pestaña pacientes ======
@login_required(login_url='usuarios:login')
def dashboard_pacientes(request):
    from pacientes.models import Paciente
    from .models import Cita

    today = timezone.localdate()
    total_pacientes = Paciente.objects.count()
    total_citas     = Cita.objects.count()
    total_citas_mes = Cita.objects.filter(
        fecha_hora_inicio__year=today.year,
        fecha_hora_inicio__month=today.month,
    ).count()

    # --- Distribución por sexo ---
    SEXOS = ["Masculino", "Femenino", "Prefiero no decirlo"]
    sexo_counts = dict.fromkeys(SEXOS, 0)
    for row in Paciente.objects.values("sexo").annotate(n=Count("id")):
        key = row["sexo"] or "Prefiero no decirlo"
        if key not in sexo_counts:
            key = "Prefiero no decirlo"
        sexo_counts[key] = row["n"]

    # --- Rangos de edad ---
    BINS  = [("0–12", 0, 12), ("13–17", 13, 17), ("18–30", 18, 30),
             ("31–45", 31, 45), ("46–60", 46, 60), ("60+", 61, 200)]
    def edad_en_anios(nac: date|None) -> int|None:
        if not nac: return None
        t = today.year - nac.year - ((today.month, today.day) < (nac.month, nac.day))
        return max(0, t)

    by_bin = Counter()
    for nac in Paciente.objects.values_list("fecha_nacimiento", flat=True):
        e = edad_en_anios(nac)
        if e is None: continue
        for label, a, b in BINS:
            if (label != "60+" and a <= e <= b) or (label == "60+" and e >= a):
                by_bin[label] += 1
                break

    # --- Top 3 pacientes con más citas ---
    top_pacientes_qs = (
        Cita.objects
        .values("paciente__nombres", "paciente__apellidos")
        .annotate(total_citas=Count("id"))
        .order_by("-total_citas")[:3]
    )

    top_labels = []
    top_values = []
    for row in top_pacientes_qs:
        nombre   = (row["paciente__nombres"] or "").strip()
        apellido = (row["paciente__apellidos"] or "").strip()
        etiqueta = f"{nombre} {apellido}".strip() or "Sin nombre"
        top_labels.append(etiqueta)
        top_values.append(row["total_citas"])

    top_pacientes = {
        "labels": top_labels,
        "values": top_values,
    }

    ctx = {
        "cards": {
            "total_pacientes": total_pacientes,
            "total_citas": total_citas,
            "total_citas_mes": total_citas_mes,
        },
        "sexos":   {"labels": SEXOS, "values": [sexo_counts[s] for s in SEXOS]},
        "edades":  {"labels": [b[0] for b in BINS], "values": [by_bin[b[0]] for b in BINS]},
        "top_pacientes": top_pacientes,   
    }
    return render(request, "agenda/dashboard_pacientes.html", ctx)

# ===== Pestaña de alertas ==
@login_required(login_url='usuarios:login')
def dashboard_alertas(request):
    from .models import Cita
    from pacientes.models import Paciente  # solo para contadores de tarjeta

    tz   = timezone.get_current_timezone()
    now  = timezone.localtime(timezone.now())
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)

    # Tarjetas superiores (consistencia con las otras páginas)
    total_pacientes = Paciente.objects.count()
    total_citas     = Cita.objects.count()
    total_citas_mes = Cita.objects.filter(
        fecha_hora_inicio__year=today.year,
        fecha_hora_inicio__month=today.month,
    ).count()

    # --- Métricas de alertas ---
    # Próximas 24h
    proximas_24h = Cita.objects.filter(
        fecha_hora_inicio__gte=now,
        fecha_hora_inicio__lt=now + timedelta(hours=24)
    ).count()

    # Citas vencidas que quedaron “pendientes” (no finalizadas/canceladas/no_asistidas)
    vencidas_pend = (Cita.objects
                     .filter(fecha_hora_inicio__lt=now)
                     .exclude(estado__in=["finalizada", "cancelada", "no_asistido"])
                     .count())

    # No asistidas últimos 14 días
    hace_14d = now - timedelta(days=14)
    no_asist_14d = Cita.objects.filter(
        estado="no_asistido",
        fecha_hora_inicio__gte=hace_14d
    ).count()

    # Canceladas últimos 14 días
    canceladas_14d = Cita.objects.filter(
        estado="cancelada",
        fecha_hora_inicio__gte=hace_14d
    ).count()

    # Próximas 10 citas (lista)
    proximas_lista = (Cita.objects
                      .filter(fecha_hora_inicio__gte=now)
                      .order_by("fecha_hora_inicio")[:10])

    # Empaquetar datos mínimos para el template (lista simple)
    lista_simple = [
        {
            "fecha": timezone.localtime(c.fecha_hora_inicio).strftime("%d/%m %H:%M"),
            "motivo": c.motivo or "—",
            # si tienes FK a paciente: "paciente": getattr(c.paciente, "nombres", "—")
        }
        for c in proximas_lista
    ]

    dash = {
        "cards": {
            "total_pacientes": total_pacientes,
            "total_citas": total_citas,
            "total_citas_mes": total_citas_mes,
        },
        "alertas": {
            "proximas_24h": proximas_24h,
            "vencidas_pend": vencidas_pend,
            "no_asist_14d": no_asist_14d,
            "canceladas_14d": canceladas_14d,
            "lista": lista_simple,
        },
    }

    ctx = {"dash_json": mark_safe(json.dumps(dash))}
    return render(request, "agenda/dashboard_alertas.html", ctx)

# ======= Pestaña de ingresos ====
@login_required(login_url='usuarios:login')
def dashboard_ingresos(request):
    from pacientes.models import Paciente
    from decimal import Decimal
    from django.db.models import Sum, Count, F, Value, DecimalField
    from django.db.models.functions import Coalesce, TruncDate, TruncMonth

    tz = timezone.get_current_timezone()
    today = timezone.localdate()
    now = timezone.localtime(timezone.now())

    # 1) Detectar campo monetario (forzando precio_aplicado primero)
    candidates = ["precio_aplicado", "precio", "costo", "valor", "monto", "importe", "total"]
    model_fields = {f.name for f in Cita._meta.get_fields() if getattr(f, "concrete", False)}
    price_field = next((n for n in candidates if n in model_fields), None)

    # 2) Definir qué consideramos "citas para ingresos"
    #    Sin tocar la BD: citas que ya terminaron y no están canceladas/no asistidas
    base_qs = (
        Cita.objects
        .filter(fecha_hora_fin__lte=now)
        .exclude(estado__in=["no_asistido", "cancelada"])
    )

    # 3) KPIs principales
    if price_field:
        total_hist = base_qs.aggregate(
            v=Coalesce(Sum(F(price_field)), Value(Decimal("0.00"), output_field=DecimalField()))
        )["v"]

        base_mes = base_qs.filter(
            fecha_hora_inicio__year=today.year,
            fecha_hora_inicio__month=today.month,
        )

        total_mes = base_mes.aggregate(
            v=Coalesce(Sum(F(price_field)), Value(Decimal("0.00"), output_field=DecimalField()))
        )["v"]

        cnt_mes = base_mes.count()
        ticket_prom = (total_mes / cnt_mes) if cnt_mes else Decimal("0.00")
    else:
        # Fallback: solo cuenta citas
        total_hist = base_qs.count()
        base_mes = base_qs.filter(
            fecha_hora_inicio__year=today.year,
            fecha_hora_inicio__month=today.month,
        )
        total_mes = base_mes.count()
        ticket_prom = None

    # 4) Serie por día (últimos 30 días)
    days = 30
    start_days = timezone.make_aware(datetime.combine(today - timedelta(days=days-1), time.min), tz)
    end_days   = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min), tz)

    by_day = (
        base_qs.filter(fecha_hora_inicio__gte=start_days, fecha_hora_inicio__lt=end_days)
        .annotate(d=TruncDate("fecha_hora_inicio"))
        .values("d")
    )
    if price_field:
        by_day = by_day.annotate(
            v=Coalesce(Sum(F(price_field)), Value(Decimal("0.00"), output_field=DecimalField()))
        ).order_by("d")
        zero_val = Decimal("0.00")
    else:
        by_day = by_day.annotate(v=Count("id")).order_by("d")
        zero_val = 0

    day_map = {(today - timedelta(days=i)): zero_val for i in range(days-1, -1, -1)}
    for row in by_day:
        day_map[row["d"]] = row["v"]

    serie_dias_labels = [(today - timedelta(days=i)).strftime("%d/%m") for i in range(days-1, -1, -1)]
    serie_dias_vals   = [float(day_map[today - timedelta(days=i)]) for i in range(days-1, -1, -1)]

    # 5) Serie por mes (últimos 12 meses)
    months = 12
    start_month = (today.replace(day=1) - timedelta(days=months*31)).replace(day=1)
    start_month_aw = timezone.make_aware(datetime.combine(start_month, time.min), tz)

    by_month = (
        base_qs.filter(fecha_hora_inicio__gte=start_month_aw, fecha_hora_inicio__lt=end_days)
        .annotate(m=TruncMonth("fecha_hora_inicio"))
        .values("m")
    )
    if price_field:
        by_month = by_month.annotate(
            v=Coalesce(Sum(F(price_field)), Value(Decimal("0.00"), output_field=DecimalField()))
        ).order_by("m")
    else:
        by_month = by_month.annotate(v=Count("id")).order_by("m")

    month_labels, month_vals = [], []
    cur = today.replace(day=1)
    for i in range(months-1, -1, -1):
        ref = (cur - timedelta(days=i*31)).replace(day=1)
        month_labels.append(ref.strftime("%b %Y"))
        val = next((float(r["v"]) for r in by_month if r["m"].date().replace(day=1) == ref), 0.0)
        month_vals.append(val)

    # 6) Top 5 motivos por ingreso
    top_motivos = base_qs.values("motivo")
    if price_field:
        top_motivos = top_motivos.annotate(
            total=Coalesce(Sum(F(price_field)), Value(Decimal("0.00"), output_field=DecimalField()))
        )
    else:
        top_motivos = top_motivos.annotate(total=Count("id"))
    top_motivos = top_motivos.order_by("-total")[:5]

    motivos_labels = [row["motivo"] or "—" for row in top_motivos]
    motivos_vals   = [float(row["total"]) for row in top_motivos]

    data = {
        "has_money": bool(price_field),
        "kpis": {
            "total_historico": float(total_hist) if isinstance(total_hist, Decimal) else total_hist,
            "total_mes": float(total_mes) if isinstance(total_mes, Decimal) else total_mes,
            "ticket_promedio": float(ticket_prom) if isinstance(ticket_prom, Decimal) else None,
        },
        "series_dias":  {"labels": serie_dias_labels, "values": serie_dias_vals},
        "series_meses": {"labels": month_labels,      "values": month_vals},
        "motivos":      {"labels": motivos_labels,    "values": motivos_vals},
        "currency_hint": "$",
    }

    # Tarjetas generales de arriba (las de pacientes / citas)
    ctx = {
        "data_json": mark_safe(json.dumps(data)),
        "total_pacientes": Paciente.objects.count(),
        "total_citas": Cita.objects.count(),
        "total_citas_mes": Cita.objects.filter(
            fecha_hora_inicio__year=today.year,
            fecha_hora_inicio__month=today.month,
        ).count(),
    }
    return render(request, "agenda/dashboard_ingresos.html", ctx)

