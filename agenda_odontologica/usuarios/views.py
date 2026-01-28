# usuarios/views.py
from django.shortcuts import redirect
from django.contrib.auth import logout
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView  
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin  

from .forms import RegistroForm, LoginForm
from .models import Usuario

class RegistroUsuarioView(CreateView):
    model = Usuario
    form_class = RegistroForm
    template_name = 'usuarios/registro.html'
    success_url = reverse_lazy('usuarios:login')

    def form_valid(self, form):
        form.save()
        messages.success(self.request, 'Cuenta creada exitosamente. Inicia sesión.')
        return redirect(self.success_url)

    def form_invalid(self, form):
        messages.error(self.request, 'Revisa los campos marcados en el formulario.')
        return super().form_invalid(form)


class LoginUsuarioView(LoginView):
    form_class = LoginForm
    template_name = 'usuarios/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse_lazy('pacientes:lista')

    def form_invalid(self, form):
        messages.error(self.request, 'Credenciales inválidas.')
        return super().form_invalid(form)


def logout_view(request):
    logout(request)
    return redirect('usuarios:login')


class PerfilView(LoginRequiredMixin, TemplateView):
    template_name = "usuarios/perfil.html"
    login_url = 'usuarios:login'  # si no está logueado, redirige aquí

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        u = self.request.user
        ctx["user_info"] = {
            "id": u.id,
            "nombre": u.get_full_name() or u.email,
            "email": u.email,
            "rol": getattr(u, "get_rol_display", lambda: getattr(u, "rol", ""))(),
            "es_staff": u.is_staff,
            "creado": u.date_joined,
            "ultimo_login": u.last_login,
        }
        return ctx
