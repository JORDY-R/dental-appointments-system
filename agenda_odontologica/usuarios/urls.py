from django.urls import path, reverse_lazy
from django.contrib.auth import views as auth_views
from .views import RegistroUsuarioView, LoginUsuarioView, logout_view, PerfilView

app_name = "usuarios"

urlpatterns = [
    path("registro/", RegistroUsuarioView.as_view(), name="registro"),
    path("login/",    LoginUsuarioView.as_view(),   name="login"),
    path("logout/",   logout_view,                  name="logout"),
    path("perfil/",   PerfilView.as_view(),         name="perfil"),

    # === Password Reset ===
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="usuarios/password_reset_form.html",
            email_template_name="usuarios/password_reset_email.html",
            subject_template_name="usuarios/password_reset_subject.txt",
            # usar namespace para evitar NoReverseMatch
            success_url=reverse_lazy("usuarios:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="usuarios/password_reset_done.html"
        ),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="usuarios/password_reset_confirm.html",
            # redirección correcta tras cambiar la contraseña
            success_url=reverse_lazy("usuarios:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="usuarios/password_reset_complete.html"
        ),
        name="password_reset_complete",
    ),
]