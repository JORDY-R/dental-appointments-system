from django.urls import path
from .views import (
    panel,                   
    lista,                  
    exists_paciente,
    create_paciente_api,
    PacienteDetalleView,
    PacienteEditarView,
    PacienteCreateView,      # <- la nueva vista para registrar pacientes
    ack_pacientes_nuevos,
)

app_name = 'pacientes'

urlpatterns = [
    path('', lista, name='lista'),
    path('panel/', panel, name='panel'),

    # APIs usadas por n8n
    path('api/exists/', exists_paciente, name='exists_paciente'),
    path('api/create/', create_paciente_api, name='create_paciente'),

    # Ficha y edición
    path('<int:pk>/', PacienteDetalleView.as_view(), name='detalle'),
    path('<int:pk>/editar/', PacienteEditarView.as_view(), name='editar'),

    # Nuevo paciente
    path('nuevo/', PacienteCreateView.as_view(), name='nuevo'),

    # notificar nuevos pacientes
    path('nuevos/ack/', ack_pacientes_nuevos, name='ack_pacientes_nuevos'),
]
