"""Le enseña a un modelo chico con ejemplos. Lo corre el Python del entrenador, aparte de ORION: python -I entrenar.py pedido.json

El modelo no se toca: se aprenden unas capas finas que se le suman (LoRA), y llama.cpp las carga junto con él. Cada tanto guarda por dónde
va, así se puede cortar en cualquier momento y seguir después. Cuenta cómo va con una línea de JSON por vez.

Cada ejemplo es una línea: {"mensajes": [...], "herramientas": [...], "respuesta": {...}, "aparte": true si no es para aprender sino para medir}.
"""

import json
import math
import os
import random
import struct
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "TRANSFORMERS_VERBOSITY": "error", "USE_HUB_KERNELS": "OFF", "HF_HUB_DISABLE_PROGRESS_BARS": "1", "PYTORCH_ALLOC_CONF": "expandable_segments:True"}

import torch
from torch import nn
from torch.nn import functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer

# Las capas que aprenden, y cómo se llaman en el archivo que lee llama.cpp.
CAPAS = {"self_attn.q_proj": "attn_q", "self_attn.k_proj": "attn_k", "self_attn.v_proj": "attn_v", "self_attn.o_proj": "attn_output",
         "mlp.gate_proj": "ffn_gate", "mlp.up_proj": "ffn_up", "mlp.down_proj": "ffn_down"}


def contar(**como):
    print(json.dumps(como, ensure_ascii=False), flush=True)


class Fina(nn.Module):
    """Una capa del modelo, quieta, más lo que se aprende."""

    def __init__(self, capa, rango, escala):
        super().__init__()
        self.capa, self.escala, lugar = capa, escala, {"device": capa.weight.device, "dtype": torch.float32}
        self.a = nn.Parameter(torch.empty(rango, capa.in_features, **lugar))
        self.b = nn.Parameter(torch.zeros(capa.out_features, rango, **lugar))
        nn.init.kaiming_uniform_(self.a, a=math.sqrt(5))

    def forward(self, x):
        return self.capa(x) + F.linear(F.linear(x, self.a.to(x.dtype)), self.b.to(x.dtype)) * self.escala


def poner_capas(modelo, rango, alfa):
    """{nombre para llama.cpp: capa}"""
    modelo.requires_grad_(False)
    finas = {}
    for n, bloque in enumerate(modelo.model.layers):
        for camino, corto in CAPAS.items():
            padre, _, hija = camino.partition(".")
            if capa := getattr(getattr(bloque, padre, None), hija, None):
                finas[f"blk.{n}.{corto}.weight"] = nueva = Fina(capa, rango, alfa / rango)
                setattr(getattr(bloque, padre), hija, nueva)
    return finas


def en_fichas(ejemplos, fichas, largo):
    """[(números, desde dónde contesta, si es para medir)]: se aprende lo que contesta, no lo que le preguntan."""
    listos = []
    for e in ejemplos:
        con = {"tools": e.get("herramientas") or None, "tokenize": False, "enable_thinking": False}
        antes = fichas.apply_chat_template(e["mensajes"], add_generation_prompt=True, **con)
        entero = fichas.apply_chat_template([*e["mensajes"], e["respuesta"]], **con)
        if not entero.startswith(antes):
            continue
        dado, dicho = (fichas(x, add_special_tokens=False)["input_ids"] for x in (antes, entero[len(antes):].rstrip("\n")))
        if dicho and len(dado) + len(dicho) <= largo:
            listos.append((dado + dicho, len(dado), bool(e.get("aparte"))))
    return listos


def error(modelo, ejemplo):
    """Cuánto se aleja de lo que tendría que haber contestado. Solo se calculan las palabras de la respuesta: las demás ocuparían toda la placa."""
    numeros, desde, _ = ejemplo
    ids = torch.tensor([numeros], device=modelo.device)
    visto = modelo.model(input_ids=ids, use_cache=False).last_hidden_state[0, desde - 1:-1]
    return F.cross_entropy(modelo.lm_head(visto).float(), ids[0, desde:])


@torch.no_grad()
def nota(modelo, ejemplos):
    return sum(error(modelo, e).item() for e in ejemplos) / max(1, len(ejemplos))


def escribir(destino, tipo, finas, alfa):
    """El archivo que carga llama.cpp con --lora."""
    def texto(x):
        return struct.pack("<Q", len(x.encode())) + x.encode()
    datos = [(k, 8, texto(v)) for k, v in (("general.type", "adapter"), ("general.architecture", tipo), ("adapter.type", "lora"))] + [("adapter.lora.alpha", 6, struct.pack("<f", alfa))]
    partes = [(f"{n}.lora_{x}", getattr(f, x).detach().float().cpu()) for n, f in finas.items() for x in "ab"]
    cabeza = b"GGUF" + struct.pack("<IQQ", 3, len(partes), len(datos)) + b"".join(texto(k) + struct.pack("<I", t) + v for k, t, v in datos)
    lugar = 0
    for n, t in partes:
        cabeza += texto(n) + struct.pack("<IQQIQ", 2, t.shape[1], t.shape[0], 0, lugar)
        lugar += -(-t.numel() * 4 // 32) * 32
    nuevo = destino.with_suffix(".parcial")
    with open(nuevo, "wb") as f:
        f.write(cabeza.ljust(-(-len(cabeza) // 32) * 32, b"\0"))
        for _, t in partes:
            crudo = t.contiguous().numpy().tobytes()
            f.write(crudo.ljust(-(-len(crudo) // 32) * 32, b"\0"))
    os.replace(nuevo, destino)


def leer(archivo):
    """Las capas de una versión anterior, tal como las dejó escribir()."""
    crudo, i = Path(archivo).read_bytes(), 24
    partes, datos = struct.unpack_from("<QQ", crudo, 8)

    def tomar(forma):
        nonlocal i
        valor = struct.unpack_from(forma, crudo, i)
        i += struct.calcsize(forma)
        return valor

    def texto():
        nonlocal i
        largo, = tomar("<Q")
        i += largo
        return crudo[i - largo:i].decode()
    for _ in range(datos):
        texto()
        texto() if tomar("<I")[0] == 8 else tomar("<f")
    lista = []
    for _ in range(partes):
        nombre, _, ancho, alto, _, lugar = texto(), *tomar("<IQQIQ")
        lista.append((nombre, alto, ancho, lugar))
    base = -(-i // 32) * 32
    return {n: torch.frombuffer(bytearray(crudo[base + lugar:base + lugar + alto * ancho * 4]), dtype=torch.float32).reshape(alto, ancho) for n, alto, ancho, lugar in lista}


@torch.no_grad()
def nota_de(archivo, modelo, finas, ejemplos):
    """Cómo contesta la versión anterior lo mismo que se le va a preguntar a la nueva. Las capas quedan como estaban."""
    suyas, antes = leer(archivo), {n: (f.a.clone(), f.b.clone()) for n, f in finas.items()}
    try:
        for n, f in finas.items():
            f.a.copy_(suyas[f"{n}.lora_a"])
            f.b.copy_(suyas[f"{n}.lora_b"])
        return nota(modelo, ejemplos)
    finally:
        for n, f in finas.items():
            f.a.copy_(antes[n][0])
            f.b.copy_(antes[n][1])


def main(pedido):
    p = json.loads(Path(pedido).read_text("utf-8"))
    carpeta, placa = Path(p["carpeta"]), p["placa"] and torch.cuda.is_available()
    torch.set_num_threads(p["hilos"])
    torch.manual_seed(7)
    contar(paso="Abriendo el modelo", donde=torch.cuda.get_device_name(0) if placa else "procesador")
    fichas = AutoTokenizer.from_pretrained(p["base"])
    modelo = AutoModelForCausalLM.from_pretrained(p["base"], dtype=torch.bfloat16, attn_implementation="sdpa").to("cuda" if placa else "cpu")
    finas = poner_capas(modelo, p["rango"], p["alfa"])
    pesos = [x for f in finas.values() for x in (f.a, f.b)]
    modelo.gradient_checkpointing_enable({"use_reentrant": False})
    modelo.train()

    todos = en_fichas([json.loads(x) for x in Path(p["ejemplos"]).read_text("utf-8").split("\n") if x.strip()], fichas, p["largo"])
    random.Random(7).shuffle(todos)
    aparte, practica = [x for x in todos if x[2]], [x for x in todos if not x[2]]  # los de aparte dicen si aprendió, o si solo se los sabe de memoria
    if len(practica) < p["pocos"]:
        contar(error=f"quedaron {len(practica)} ejemplos que se puedan usar, y hacen falta {p['pocos']}")
        return 2
    junto, tandas = p["junto"], p["vueltas"] * (len(practica) // p["junto"] or 1)
    maestro = torch.optim.AdamW(pesos, lr=p["ritmo"], weight_decay=0.01)
    ritmo = torch.optim.lr_scheduler.LambdaLR(maestro, lambda n: min((n + 1) / min(10, tandas), 0.1 + 0.45 * (1 + math.cos(math.pi * n / tandas))))
    guardado, van, mejor, notas = carpeta / "va.pt", 0, None, None
    if guardado.is_file():
        try:
            g = torch.load(guardado, map_location=modelo.device, weights_only=True)
            if g["de"] == [tandas, len(practica), len(pesos)]:
                for x, y in zip(pesos, g["pesos"]):
                    x.data.copy_(y)
                maestro.load_state_dict(g["maestro"])
                ritmo.load_state_dict(g["ritmo"])
                van, mejor, notas = g["van"], g["mejor"], g["notas"]
        except (OSError, RuntimeError, KeyError, ValueError):
            guardado.unlink(missing_ok=True)
    if notas is None:
        contar(paso="Midiendo cómo contesta ahora")
        notas = {"antes": nota(modelo, aparte)} | ({"anterior": nota_de(p["anterior"], modelo, finas, aparte)} if p.get("anterior") else {})
    contar(paso="Aprendiendo", van=van, de=tandas, ejemplos=len(practica), aparte=len(aparte), largo=max(len(x) for x, *_ in todos), **{c: round(v, 4) for c, v in notas.items()})

    ultimo, cada = time.monotonic(), max(1, tandas // p["vueltas"])
    while van < tandas:
        vuelta, n = divmod(van, cada)
        orden = random.Random(100 + vuelta).sample(range(len(practica)), len(practica))
        t0, suma = time.monotonic(), 0.0
        for i in orden[n * junto:(n + 1) * junto]:
            e = error(modelo, practica[i]) / junto
            e.backward()
            suma += e.item()
        nn.utils.clip_grad_norm_(pesos, 1.0)
        maestro.step()
        ritmo.step()
        maestro.zero_grad(set_to_none=True)
        van += 1
        contar(van=van, de=tandas, error=round(suma, 4), segundos=round(time.monotonic() - t0, 2), placa=round(torch.cuda.max_memory_reserved() / 2**30, 2) if placa else 0)
        if van % cada == 0 and aparte:  # de todas las vueltas queda la que mejor contesta lo que no vio
            ahora = nota(modelo, aparte)
            contar(vuelta=van // cada, aparte=round(ahora, 4))
            if mejor is None or ahora < mejor:
                mejor = ahora
                escribir(carpeta / "aprendido.gguf", p["tipo"], finas, p["alfa"])
        if time.monotonic() - ultimo > 60 or van == tandas:
            parcial = guardado.with_suffix(".parcial")
            torch.save({"de": [tandas, len(practica), len(pesos)], "pesos": [x.data for x in pesos], "maestro": maestro.state_dict(), "ritmo": ritmo.state_dict(),
                        "van": van, "mejor": mejor, "notas": notas}, parcial)
            os.replace(parcial, guardado)
            ultimo = time.monotonic()
    if mejor is None:
        escribir(carpeta / "aprendido.gguf", p["tipo"], finas, p["alfa"])
    contar(listo=True, ejemplos=len(practica), aparte=len(aparte), despues=round(mejor or 0, 4), **{c: round(v, 4) for c, v in notas.items()})
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main(sys.argv[1]))
    except torch.cuda.OutOfMemoryError:
        contar(error="no alcanzó la memoria de la placa")
        sys.exit(3)
