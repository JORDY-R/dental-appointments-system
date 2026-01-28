from django.urls import path
from . import views

urlpatterns = [
    path('bot/state', views.state_view, name='bot_state'),
    path('pacientes', views.create_paciente, name='create_paciente'),
]

