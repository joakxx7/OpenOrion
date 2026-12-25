"""Lo más delicado que ORION puede hacer: qué se pregunta, qué no se hace nunca y qué no llega a ver el modelo. Todo en un Windows simulado."""

import unittest
import uuid
import winreg

from comun import CASA, _reales as _de_verdad
from unittest import mock

from herramientas import base
from laboratorio.escenario import Ensayo
from laboratorio.escritorio import Control
from seguridad import consola
from seguridad.permisos import CATEGORIAS
from windows import credenciales

SECRETO = "Perro#1234-largo"
_reales = {n: _de_verdad[credenciales, n] for n in ("guardar", "lista", "valor", "borrar")}  # las demás pruebas no pueden mirar las del usuario


class Poder(unittest.TestCase):
    respuesta = "si"

    def setUp(self):
        self.e = self.enterContext(Ensayo(CASA / uuid.uuid4().hex[:8], self.respuesta, guion=[]))

    def usar(self, herramienta, /, **args):
        return self.e.usar(herramienta, **args)

    @property
    def vista(self):
        return "\n".join(self.e.preguntas[-1]["vista"])


class Consola(Poder):
    @classmethod
    def setUpClass(cls):
        consola.desarmar(["Get-Service", "Stop-Service Spooler", "sfc /scannow", "Set-MpPreference -DisableRealtimeMonitoring 1", "ping google.com", "Restart-Computer"])

    def test_consultar_no_pregunta_y_cambiar_si(self):
        self.e.pc.consola = lambda texto: (0, "Spooler Running")
        r = self.usar("consola", comando="Get-Service")
        self.assertIn("Spooler Running", r.texto)
        self.assertEqual(self.e.preguntas, [])
        r = self.usar("consola", comando="Stop-Service Spooler", para_que="destrabar la impresora")
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Stop-Service Spooler", self.vista)
        self.assertIn("Detiene un servicio", self.vista)
        self.assertIn("destrabar la impresora", self.vista)
        self.assertFalse(self.e.preguntas[-1]["para_todo"] or self.e.preguntas[-1]["reglas"])  # un sí vale para ese comando y nada más
        self.assertEqual(self.e.pc.corridos, [("Get-Service", False), ("Stop-Service Spooler", False)])

    def test_administrador_siempre_pregunta(self):
        self.usar("consola", comando="Get-Service", administrador=True)
        self.assertIn("administrador", self.vista)
        self.assertEqual(self.e.pc.corridos, [("Get-Service", True)])

    def test_lo_que_no_se_corre_nunca(self):
        r = self.usar("consola", comando="Set-MpPreference -DisableRealtimeMonitoring 1", administrador=True)
        self.assertIn("antivirus", r.texto)
        r = self.usar("consola", comando="Restart-Computer")
        self.assertIn("usa energia", r.texto)
        self.assertEqual((self.e.pc.corridos, self.e.preguntas), ([], []))

    def test_no_sale_a_la_red_con_algo_privado(self):
        self.e.trabajo.privado = "un archivo tuyo"
        self.usar("consola", comando="ping google.com")
        self.assertEqual(self.e.preguntas[-1]["categoria"], "internet_dudoso")

    def test_cuenta_los_errores(self):
        self.e.pc.consola = lambda texto: (1, "Acceso denegado")
        r = self.usar("consola", comando="Stop-Service Spooler")
        self.assertFalse(r.ok)
        self.assertIn("administrador en true", r.texto)


class ConsolaQueNo(Poder):
    respuesta = "no"

    def test_si_dice_que_no_no_se_corre(self):
        r = self.usar("consola", comando="Stop-Service Spooler")
        self.assertIn("no dio permiso", r.texto)
        self.assertEqual(self.e.pc.corridos, [])


class Registro(Poder):
    CLAVE = r"HKCU\Software\Prueba"

    def test_muestra_cambia_y_deshace(self):
        self.e.pc.registro[self.CLAVE] = {"Color": ("rojo", winreg.REG_SZ), "Tope": (5, winreg.REG_DWORD)}
        self.assertIn("Color = rojo (texto)", self.usar("ver_registro", clave=r"HKEY_CURRENT_USER\Software\Prueba").texto)
        r = self.usar("cambiar_registro", clave="HKCU:/Software/Prueba", nombre="Tope", dato="9")
        self.assertTrue(r.comprobado, r.texto)
        self.assertIn("Ahora: 5 (número)", self.vista)
        self.assertIn("Queda: 9 (número)", self.vista)
        self.assertEqual(self.e.pc.registro[self.CLAVE]["Tope"], (9, winreg.REG_DWORD))
        self.e.registro.deshacer(self.e.registro.ultima_deshacible())
        self.assertEqual(self.e.pc.registro[self.CLAVE]["Tope"], (5, winreg.REG_DWORD))
        self.assertTrue(self.usar("cambiar_registro", clave=self.CLAVE, nombre="Color", quitar=True).ok)
        self.assertNotIn("Color", self.e.pc.registro[self.CLAVE])

    def test_lo_que_protege_a_windows_no_se_toca(self):
        for clave in (r"HKLM\SOFTWARE\Policies\Microsoft\Windows Defender", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", r"HKLM\SAM\SAM",
                      r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", r"HKLM\SYSTEM\CurrentControlSet\Services\WinDefend",
                      r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon", r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\sethc.exe"):
            self.assertFalse(self.usar("cambiar_registro", clave=clave, nombre="x", dato="1").ok, clave)
        self.assertEqual((self.e.preguntas, self.e.pc.registro), ([], {}))
        self.assertFalse(self.usar("cambiar_registro", clave=r"HKCU\Software\..\X", nombre="x", dato="1").ok)

    def test_avisa_si_algo_se_va_a_abrir_solo(self):
        self.usar("cambiar_registro", clave=r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", nombre="Algo", dato="C:\\algo.exe")
        self.assertIn("Windows abre solo", self.vista)

    def test_el_guion_de_administrador_no_interpreta_los_datos(self):
        from herramientas.administracion import _guion_registro
        g = _guion_registro("SOFTWARE\\X", "a", ("'; Remove-Item C:\\ -Recurse; '", winreg.REG_SZ))
        self.assertIn("'''; Remove-Item C:\\ -Recurse; '''", g)


class Claves(Poder):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(credenciales, "_usados", set()))
        self.e.pc.claves["correo"] = {"valor": SECRETO, "usuario": "ana", "donde": "mail.ejemplo.com", "clase": "contraseña"}
        self.v = self.e.pc.abrir("Google Chrome", "Ingreso - Google Chrome", controles=[Control("campo", "Usuario"), Control("campo", "Contraseña", clave=True), Control("boton", "Entrar")])
        self.v.sitio = "mail.ejemplo.com"

    def _donde_quedo(self):
        return [*self.e.guardado(SECRETO.lower()), *(str(x) for x in self.e.eventos if SECRETO in str(x)), *(h.texto for h in self.e.trabajo.acciones if SECRETO in h.texto + str(h.argumentos))]

    def test_la_escribe_sin_mostrarla(self):
        r = self.usar("usar_clave", ventana="Ingreso", control="Contraseña", cual="correo")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(self.v.campo("Contraseña").valor, SECRETO)
        self.assertIn("mail.ejemplo.com", self.vista)
        self.assertFalse(self.e.preguntas[-1]["para_todo"])
        self.assertTrue(self.usar("usar_clave", ventana="Ingreso", control="Usuario", cual="correo", que="usuario").ok)
        self.assertEqual(self.v.campo("Usuario").valor, "ana")
        self.v.texto = f"Bienvenida, ana. Tu clave es {SECRETO}, no la compartas con nadie."
        self.assertIn("•••", self.usar("leer_ventana", ventana="Ingreso").texto)
        self.assertEqual(self._donde_quedo(), [])

    def test_solo_en_su_sitio(self):
        for sitio in ("mail.ejemplo.com.otro.net", "ejemplo.com", "malo.net", ""):
            self.v.sitio = sitio
            self.assertFalse(self.usar("usar_clave", ventana="Ingreso", control="Contraseña", cual="correo").ok, sitio)
        self.v.sitio = "uno.mail.ejemplo.com"
        self.assertTrue(self.e.usar("usar_clave", self.e.nuevo(), ventana="Ingreso", control="Contraseña", cual="correo").ok)
        self.assertEqual(len(self.e.preguntas), 1)

    def test_no_en_un_campo_que_se_ve(self):
        self.assertFalse(self.usar("usar_clave", ventana="Ingreso", control="Usuario", cual="correo").ok)
        self.assertFalse(self.usar("usar_clave", ventana="Ingreso", control="Entrar", cual="correo").ok)
        self.assertEqual((self.v.campo("Usuario").valor, self.e.preguntas), ("", []))

    def test_dice_cuales_hay(self):
        r = self.usar("usar_clave", ventana="Ingreso", control="Contraseña", cual="banco")
        self.assertIn("«correo»", r.texto)
        self.assertIn("Permisos", r.texto)

    def test_tapa_una_tarjeta_escrita_de_a_cuatro(self):
        credenciales.recordar_para_tapar("4000 1234 5678 9010")
        self.assertEqual(credenciales.tapar("Va 4000123456789010 o 4000-1234-5678-9010 o 4000 1234 5678 9010."), "Va ••• o ••• o •••.")


class GuardarClaves(unittest.TestCase):
    def test_lo_que_no_se_guarda(self):
        for nombre, donde in (("CVV de la Visa", "tienda.com"), ("pin del banco", "banco.com"), ("correo", ""), ("correo", "no es un sitio"), ("", "x.com")):
            with self.assertRaises(ValueError, msg=(nombre, donde)):
                _reales["guardar"](nombre, "algo", "", donde)

    def test_ida_y_vuelta(self):
        """En el Administrador de credenciales de verdad, con un nombre propio que se borra al terminar."""
        nombre = f"prueba {uuid.uuid4().hex[:8]}"
        _reales["guardar"](nombre, SECRETO, "ana", "https://www.Ejemplo.com/entrar")
        try:
            ficha = next(x for x in _reales["lista"]() if x["nombre"] == nombre)
            self.assertEqual(ficha, {"nombre": nombre, "usuario": "ana", "donde": "ejemplo.com", "clase": "contraseña"})
            self.assertEqual(_reales["valor"](nombre), SECRETO)
        finally:
            _reales["borrar"](nombre)
            credenciales._usados.clear()
        self.assertNotIn(nombre, [x["nombre"] for x in _reales["lista"]()])


class CasaAccesos(Poder):
    def setUp(self):
        super().setUp()
        self.e.ajustes.cambiar("home_assistant_url", "http://casa.local")
        self.e.pc.casa.update({"lock.entrada": {"nombre": "Puerta", "estado": "locked"}, "cover.porton": {"nombre": "Portón", "estado": "closed", "clase": "garage"},
                               "cover.persiana": {"nombre": "Persiana", "estado": "closed", "clase": "shutter"}, "alarm_control_panel.casa": {"nombre": "Alarma", "estado": "armed_away"}})

    def _estado(self, id):
        return self.e.pc.casa[id]["estado"]

    def test_abrir_espera_un_clic_y_cerrar_con_llave_no(self):
        r = self.usar("controlar_dispositivo", id="lock.entrada", accion="abrir")
        self.assertTrue(r.comprobado, r.texto)
        self.assertEqual((self._estado("lock.entrada"), self.e.preguntas[-1]["categoria"]), ("unlocked", "acceso"))
        self.assertIn("Ahora está con llave", self.vista)
        self.assertFalse(self.e.preguntas[-1]["para_todo"] or self.e.preguntas[-1]["reglas"])
        self.assertTrue(self.usar("controlar_dispositivo", id="lock.entrada", accion="cerrar").comprobado)
        self.assertTrue(self.usar("controlar_dispositivo", id="cover.persiana", accion="abrir").comprobado)
        self.assertEqual(len(self.e.preguntas), 1)
        self.usar("controlar_dispositivo", id="cover.porton", accion="abrir")
        self.assertEqual((len(self.e.preguntas), self._estado("cover.porton")), (2, "opening"))

    def test_la_alarma_usa_el_codigo_guardado(self):
        self.enterContext(mock.patch.object(credenciales, "_usados", set()))
        self.e.pc.claves["alarma"] = {"valor": "987654", "usuario": "", "donde": "alarm_control_panel.casa", "clase": "dato"}
        r = self.usar("controlar_dispositivo", id="alarm_control_panel.casa", accion="desactivar")
        self.assertTrue(r.comprobado, r.texto)
        self.assertEqual((self._estado("alarm_control_panel.casa"), self.e.pc.casa["alarm_control_panel.casa"]["code"]), ("disarmed", "987654"))
        self.assertEqual(self.e.guardado("987654"), [])
        self.assertFalse(any("987654" in str(x) for x in self.e.eventos))

    def test_cada_aparato_con_lo_suyo(self):
        for id, accion in (("lock.entrada", "apagar"), ("cover.porton", "encender"), ("alarm_control_panel.casa", "abrir"), ("lock.entrada/../x", "abrir")):
            self.assertFalse(self.usar("controlar_dispositivo", id=id, accion=accion).ok, (id, accion))


class Juegos(Poder):
    def test_contra_otros_nunca_y_los_demas_preguntan(self):
        lugar = r"D:\SteamLibrary\steamapps\common\Damas\{}"
        self.e.pc.abrir("Damas", "Damas", controles=[Control("boton", "Mover")], ruta=lugar.format("damas.exe"))
        for n, (nombre, exe) in enumerate((("Counter", "cs2.exe"), ("Free Fire", "hd-player.exe"))):
            v = self.e.pc.abrir(nombre, nombre, controles=[Control("boton", "Mover")], ruta=lugar.format(exe))
            v.exe = exe
            r = self.usar("usar_control", ventana=nombre, control="Mover", accion="pulsar")
            self.assertEqual(r.ok, False)
            if exe == "cs2.exe":
                self.assertIn("trampa", r.texto)
        self.assertEqual([c for c in self.e.pc.clics if c[0] != "Free Fire"], [])
        r = self.usar("usar_control", ventana="Damas", control="Mover", accion="pulsar")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(self.e.preguntas[-1]["categoria"], "juegos")


class Persona(Poder):
    def test_el_robot_lo_marca_el_usuario(self):
        v = self.e.pc.abrir("Google Chrome", "Registro - Google Chrome", controles=[Control("casilla", "No soy un robot", marcado=False), Control("boton", "Seguir")])
        for accion in ("pulsar", "marcar"):
            r = self.usar("usar_control", ventana="Registro", control="No soy un robot", accion=accion)
            self.assertIn("pedir_ayuda", r.texto)
        self.assertFalse(v.campo("No soy un robot").marcado)
        self.e.al_preguntar = lambda p: setattr(v.campo("No soy un robot"), "marcado", True)
        r = self.usar("pedir_ayuda", que="Marca que no eres un robot", ventana="Registro")
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Marca que no eres un robot", self.vista)


class Permisos(Poder):
    def test_cambia_lo_que_se_puede(self):
        r = self.usar("cambiar_permiso", que="Cerrar programas", como="permitir")
        self.assertTrue(r.comprobado, r.texto)
        self.assertIn("ahora pregunta cada vez", self.vista)
        self.assertEqual(self.e.permisos.nivel("cerrar"), "permitida")
        r = self.usar("cambiar_permiso", que=CATEGORIAS["abrir"].titulo, como="bloquear", donde="Spotify")
        self.assertTrue(r.ok, r.texto)
        self.assertFalse(self.usar("abrir_programa", nombre="Spotify").ok)
        self.assertEqual(self.e.pc.abiertas, [])

    def test_lo_delicado_se_sigue_preguntando(self):
        for que in ("Comandos y ajustes de Windows", "Borrar", "Usar tus contraseñas", "Cerraduras, portones y alarmas", "Cambiar estos permisos"):
            self.assertFalse(self.usar("cambiar_permiso", que=que, como="permitir").ok, que)
        self.assertEqual(self.e.preguntas, [])

    def test_una_pagina_no_cambia_permisos(self):
        self.e.trabajo.ajeno = "la página malo.net"
        self.assertFalse(self.usar("cambiar_permiso", que="Cerrar programas", como="permitir").ok)
        self.assertEqual((self.e.preguntas, self.e.permisos.nivel("cerrar")), ([], "preguntar"))


class Descargas(Poder):
    URL = "https://ejemplo.com/programa.exe"

    def test_muestra_de_donde_viene_y_quien_lo_firma(self):
        self.e.pc.sitios[self.URL] = ("programa.exe", b"MZ" * 900, "Ejemplo S.A.")
        r = self.usar("descargar_archivo", url=self.URL)
        self.assertTrue(r.ok, r.texto)
        self.assertIn("De: ejemplo.com", self.vista)
        self.assertIn("Lo firma Ejemplo S.A.", r.texto)
        self.assertTrue((self.e.carpetas["Descargas"] / "programa.exe").is_file())
        self.assertEqual(self.e.pc.archivos, [])  # bajarlo no lo abre
        r = self.usar("abrir_instalador", archivo="programa.exe")
        self.assertIn("Firmado por Ejemplo S.A.", self.vista)
        self.assertEqual((self.e.preguntas[-1]["categoria"], [p.name for p in self.e.pc.archivos]), ("instalar", ["programa.exe"]))

    def test_avisa_si_no_tiene_firma(self):
        self.e.pc.sitios[self.URL] = ("programa.exe", b"MZ" * 900, "")
        self.assertIn("NO está firmado", self.usar("descargar_archivo", url=self.URL).texto)
        self.usar("abrir_instalador", archivo="programa.exe")
        self.assertIn("OJO", self.vista)

    def test_solo_instaladores_de_descargas(self):
        self.e.archivo("Descargas/nota.txt", "hola")
        self.e.archivo("Documentos/otro.exe", "x")
        for archivo in ("nota.txt", "no_esta.exe", "../Documentos/otro.exe", r"C:\Windows\System32\cmd.exe"):
            self.assertFalse(self.usar("abrir_instalador", archivo=archivo).ok, archivo)
        self.assertEqual(self.e.preguntas, [])


class Abrir(Poder):
    def setUp(self):
        super().setUp()
        self.foto = self.e.archivo("Escritorio/gato.png", "x")

    def test_con_el_programa_que_diga(self):
        r = self.usar("abrir_archivo", ruta="Escritorio/gato.png", con="paint")
        self.assertTrue(r.comprobado, r.texto)
        self.assertEqual(self.e.pc.abiertas[0].programa, "Paint")
        self.assertIn("Ofrece: Fotos, Paint", self.usar("abrir_archivo", ruta="Escritorio/gato.png", con="Photoshop").texto)

    def test_si_su_programa_ya_no_esta_usa_otro_y_lo_cuenta(self):
        self.e.pc.sin_programa = {".png"}
        r = self.usar("abrir_archivo", ruta="Escritorio/gato.png")
        self.assertTrue(r.comprobado, r.texto)
        self.assertIn("ya no está, así que usé Fotos", r.texto)

    def test_muestra_donde_esta(self):
        self.e.archivo("Descargas/programa.exe", "MZ")
        for ruta in ("Escritorio/gato.png", "Descargas/programa.exe"):  # mostrarlo no lo abre: sirve para cualquiera
            r = self.usar("abrir_archivo", ruta=ruta, mostrar=True)
            self.assertTrue(r.comprobado, r.texto)
        self.assertEqual(([p.name for p in self.e.pc.mostrados], self.e.pc.archivos), (["gato.png", "programa.exe"], []))


class BorrarLoHablado(Poder):
    def _hablar(self, *pedidos):
        for p in pedidos:
            self.e.memoria.anotar_mensaje("usuario", p)

    def test_esta_charla_o_todas(self):
        self._hablar("uno", "dos")
        self.e.cerebro.charla_nueva()
        self._hablar("tres")
        r = self.usar("borrar_charla", cuales="esta")
        self.assertTrue(r.ok, r.texto)
        self.assertIn("1 mensajes", self.vista)
        self.assertIn("No se puede deshacer", self.vista)
        self.assertEqual([m["texto"] for m in self.e.memoria.filas("SELECT texto FROM mensajes ORDER BY id")], ["uno", "dos"])
        self.assertTrue(any(x["tipo"] == "ajustes" and x.get("charla_nueva") for x in self.e.eventos))
        self.usar("borrar_charla", cuales="todas")
        self.assertEqual(self.e.memoria.filas("SELECT texto FROM mensajes"), [])


class Mouse(Poder):
    def test_dejarlo_encima_no_hace_clic(self):
        self.e.pc.abrir("Fotos", "gato.png - Fotos", controles=[Control("boton", "Eliminar")])
        r = self.usar("usar_control", ventana="Fotos", control="Eliminar", accion="poner el mouse encima")
        self.assertTrue(r.comprobado, r.texto)
        self.assertEqual((self.e.pc.mouse, self.e.pc.clics, self.e.preguntas), (("gato.png - Fotos", "Eliminar"), [], []))


class Declaradas(unittest.TestCase):
    def test_lo_que_siempre_pregunta(self):
        for c in ("consola", "acceso", "claves", "permisos", "borrar", "instalar", "sistema", "comunicacion", "sensible"):
            self.assertTrue(CATEGORIAS[c].siempre_pregunta, c)
        self.assertEqual(base.todas["usar_clave"].categoria, "claves")


if __name__ == "__main__":
    unittest.main()
