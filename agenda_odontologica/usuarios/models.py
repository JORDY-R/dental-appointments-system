from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

# Manager para usuario sin username (usa email)
class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("El correo es obligatorio")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('El superusuario debe tener is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('El superusuario debe tener is_superuser=True.')

        return self.create_user(email, password, **extra_fields)

class Usuario(AbstractUser):
    ROLES = (
        ('admin', 'Administrador'),
        ('recepcionista', 'Recepcionista'),
    )

    username = None  
    email = models.EmailField('Correo', unique=True)

    nombres = models.CharField('Nombres', max_length=100, blank=True)
    rol = models.CharField('Rol', max_length=20, choices=ROLES, default='admin')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []  # no pedimos nada extra al crear superusuario

    objects = UsuarioManager()
    
    def get_full_name(self):
        # Muestra 'nombres' si no tienes first_name/last_name
        return self.nombres or super().get_full_name()

    def __str__(self):
        return f"{self.nombres or ''} <{self.email}>"

    @property
    def es_admin(self):
        return self.rol == "admin"

    @property
    def es_recepcionista(self):
        return self.rol == "recepcionista"