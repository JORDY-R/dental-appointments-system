from django.urls import path
from .views import (
    CitasPorDiaView, api_slots, api_create, agendar_cita_web,
    cita_inline, cita_guardar, cita_cambiar_estado,
    dashboard,
    dashboard_pacientes,
    dashboard_alertas,
    dashboard_ingresos, 
    ack_cita_nueva,
)

app_name = "agenda"

urlpatterns = [
    # Mostrar el listado de cada cita
    path("", CitasPorDiaView.as_view(), name="lista"),
    
    # mostrar los horarios disponibles de cada cita
    path("api/slots",  api_slots,  name="slots"),
    
    # crear la cita desde el chatbot n8n
    path("api/create", api_create, name="create"),
    
    # Crear la cita desde la app web
    path("nueva/", agendar_cita_web, name="nueva"),

    # detalles de cada cita
    path("cita/<int:pk>/inline",         cita_inline,         name="cita_inline"),
    path("cita/<int:pk>/guardar",        cita_guardar,        name="cita_guardar"),
    path("cita/<int:pk>/cambiar-estado", cita_cambiar_estado, name="cita_cambiar_estado"),
    
    #Dashbord
    path("dashboard/", dashboard, name="dashboard"),  

    # Dashboard - pestaña pacientes
    path("dashboard/pacientes/", dashboard_pacientes, name="dashboard_pacientes"),

    # Dashboard - pestaña de ingresos
    path("dashboard/ingresos/", dashboard_ingresos, name="dashboard_ingresos"),

    # Dashboard - pestaña de alertas
    path("dashboard/alertas/", dashboard_alertas, name="dashboard_alertas"),

    # notificacion de citas nuevas
    path("ack-cita-nueva/", ack_cita_nueva, name="ack_cita_nueva"),

]
