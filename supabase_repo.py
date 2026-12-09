"""Acceso a la tabla usuarios de Supabase. Las contraseñas van cifradas con Fernet."""
import os
import httpx
from cryptography.fernet import Fernet, InvalidToken

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_KEY"].strip()
FERNET = Fernet(os.environ["CIFRADO_KEY"].encode())
TABLA = f"{SUPABASE_URL}/rest/v1/usuarios"

def _cab() -> dict:
    cab = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    if SUPABASE_KEY.startswith("eyJ"):
        cab["Authorization"] = f"Bearer {SUPABASE_KEY}"
    return cab

def cifrar(texto: str) -> str:
    return FERNET.encrypt(texto.encode()).decode()

def descifrar(texto: str) -> str:
    try:
        return FERNET.decrypt(texto.encode()).decode()
    except InvalidToken:
        return texto

# ... (el resto de tus funciones listar, existe, guardar se mantienen igual) ...


def listar() -> list[dict]:
    r = httpx.get(
        TABLA,
        headers=_cab(),
        params={"select": "codigo,password,nombre", "order": "codigo.asc"},
        timeout=20,
    )
    r.raise_for_status()
    return [
        {
            "codigo": f["codigo"],
            "contrasena": descifrar(f["password"]),
            "nombre": f.get("nombre", ""),
        }
        for f in r.json()
    ]


def existe(codigo: str) -> bool:
    r = httpx.get(
        TABLA,
        headers=_cab(),
        params={"codigo": f"eq.{codigo}", "select": "codigo"},
        timeout=10,
    )
    r.raise_for_status()
    return len(r.json()) > 0


def guardar(codigo: str, contrasena: str, nombre: str) -> None:
    r = httpx.post(
        TABLA,
        headers=_cab(),
        json={"codigo": codigo, "password": cifrar(contrasena), "nombre": nombre},
        timeout=10,
    )
    r.raise_for_status()


