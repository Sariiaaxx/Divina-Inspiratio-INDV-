"""Punto de entrada de Divine Inspiratio (PostgreSQL Supabase + Flet)."""
import flet as ft

from vista import componentes_vista as c
from modelo.database_modelo import obtener_bd
from modelo.usuarios_modelo import UsuariosModel
from modelo.codigos_modelo import CodigosModel
from modelo.bares_modelo import BaresModelo
from modelo.sensores_modelo import SensoresModelo
from modelo.reservas_modelo import ReservasModelo
from modelo.conflictos_modelo import ConflictosModelo
from modelo.mensajes_modelo import MensajesModelo
from modelo.prediccion_modelo import PrediccionModelo

from controlador.app_router import AppRouter
from controlador.autentificacion_controlador import AutentificacionControlador
from controlador.cache_controlador import CacheMemoria
from controlador.crud_bares_controlador import CrudBaresControlador
from controlador.sensores_controlador import SensoresControlador
from controlador.reservas_controlador import ReservasControlador
from controlador.conflictos_controlador import ConflictosControlador
from controlador.mensajes_controlador import MensajesControlador
from controlador.prediccion_controlador import PrediccionControlador


def main(page: ft.Page):
    page.title = "Divine Inspiratio · Bajos de Argüelles"
    c.aplicar_tema(page)
    page.padding = 0

    bd = obtener_bd()
    cache = CacheMemoria()

    usuarios = UsuariosModel(bd)
    codigos = CodigosModel(bd)
    bares = BaresModelo(bd)
    sensores_mod = SensoresModelo(bd)
    reservas_mod = ReservasModelo(bd)
    conflictos_mod = ConflictosModelo(bd)
    mensajes_mod = MensajesModelo(bd)
    prediccion_mod = PrediccionModelo(sensores_mod, bares)

    router = AppRouter(page)
    auth = AutentificacionControlador(usuarios, codigos, bares, router, cache)
    sesion = lambda: auth.usuario_actual

    crud = CrudBaresControlador(bares, usuarios, sesion, cache, sensores_mod)
    sensores = SensoresControlador(sensores_mod, bares, sesion, cache, reservas_mod)
    reservas = ReservasControlador(reservas_mod, bares, sensores_mod, sesion, cache)
    conflictos = ConflictosControlador(conflictos_mod, bares, sesion, cache)
    mensajes = MensajesControlador(mensajes_mod, usuarios, sesion, cache)
    prediccion = PrediccionControlador(prediccion_mod, bares, sesion, cache)

    router.registrar_controladores(auth, crud, sensores, mensajes, prediccion, reservas, conflictos)
    router.navegar("login")


if __name__ == "__main__":
    (getattr(ft, "run", None) or ft.app)(main)