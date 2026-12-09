"""Consulta el portal de la UNSAAC. Login directo, sin captcha."""
import os

import httpx

API_AUTH = os.getenv("API_AUTH", "https://ccsvc1.unsaac.edu.pe:8000/api")
API_ALUMNO = os.getenv("API_ALUMNO", "https://intranetalumnos.unsaac.edu.pe:8500/api")
VERIFICAR_TLS = os.getenv("VERIFICAR_TLS_UNSAAC", "false").lower() == "true"


async def _login(cliente: httpx.AsyncClient, codigo: str, contrasena: str):
    r = await cliente.post(
        f"{API_AUTH}/autenticaralumno",
        json={"username": codigo, "password": contrasena},
    )
    if r.status_code in (400, 401, 403):
        return None, "Credenciales incorrectas"
    if r.status_code != 200:
        return None, f"Portal HTTP {r.status_code}"
    try:
        datos = r.json()
    except ValueError:
        return None, "Respuesta no válida del portal"
    token = datos.get("token") or datos.get("tokenJwt")
    return (token, "") if token else (None, "El portal no entregó token")


async def validar_credenciales(codigo: str, contrasena: str) -> tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=15, verify=VERIFICAR_TLS) as c:
            token, err = await _login(c, codigo, contrasena)
            return (True, "") if token else (False, err)
    except httpx.HTTPError as e:
        return False, f"Sin conexión con la UNSAAC ({type(e).__name__})"


async def verificar(codigo: str, contrasena: str) -> dict:
    """Devuelve {'codigo', 'ok', 'cupo', 'detalle', 'error'}."""
    try:
        async with httpx.AsyncClient(timeout=15, verify=VERIFICAR_TLS) as c:
            token, err = await _login(c, codigo, contrasena)
            if not token:
                return {"codigo": codigo, "ok": False, "cupo": False, "error": err}

            r = await c.get(
                f"{API_ALUMNO}/Alumno/Bienestar/EstadoReserva",
                headers={"hash": token},
            )
            if r.status_code != 200:
                return {"codigo": codigo, "ok": False, "cupo": False,
                        "error": f"Estado HTTP {r.status_code}"}

            datos = r.json()
            return {
                "codigo": codigo,
                "ok": True,
                "cupo": bool(datos.get("tieneCupoActivo")),
                "detalle": str(datos.get("cupo", "") or ""),
                "error": "",
            }
    except httpx.HTTPError as e:
        return {"codigo": codigo, "ok": False, "cupo": False,
                "error": f"Red: {type(e).__name__}"}