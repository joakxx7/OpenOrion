"""Sumar y quitar conectores. Lo que cada uno sabe hacer aparece como herramientas suyas."""

import re

import conectores
from herramientas import capacidades
from herramientas.base import MalPedido, Resultado, herramienta, servicios, texto, trabajo
from herramientas.creacion import preparar
from herramientas.internet import _a_donde
from memoria import normal


def _en_linea(f):
    entra = {"cuenta": "se entra con la cuenta", "llave": "pide una llave, que se carga en Habilidades, Conectores", "nada": "no pide cuenta"}.get(f.get("entra"), "")
    pide = f"pide {', '.join(p['nombre'] for p in f['pide'])}, que se cargan en Habilidades, Conectores" if f.get("pide") else entra
    return f"- {f['titulo']}: {f['que'] or 'sin descripción'} ({', '.join(x for x in ('conocido' if f.get('conocido') else f'de {f.get('autor') or 'desconocido'}', 'por internet' if f.get('url') else 'corre en esta PC', pide) if x)})"


@herramienta("Buscando conectores de «{que}»", "Busca conectores (MCP): conexiones con servicios y programas como Notion, GitHub, Canva, Todoist, Jira o Figma, para leer y cambiar cosas ahí. Después súmalo con conectar_servicio.",
             lambda que: _a_donde(consulta=que), lee=True, vista=lambda que: [f"Búsqueda: {que}"], que=texto("El servicio o el programa, con una o dos palabras", largo=80))
def buscar_conectores(que):
    hay = conectores.buscar(que, trabajo())
    if not hay:
        return "No encontré ninguno. Si el servicio publica la dirección de su conector MCP, pásala a conectar_servicio"
    trabajo().datos.setdefault("conectores", {}).update({normal(f["titulo"]): f for f in reversed(hay)})
    return Resultado("\n".join(map(_en_linea, hay)) + "\nLos conocidos son los oficiales de cada servicio. Los demás los publica cualquiera: solo si el usuario confía en quien lo hace", ajeno="internet", publico=True)


def _ficha(cual):
    """El conector que nombró: uno que se acaba de encontrar, uno conocido, o una dirección."""
    dicho = normal(cual).strip(" .«»\"'")
    if re.match(r"https?://", cual.strip()):
        return next((x for x in conectores.conocidos() if x["url"].rstrip("/") == cual.strip().rstrip("/")), None) or conectores.leer_configuracion(cual)[0]
    hallados = trabajo().datos.get("conectores", {})
    por_nombre = {normal(x["titulo"]): x for x in conectores.conocidos()} | hallados
    f = por_nombre.get(dicho) or next((x for n, x in por_nombre.items() if re.search(rf"\b{re.escape(n)}\b", dicho)), None)
    if not f:
        raise MalPedido(f"no sé cuál es {cual}: búscalo antes con buscar_conectores, o pasa su dirección https")
    return f


@herramienta(lambda cual: f"Conectándome con {cual}", "Suma un conector, para usar ese servicio desde ahora. Si pide cuenta, se abre su página y el usuario entra ahí.", "sumar",
             vista=lambda cual: conectores.vista(_ficha(cual)), cual=texto("El nombre, como lo dio buscar_conectores, o su dirección", largo=500))
def conectar_servicio(cual):
    t, ficha = trabajo(), _ficha(cual)
    if ficha.get("entra") == "llave" and not servicios.conectores.nombrado(ficha["titulo"]):
        raise ValueError(f"{ficha['titulo']} pide una llave que creas en {ficha['donde']} y se carga en Habilidades, Conectores: esos datos no pasan por la charla")
    if con := conectores.necesita(conectores.revisar(ficha)):
        preparar(con)
    try:
        id, f = servicios.conectores.sumar(ficha, t)
    except conectores.FaltaEntrar as e:
        donde = f". Se crea en {ficha['donde']}" if ficha.get("donde") else ""
        raise ValueError(f"{ficha['titulo']} {e}{donde}") from None
    except (RuntimeError, OSError) as e:
        raise RuntimeError(f"no pude conectarme con {ficha['titulo']}: {e}") from None
    suyas = [h.nombre for h in capacidades.de_grupos([f"conector_{id}"])]
    t.datos.setdefault("sumar_grupos", []).append(f"conector_{id}")
    return Resultado(f"Conectado con {f['titulo']}. Ahora tienes: {', '.join(suyas[:40]) or 'nada que se pueda usar'}. Se ve en Habilidades, Conectores", bool(suyas), dicho=f"Listo, ya estoy conectado con {f['titulo']}.")


def _cual(dicho):
    id = servicios.conectores.nombrado(dicho)
    if not id:
        raise ValueError(f"no hay ningún conector que se llame {dicho}. Hay: {', '.join(f['titulo'] for f in servicios.conectores._guardado().values()) or 'ninguno'}")
    return id


@herramienta("Quitando el conector {cual}", "Quita un conector, y olvida su llave.", "borrar", requiere=lambda: bool(servicios.conectores._guardado()),
             vista=lambda cual: [f"Conector: {servicios.conectores._una(_cual(cual))['titulo']}", "Olvido su llave. Lo que haya en ese servicio no se toca"], cual=texto("Cuál", largo=80))
def desconectar_servicio(cual):
    id = _cual(cual)
    titulo = servicios.conectores._una(id)["titulo"]
    servicios.conectores.borrar(id)
    return Resultado(f"Quité el conector {titulo}", id not in servicios.conectores._guardado())
