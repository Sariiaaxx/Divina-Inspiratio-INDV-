#!/usr/bin/env python3
"""Importa los datos antiguos de registros/*.json (usuarios, bares, códigos) a la base de datos SQL.

    python database/migrar_json.py

Es seguro repetirlo: lo que ya existe no se duplica. Se hace en UNA transacción (todo o nada).
Las contraseñas se conservan (se importa el hash, no la contraseña)."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from modelo.database_modelo import obtener_bd, ErrorBaseDatos  # noqa: E402

REGISTROS = RAIZ / "registros"


def leer(nombre):
    ruta = REGISTROS / nombre
    if not ruta.exists():
        print(f"  (no existe {nombre}, se omite)")
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, list) else []
    except (OSError, ValueError) as e:
        print(f"  No se pudo leer {nombre}: {e}")
        return []


def main():
    try:
        bd = obtener_bd()
    except ErrorBaseDatos as e:
        print(f"No se pudo conectar con la base de datos: {e}")
        return 1
    usuarios, bares, codigos = leer("usuarios.json"), leer("bares.json"), leer("codigos.json")
    n = {"usuarios": 0, "bares": 0, "codigos": 0}
    with bd.transaccion() as tx:
        for u in usuarios:
            rol = u.get("rol") if u.get("rol") in ("admin", "autoridad", "propietario", "vecino") else "vecino"
            if rol == "admin" and tx.uno("SELECT id FROM usuarios WHERE rol = ?", ("admin",)):
                # ya hay un admin (el preestablecido): se sustituye por el del JSON
                tx.ejecutar("UPDATE usuarios SET nombre=?, correo=?, salt=?, password_hash=? WHERE rol=?",
                            (u["nombre"], u["correo"], u["salt"], u["password_hash"], "admin"))
                n["usuarios"] += 1
                continue
            n["usuarios"] += tx.ejecutar(
                "INSERT INTO usuarios (id, nombre, correo, salt, password_hash, rol, creado) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (u["id"], u["nombre"], u["correo"], u["salt"], u["password_hash"], rol,
                 str(u.get("creado", ""))[:19].replace("T", " ") or "1970-01-01 00:00:00"))
        for b in bares:
            if not tx.uno("SELECT id FROM usuarios WHERE id = ?", (b.get("propietario_id"),)):
                print(f"  Local «{b.get('nombre')}» omitido: su propietario no existe.")
                continue
            n["bares"] += tx.ejecutar(
                "INSERT INTO bares (id, nombre, capacidad, numero, estado, cerrado_por, propietario_id, "
                "apertura, cierre) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (b["id"], b["nombre"], b["capacidad"], b["numero"], b.get("estado", "abierto"),
                 b.get("cerrado_por"), b["propietario_id"], b.get("apertura", "18:00"), b.get("cierre", "02:00")))
        for c in codigos:
            n["codigos"] += tx.ejecutar(
                "INSERT INTO codigos_invitacion (codigo, rol, creado, usado, usado_por, usado_en) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (c["codigo"], c["rol"], str(c.get("creado", ""))[:19].replace("T", " ") or "1970-01-01 00:00:00",
                 bool(c.get("usado")), c.get("usado_por"),
                 (str(c["usado_en"])[:19].replace("T", " ") if c.get("usado_en") else None)))
    print(f"Migración completada: {n['usuarios']} usuarios, {n['bares']} locales, {n['codigos']} códigos.")
    print("Los archivos JSON no se han borrado: conserva una copia hasta comprobar que todo funciona.")
    return 0


if __name__ == "__main__":
    sys.exit(main())