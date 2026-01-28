import json
import re
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from pacientes.models import Paciente
from .models import ChatState

def canonical(phone: str) -> str:
    """
    Normaliza phone a formato +<dígitos>, sin 'whatsapp:'.
    """
    phone = (phone or '').strip()
    phone = phone.replace('whatsapp:', '')    # quita prefijo Twilio
    phone = re.sub(r'\s+', '', phone)         # quita espacios
    phone = re.sub(r'[^0-9+]', '', phone)     # deja solo + y dígitos
    if phone and not phone.startswith('+'):
        phone = '+' + phone
    return phone

@csrf_exempt
def state_view(request):
    """
    GET  /api/bot/state?phone=+593...
         -> {phone, step, data}
    POST /api/bot/state
         body json: {phone, step?, data?} -> actualiza/mergea
    """
    if request.method == 'GET':
        raw = request.GET.get('phone', '')
        phone = canonical(raw)
        st, _ = ChatState.objects.get_or_create(
            phone=phone,
            defaults={'step': 'START', 'data': {}}
        )
        return JsonResponse({'phone': st.phone, 'step': st.step, 'data': st.data})

    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}

        phone = canonical(payload.get('phone', ''))
        if not phone:
            return JsonResponse({'error': 'phone required'}, status=400)

        st, _ = ChatState.objects.get_or_create(
            phone=phone,
            defaults={'step': 'START', 'data': {}}
        )

        if 'step' in payload and isinstance(payload['step'], str):
            st.step = payload['step']

        if isinstance(payload.get('data'), dict):
            # merge (asegura que st.data es dict)
            st.data = (st.data or {})
            st.data.update(payload['data'])

        st.save()
        return JsonResponse({'ok': True, 'phone': st.phone, 'step': st.step, 'data': st.data})

    return JsonResponse({'error': 'method not allowed'}, status=405)

@csrf_exempt
def create_paciente(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'method not allowed'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    nombres   = (payload.get('nombres') or '').strip()
    apellidos = (payload.get('apellidos') or '').strip()
    cedula    = (payload.get('cedula') or '').strip()
    telefono  = canonical(payload.get('telefono') or '')
    email     = (payload.get('email') or '').strip()

    if not nombres or not apellidos:
        return JsonResponse({'error': 'nombres y apellidos son requeridos'}, status=400)

    p = Paciente.objects.create(
        nombres=nombres,
        apellidos=apellidos,
        cedula=cedula,
        telefono=telefono,
        email=email
    )
    return JsonResponse({'ok': True, 'id': p.id})
