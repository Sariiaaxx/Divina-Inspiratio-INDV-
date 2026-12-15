"""Controlador de autenticación, registro, gestión de usuarios y códigos de invitación."""
from modelo.bares_modelo import BaresModelo
from modelo.codigos_modelo import CodigosModel
from modelo.database_modelo import ErrorAlmacenamiento
from modelo.usuarios_modelo import ROLES, UsuarioExistente, UsuariosModel
from controlador.cache_controlador import CacheMemoria


class AutentificacionControlador:
    def __init__(
        self,
        usuarios: UsuariosModel,
        codigos: CodigosModel,
        bares: BaresModelo,
        router,
        cache: CacheMemoria = None,
    ):
        self.usuarios = usuarios
        self.codigos = codigos
        self.bares = bares
        self.router = router
        self.cache = cache or CacheMemoria()
        self.usuario_actual = None

    # ---------- sesión ----------
    def iniciar_sesion(self, correo: str, password: str):
        correo = (correo or "").strip()
        if not correo or not password:
            return False, "Introduce tu correo y contraseña."
        try:
            usuario = self.usuarios.validar_credenciales(correo, password)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        if not usuario:
            return False, "Correo o contraseña incorrectos."
        self.usuario_actual = usuario
        self.router.navegar(usuario["rol"])
        return True, f"Bienvenido, {usuario['nombre']}."

    def cerrar_sesion(self):
        self.usuario_actual = None
        self.router.navegar("login")

    def registrar(
        self,
        nombre: str,
        correo: str,
        password: str,
        *args,
        rol: str = "vecino",
        codigo: str = "",
        confirmar: str = None,
    ):
        if len(args) == 1:
            if args[0] in ROLES:
                rol = args[0]
            else:
                confirmar = args[0]
        elif len(args) == 2:
            if args[0] in ROLES:
                rol, codigo = args[0], args[1]
            elif args[1] in ROLES:
                confirmar, rol = args[0], args[1]
            else:
                rol, codigo = args[0], args[1]
        elif len(args) >= 3:
            if args[1] in ROLES:
                confirmar, rol, codigo = args[0], args[1], args[2]
            else:
                rol, codigo, confirmar = args[0], args[1], args[2]

        nombre = (nombre or "").strip()
        correo = (correo or "").strip().lower()
        codigo = (codigo or "").strip()
        rol = (rol or "vecino").strip().lower()

        if not nombre or not correo or not password:
            return False, "Completa todos los campos obligatorios."
        if confirmar is not None and password != confirmar:
            return False, "Las contraseñas no coinciden."
        if "@" not in correo:
            return False, "Introduce un correo electrónico válido."
        if len(password) < 4:
            return False, "La contraseña debe tener al menos 4 caracteres."
        if rol not in ROLES or rol == "admin":
            return False, "Rol no válido."

        requiere_codigo = rol in ("autoridad", "propietario")
        try:
            if requiere_codigo:
                if not codigo:
                    return False, "Necesitas un código de invitación para este rol."
                if not self.codigos.validar(codigo, rol):
                    return False, "El código de invitación no es válido, ya fue usado o no corresponde a este rol."

            self.usuarios.registrar(nombre, correo, password, rol)
            if requiere_codigo:
                self.codigos.usar(codigo, rol, correo)
        except UsuarioExistente:
            return False, "Ya existe una cuenta registrada con ese correo."
        except (ValueError, ErrorAlmacenamiento) as e:
            return False, str(e)

        self.cache.invalidar("usuarios:", "codigos:")
        return True, "Cuenta creada correctamente. Ya puedes iniciar sesión."

    # ---------- administración de usuarios y códigos ----------
    def total_usuarios(self) -> int:
        try:
            return self.cache.obtener("usuarios:total", 5.0, self.usuarios.contar)
        except ErrorAlmacenamiento:
            return 0

    def listar_usuarios_pagina(self, pagina: int, tamano: int):
        try:
            return self.cache.obtener(
                f"usuarios:pag:{pagina}:{tamano}",
                3.0,
                lambda: self.usuarios.listar_pagina(pagina, tamano),
            )
        except ErrorAlmacenamiento:
            return [], 0, 1

    def listar_codigos_pagina(self, pagina: int, tamano: int):
        try:
            return self.cache.obtener(
                f"codigos:pag:{pagina}:{tamano}",
                3.0,
                lambda: self.codigos.listar_pagina(pagina, tamano),
            )
        except ErrorAlmacenamiento:
            return [], 0, 1

    def generar_codigo(self, rol: str):
        if not self.usuario_actual or self.usuario_actual.get("rol") != "admin":
            return False, "Solo el Admin Supremo puede generar códigos."
        if rol not in ("autoridad", "propietario"):
            return False, "Tipo de código no válido."
        try:
            codigo = self.codigos.generar(rol)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        self.cache.invalidar("codigos:")
        return True, codigo

    def eliminar_usuario(self, uid: str):
        if not self.usuario_actual or self.usuario_actual.get("rol") != "admin":
            return False, "Solo el Admin Supremo puede dar de baja usuarios."
        if uid == self.usuario_actual.get("id"):
            return False, "No puedes eliminar tu propia cuenta."
        try:
            objetivo = self.usuarios.obtener(uid)
            if not objetivo:
                return False, "El usuario ya no existe."
            if objetivo.get("rol") == "admin":
                return False, "No se puede eliminar la cuenta de Admin Supremo."
            self.usuarios.eliminar(uid)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        self.cache.invalidar("usuarios:", "codigos:", "bares:")
        return True, f"Usuario «{objetivo['nombre']}» y su código asociado eliminados."