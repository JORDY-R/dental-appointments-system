# Sistema de Agendamiento Odontológico con Chatbot WhatsApp

Plataforma web desarrollada en **Django** para la gestión de un consultorio odontológico, integrada con un **chatbot de WhatsApp** mediante **Twilio** y **n8n**, que automatiza el registro de pacientes y el agendamiento de citas.

## Funcionalidades principales
- Gestión de usuarios con roles (Administrador / Recepcionista)
- Registrar pacientes (App web y en chatbot):
  - Registro con datos del paciente usando la cedula como id de cada paciente
  - Valida si el paciente ya esta o no registrado
  - Crear citas solo si el paciente esta registrado

- Gestión de pacientes
  - Lista de pacientes en pila con buscado por nombre o cedula 
  - Editar informacion de pacientes (excepto la cedula)
  - Mostrar notificacion si hay pacientes nuevos registrados
  - Historial clinico basico por cada paciente, mostrando la citas que tiene y su informacion

- Gestión de citas:
  - validación de disponibilidad
  - prevención de conflictos de horario
  - historial de citas
  - Crear citas solo si paciente esta registrado
  - Validadcion de citas hasta 3 meses desde la fecha en la que se encuentran

- Dashboard administrativo:
  - citas 
  - Pacientes
  - ingresos
  - Alertas

- Chatbot automatizado vía WhatsApp:
  - registro de pacientes con validaciones respectivas
  - creación de citas con validaciones 

- Seguridad y exposición del sistema mediante Cloudflare Tunnel

## Arquitectura general
1. El paciente envía un mensaje por WhatsApp
2. Twilio recibe el mensaje
3. Twilio lo envía a un workflow en n8n
4. n8n procesa la lógica conversacional
5. n8n consume la API del backend Django
6. Django responde con los datos necesarios
7. n8n envía la respuesta final al paciente por WhatsApp

## Tecnologías utilizadas
### Backend y automatización
- Python
- Django
- Base de datos: SQLite (entorno de desarrollo)
- n8n
- Twilio WhatsApp API
- Cloudflare Tunnel

### Herramientas
- Docker (uso básico para levantar n8n)
- PowerShell (ejecución de comandos y Cloudflare Tunnel)
- Git / GitHub

## Requisitos previos
- Python 3.10 o superior
- pip

## Detalles importantes
 La base de datos original **no se incluye** porque contiene información real y sensible.  
Al ejecutar las migraciones se creará una base de datos nueva automáticamente.

## Instalación (entorno local)

### 1. Clonar el repositorio
```bash
git clone https://github.com/JORDY-R/dental-appointments-system.git
cd agenda_odontologica
