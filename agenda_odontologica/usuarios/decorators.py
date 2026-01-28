# usuarios/decorators.py
from functools import wraps
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse


def _require_roles(*roles_permitidos):
    """
    Decorador base: permite solo usuarios autenticados con ciertos roles.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user

            # 1) Si no está logueado -> a login
            if not user.is_authenticated:
                return redirect(f"{reverse('usuarios:login')}?next={request.path}")

            # 2) Si no tiene atributo 'rol' o no está en la lista -> 403
            if not hasattr(user, "rol") or user.rol not in roles_permitidos:
                return HttpResponseForbidden("No tienes permiso para ver esta página.")

            # 3) Todo bien -> pasa a la vista
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


# ---- Decoradores concretos ----

# Solo administrador
admin_required = _require_roles("admin")

# Solo recepcionista
recepcionista_required = _require_roles("recepcionista")

# Admin O recepcionista
admin_o_recepcionista_required = _require_roles("admin", "recepcionista")
