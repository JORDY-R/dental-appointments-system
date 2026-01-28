from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Usuario

class RegistroForm(forms.ModelForm):
    password1 = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={
            "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500"
        })
    )
    password2 = forms.CharField(
        label='Confirmación',
        widget=forms.PasswordInput(attrs={
            "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500"
        })
    )

    class Meta:
        model = Usuario
        fields = ('email', 'nombres', 'rol')
        widgets = {
            'email': forms.EmailInput(attrs={
                "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500",
                "autocomplete": "email",
            }),
            'nombres': forms.TextInput(attrs={
                "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500"
            }),
            'rol': forms.Select(attrs={
                "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-sky-500"
            }),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError("Este correo ya está registrado.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', "Las contraseñas no coinciden.")
        if p1 and len(p1) < 8:
            self.add_error('password1', "La contraseña debe tener mínimo 8 caracteres.")
        return cleaned

    def save(self, commit=True):
        email = self.cleaned_data['email']
        nombres = self.cleaned_data.get('nombres', '')
        rol = self.cleaned_data.get('rol', 'admin')
        password = self.cleaned_data['password1']

        user = Usuario.objects.create_user(
            email=email,
            password=password,
            nombres=nombres,
            rol=rol,
            is_active=True,
            is_staff=(rol == 'admin'),  # si se registra como admin, ve todo
        )
  
        user.first_name = (nombres or '').split(' ')[0]
        user.save(update_fields=['first_name'])
        return user


class LoginForm(AuthenticationForm):
    
    username = forms.EmailField(
        label='Correo',
        widget=forms.EmailInput(attrs={
            "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500",
            "autocomplete": "email",
        })
    )
    password = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={
            "class": "mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-sky-500",
            "autocomplete": "current-password",
        })
    )
