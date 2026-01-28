import re

# Palabras que no se capitalizan (apellidos compuestos)
PARTICULAS = {"de", "del", "la", "las", "los", "y"}

def _smart_title(s: str) -> str:
    """
    Capitaliza 'Juan perez de la cruz' -> 'Juan Perez de la Cruz'
    pero mantiene partículas en minúscula.
    """
    parts = re.split(r"\s+", s.strip())
    fixed = []
    for w in parts:
        wl = w.lower()
        if wl in PARTICULAS:
            fixed.append(wl)
        else:
            fixed.append(w[:1].upper() + w[1:].lower())
    return " ".join(fixed)

def split_full_name(full_name: str):
    """
    Divide un nombre completo en (nombres, apellidos) con reglas simples:

    - 1 palabra  -> nombres = 1 palabra, apellidos = ""
    - 2 palabras -> 1 nombre, 1 apellido
    - 3 palabras -> 2 nombres, 1 apellido
    - 4+         -> 2 nombres, 2 apellidos (las dos últimas)
    """
    if not full_name:
        return "", ""

    words = [w for w in re.split(r"\s+", full_name.strip()) if w]
    n = len(words)

    if n == 1:
        nombres = words[0]
        apellidos = ""
    elif n == 2:
        nombres = words[0]
        apellidos = words[1]
    elif n == 3:
        nombres = " ".join(words[:2])
        apellidos = words[2]
    else:
        nombres = " ".join(words[:2])
        apellidos = " ".join(words[-2:])

    return _smart_title(nombres), _smart_title(apellidos)

# Formato del numero de telefono

def normalize_ec_phone(raw: str):
    """
 
    """
    if not raw:
        return None, "teléfono vacío"

    s = str(raw).strip().lower()
    s = s.replace("whatsapp:", "")  # si viene de Twilio/WA
    s = re.sub(r"[^\d+]", "", s)    # deja solo + y dígitos

    # +593XXXXXXXXX
    if s.startswith("+593"):
        digits = re.sub(r"\D", "", s)[3:]  # después de 593
        if len(digits) == 9:
            return "+593" + digits, None
        return None, "teléfono ecuatoriano inválido (se esperan 9 dígitos después de +593)"

    # 593XXXXXXXXX
    if s.startswith("593"):
        digits = s[3:]
        if len(digits) == 9:
            return "+593" + digits, None
        return None, "teléfono ecuatoriano inválido (se esperan 9 dígitos después de 593)"

    # 0XXXXXXXXX (10 dígitos móvil) -> quitamos el 0 y anteponemos +593
    if s.startswith("0") and len(s) == 10:
        return "+593" + s[1:], None

    # 9 dígitos a secas -> asumimos móvil y anteponemos +593
    if len(s) == 9 and s[0].isdigit():
        return "+593" + s, None

    return None, "formato de teléfono no permitido (sólo Ecuador +593)"

def format_ec_e164(e164: str):
    """
    Devuelve '+593 9XX XXX XXX' si es un E.164 ecuatoriano válido,
    en caso contrario retorna el string tal cual.
    """
    if not isinstance(e164, str):
        return e164
    m = re.fullmatch(r"\+593(\d{9})", e164)
    if not m:
        return e164
    nine = m.group(1)  # 9 dígitos
    # 3-3-3
    return f"+593 {nine[0:3]} {nine[3:6]} {nine[6:9]}"
