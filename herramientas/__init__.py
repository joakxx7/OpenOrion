"""Lo que ORION puede hacer, repartido en especialistas. Cada módulo registra sus herramientas al cargarse."""

from herramientas import base

# id: (título, qué hace, sus módulos). El usuario puede apagar los que no use: el modelo ni se entera de que existen.
ESPECIALISTAS = {
    "orion": ("ORION", "Programarse herramientas nuevas, cambiar su propio código, mejorarse, crear IA propias, instalarse modelos, guardar lo que aprende donde digas, contarte dónde está, mudarse, cerrarse, pedirte ayuda, "
              "usar tus contraseñas guardadas, cambiar sus permisos y borrar charlas", ("claves", "propias", "autocodigo", "yo", "modelos", "ias")),
    "sumar": ("Skills y conectores", "Seguir guías de otros para hacer mejor algo, y usar los servicios que conectes: Notion, GitHub, Canva y muchos más", ("skills", "conectores")),
    "creacion": ("Crear de todo", "Escribir un programa, correrlo encerrado y quedarse con lo que hizo: presentaciones, PDF, planillas, imágenes, juegos", ("creacion",)),
    "administracion": ("Administración de Windows", "Consola, Registro, antivirus y controladores. Lo que cambia algo espera tu clic", ("administracion",)),
    "organizacion": ("Organización personal", "Tareas, recordatorios, notas, memoria, misiones y rutinas", ("agenda", "misiones", "bienestar")),
    "windows": ("Windows y diagnóstico", "Programas, ventanas, descargas, ajustes de Windows, y qué le pasa a la PC", ("programas", "mantenimiento", "descargas", "control")),
    "gaming": ("Gaming y optimización", "Modo gaming, sonido, energía y estado del equipo", ("sistema",)),
    "investigacion": ("Investigación", "Buscar en internet y GitHub, leer páginas, ver videos y estudiar temas", ("internet", "github")),
    "archivos": ("Archivos", "Buscar, leer, crear, ordenar y convertir tus archivos, y resumir o traducir documentos", ("archivos", "conversion")),
    "programacion": ("Programación y proyectos", "Código, comandos y copias de cada proyecto", ("proyectos",)),
    "vision": ("Visión", "Mirar la pantalla y las imágenes", ("pantalla",)),
    "multimedia": ("Diseño y multimedia", "Crear imágenes y videos, gráficos, diagramas, buscar imágenes por lo que se ve, miniaturas y recortes", ("multimedia", "graficos", "creador")),
    "casa": ("Casa inteligente", "Luces, enchufes, cerraduras, portones y alarma de Home Assistant", ("casa",))}

# Cómo se llama cada una en los paneles y en el editor. Mientras la hace se dice con sus datos: «Abriendo Spotify».
TITULOS = {
    "buscar_github": "Buscar repositorios de GitHub", "version_github": "Consultar versiones de GitHub",
    "descargar_github": "Descargar de GitHub con huella", "controlar_spotify": "Controlar Spotify",
    "crear_imagen": "Crear una imagen", "editar_imagen": "Cambiar lo que se ve en una imagen", "crear_video": "Crear un video corto",
    "abrir_programa": "Abrir un programa", "ver_abiertos": "Ver qué hay abierto", "acomodar_ventana": "Acomodar una ventana",
    "cerrar_programa": "Cerrar un programa", "ver_controles": "Ver los botones y campos de una ventana", "usar_control": "Usar un botón o un campo",
    "leer_ventana": "Leer lo que dice una ventana", "presionar_teclas": "Presionar un atajo de teclado", "escribir_texto": "Escribir donde está el cursor",
    "buscar_instalable": "Buscar un programa para instalar", "instalar_programa": "Instalar un programa", "diagnosticar_pc": "Revisar la salud de la PC",
    "medir_rendimiento": "Medir el rendimiento", "ver_espacio": "Ver qué ocupa lugar",
    "buscar_archivos": "Buscar archivos", "ver_carpeta": "Ver una carpeta", "leer_archivo": "Leer un archivo", "abrir_archivo": "Abrir un archivo o una carpeta",
    "crear_word": "Crear un documento de Word", "crear_archivo": "Crear un archivo", "crear_carpeta": "Crear una carpeta", "cambiar_archivo": "Cambiar un archivo",
    "organizar_archivos": "Mover o copiar archivos", "ordenar_carpeta": "Ordenar una carpeta", "borrar_archivos": "Mandar archivos a la Papelera",
    "ver_proyecto": "Ver un proyecto", "cambiar_proyecto": "Actualizar los datos de un proyecto", "buscar_codigo": "Buscar en el código",
    "leer_codigo": "Leer código", "consultar_guia": "Repasar cómo se hace", "editar_codigo": "Cambiar código", "probar_pagina": "Probar una página", "ejecutar_comando": "Ejecutar un comando de un proyecto",
    "detener_comando": "Detener un comando", "respaldar_proyecto": "Hacer una copia de un proyecto",
    "agregar_tarea": "Anotar una tarea", "guardar_nota": "Guardar una nota", "crear_recordatorio": "Crear un recordatorio",
    "programar_tarea": "Programar algo para después", "ver_guardado": "Ver la agenda y lo guardado", "quitar_guardado": "Marcar como hecho o quitar de la agenda",
    "recordar_dato": "Recordar un dato", "buscar_recuerdos": "Buscar en la memoria", "corregir_recuerdo": "Corregir un recuerdo",
    "deshacer_ultimo": "Deshacer lo último", "crear_mision": "Encargarse de una misión", "avisar_cuando": "Avisar cuando pase algo",
    "estudiar": "Estudiar un tema", "ver_misiones": "Ver las misiones", "controlar_mision": "Pausar, seguir o cancelar una misión",
    "crear_rutina": "Crear una rutina", "ejecutar_rutina": "Lanzar una rutina",
    "ver_dispositivos": "Ver los dispositivos de la casa", "controlar_dispositivo": "Controlar algo de la casa",
    "abrir_web": "Abrir una página web", "controlar_youtube": "Manejar un video de YouTube", "abrir_resultado": "Abrir un resultado de la lista", "buscar_internet": "Buscar en internet", "leer_pagina": "Leer una página", "ver_video": "Ver un video",
    "investigar": "Investigar algo", "clima": "Consultar el clima", "preparar_imagenes": "Recortar y convertir imágenes",
    "mirar_pantalla": "Mirar la pantalla", "mirar_imagen": "Mirar una imagen", "clic_en_pantalla": "Hacer clic en la pantalla",
    "arrastrar_en_pantalla": "Arrastrar con el mouse", "mover_rueda": "Girar la rueda del mouse", "descomprimir_archivo": "Descomprimir un archivo", "cambiar_autonomia": "Cambiar cuánto hace solo",
    "ver_equipo": "Ver el estado de la PC", "modo_gaming": "Cambiar el modo gaming", "poner_volumen": "Poner el volumen",
    "control_multimedia": "Controlar la música", "energia": "Bloquear, suspender o apagar", "calcular": "Hacer una cuenta",
    "consola": "Correr un comando de Windows", "ver_registro": "Mirar el Registro", "cambiar_registro": "Cambiar el Registro", "antivirus": "Usar el antivirus de Windows",
    "controladores": "Ver o actualizar controladores", "usar_clave": "Escribir una contraseña guardada", "pedir_ayuda": "Pedirte algo que solo puedes hacer tú",
    "descargar_archivo": "Descargar un archivo", "abrir_instalador": "Abrir un instalador descargado", "cambiar_permiso": "Cambiar un permiso",
    "borrar_charla": "Borrar lo que hablaron", "crear_herramienta": "Programar una herramienta nueva", "mejorarse": "Buscar y probar mejoras suyas", "aprobar_herramienta": "Agregar una herramienta que programó",
    "mi_codigo": "Cambiar su propio código", "cambiar_mi_codigo": "Usar un cambio de su código",
    "ver_orion": "Contarte sobre sí mismo", "cerrar_orion": "Cerrarse o reiniciarse", "cambiar_voz": "Cambiar de voz", "mover_orion": "Mudarse de carpeta o de disco", "reproducir": "Poner una canción o un video",
    "convertir_archivos": "Pasar archivos a otro formato", "procesar_documento": "Resumir, traducir o explicar un documento", "hacer_grafico": "Dibujar un gráfico",
    "hacer_diagrama": "Dibujar un diagrama", "buscar_imagenes": "Buscar imágenes por lo que se ve",
    "planear_proyecto": "Armar un proyecto con plazos", "ver_tiempo_de_pantalla": "Ver tu tiempo de pantalla", "ejercicio_de_pausa": "Guiar una pausa",
    "ver_modelos": "Ver sus modelos de IA", "buscar_modelos": "Buscar modelos de IA", "instalar_modelo": "Instalar un modelo de IA", "usar_modelo": "Cambiar de modelo de IA",
    "quitar_modelo": "Quitar un modelo de IA", "crear_ia": "Crear una IA propia", "preguntar_a_ia": "Preguntarle a una IA propia", "ensenar_a_ia": "Enseñarle a una IA propia",
    "manejar_ia": "Mejorar, mudar o borrar una IA propia", "guardar_aprendido": "Guardar en una carpeta lo que aprendió",
    "ver_windows": "Ver los ajustes de Windows y lo instalado", "cambiar_windows": "Cambiar un ajuste de Windows", "terminar_proceso": "Cerrar un programa a la fuerza",
    "desinstalar_programa": "Desinstalar un programa", "liberar_espacio": "Liberar espacio en el disco", "actualizar_windows": "Actualizar Windows",
    "usar_skill": "Leer cómo se hace algo en una skill", "buscar_skills": "Buscar skills", "instalar_skill": "Sumar una skill", "crear_skill": "Escribir una skill", "quitar_skill": "Quitar una skill",
    "buscar_conectores": "Buscar conectores", "conectar_servicio": "Conectarse con un servicio", "desconectar_servicio": "Quitar un conector",
    "correr_programa": "Escribir y correr un programa", "preparar_programas": "Preparar con qué correr programas",
    "portapapeles": "Leer o copiar al portapapeles", "guardar_captura": "Guardar una captura de pantalla"}


def titulo(herramienta):
    """Su nombre, sin los datos de una vez en particular. Las de una extensión lo sacan de lo que declara."""
    return TITULOS.get(herramienta.nombre) or base.en_infinitivo(herramienta.accion({}))


def de_quien(herramienta):
    """El especialista de esa herramienta. None si es de una extensión."""
    modulo = herramienta.funcion.__module__.rpartition(".")[2]
    return next((id for id, (_, _, modulos) in ESPECIALISTAS.items() if modulo in modulos), None)


def cargar():
    from herramientas import (  # noqa: F401
        administracion, agenda, archivos, autocodigo, bienestar, casa, claves, conectores, control, conversion, creacion, creador, descargas, graficos, ias, internet, mantenimiento, misiones, modelos, multimedia, pantalla, programas, propias, proyectos,
        github, sistema, skills, yo)
