"""Otras IA, además de las de Ollama y Claude: las de internet, con la clave del usuario, y las que sirve otro programa de esta PC (LM Studio, Jan…).

Casi todas hablan el mismo idioma que OpenAI (/v1/chat/completions), así que un solo motor sirve para todas, también para una que no esté en la lista.
La clave se guarda en claves.env, nunca en la configuración ni en la charla, y el modelo no la ve.
"""

import re

# id: cómo se muestra, la dirección, el nombre de la clave en claves.env y dónde se saca. El modelo es para empezar: al conectar se elige de los que esa IA ofrece ese día.
CONOCIDAS = {
    "openai": {"nombre": "ChatGPT (OpenAI)", "url": "https://api.openai.com/v1", "clave": "OPENAI_API_KEY",
               "modelo": "gpt-6-luna", "sacar": "platform.openai.com/api-keys"},
    "google": {"nombre": "Gemini (Google)", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "clave": "GEMINI_API_KEY",
               "modelo": "gemini-3.8-flash", "sacar": "aistudio.google.com/apikey"},
    "deepseek": {"nombre": "DeepSeek", "url": "https://api.deepseek.com", "clave": "DEEPSEEK_API_KEY",
                 "modelo": "deepseek-chat", "sacar": "platform.deepseek.com/api_keys"},
    "groq": {"nombre": "Groq (rápido y gratis)", "url": "https://api.groq.com/openai/v1", "clave": "GROQ_API_KEY",
             "modelo": "openai/gpt-oss-120b", "sacar": "console.groq.com/keys"},
    "mistral": {"nombre": "Mistral", "url": "https://api.mistral.ai/v1", "clave": "MISTRAL_API_KEY",
                "modelo": "mistral-small-latest", "sacar": "console.mistral.ai/api-keys"},
    "openrouter": {"nombre": "OpenRouter (muchos modelos)", "url": "https://openrouter.ai/api/v1", "clave": "OPENROUTER_API_KEY",
                   "modelo": "thinkingmachines/inkling-2-mini", "sacar": "openrouter.ai/keys"},
    "xai": {"nombre": "Grok (xAI)", "url": "https://api.x.ai/v1", "clave": "XAI_API_KEY",
            "modelo": "grok-4.7", "sacar": "console.x.ai"},
    "together": {"nombre": "Together", "url": "https://api.together.xyz/v1", "clave": "TOGETHER_API_KEY",
                 "modelo": "openai/gpt-oss-120b", "sacar": "api.together.ai/settings/api-keys"},
    "kimi": {"nombre": "Kimi (Moonshot)", "url": "https://api.moonshot.ai/v1", "clave": "MOONSHOT_API_KEY",
             "modelo": "kimi-k3", "sacar": "platform.moonshot.ai"},
    "qwen": {"nombre": "Qwen (Alibaba)", "url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "clave": "DASHSCOPE_API_KEY",
             "modelo": "qwen3.8-flash", "sacar": "modelstudio.console.alibabacloud.com"},
    "glm": {"nombre": "GLM (Z.ai)", "url": "https://api.z.ai/api/paas/v4", "clave": "ZAI_API_KEY",
            "modelo": "glm-5.3-flash", "sacar": "z.ai/manage-apikey/apikey-list"},
    "minimax": {"nombre": "MiniMax", "url": "https://api.minimax.io/v1", "clave": "MINIMAX_API_KEY",
                "modelo": "MiniMax-M3", "sacar": "platform.minimax.io"},
    "cerebras": {"nombre": "Cerebras", "url": "https://api.cerebras.ai/v1", "clave": "CEREBRAS_API_KEY",
                 "modelo": "gpt-oss-120b", "sacar": "cloud.cerebras.ai"},
    "nvidia": {"nombre": "NVIDIA NIM", "url": "https://integrate.api.nvidia.com/v1", "clave": "NVIDIA_API_KEY",
               "modelo": "thinkingmachines/inkling-2-mini", "sacar": "build.nvidia.com"},
    "huggingface": {"nombre": "Hugging Face (muchos modelos)", "url": "https://router.huggingface.co/v1", "clave": "HF_TOKEN",
                    "modelo": "thinkingmachines/Inkling-2-Mini", "sacar": "huggingface.co/settings/tokens"},
    "fireworks": {"nombre": "Fireworks", "url": "https://api.fireworks.ai/inference/v1", "clave": "FIREWORKS_API_KEY",
                  "modelo": "accounts/fireworks/models/gpt-oss-120b", "sacar": "app.fireworks.ai"},
    "cohere": {"nombre": "Cohere", "url": "https://api.cohere.ai/compatibility/v1", "clave": "COHERE_API_KEY",
               "modelo": "command-a-03-2025", "sacar": "dashboard.cohere.com/api-keys"},
    "sambanova": {"nombre": "SambaNova", "url": "https://api.sambanova.ai/v1", "clave": "SAMBANOVA_API_KEY",
                  "modelo": "gpt-oss-120b", "sacar": "cloud.sambanova.ai"},
    "ollama_nube": {"nombre": "Ollama Cloud", "url": "https://ollama.com/v1", "clave": "OLLAMA_API_KEY",
                    "modelo": "gpt-oss:120b", "sacar": "ollama.com/settings/keys"},
    "lmstudio": {"nombre": "LM Studio (en esta PC)", "url": "http://127.0.0.1:1234/v1", "clave": "LMSTUDIO_API_KEY", "modelo": "", "sacar": ""},
    "jan": {"nombre": "Jan (en esta PC)", "url": "http://127.0.0.1:1337/v1", "clave": "JAN_API_KEY", "modelo": "", "sacar": ""},
}


def en_esta_pc(url):
    """Si la sirve un programa de esta PC: no hace falta clave ni internet."""
    return bool(re.match(r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?:[:/]|$)", url))


def clave_de(id):
    """Cómo se llama su clave en claves.env. Las que suma el usuario llevan «NUBE_» adelante: así una dirección cualquiera nunca recibe la clave de otro servicio."""
    return CONOCIDAS[id]["clave"] if id in CONOCIDAS else f"NUBE_{re.sub(r'[^A-Z0-9]+', '_', id.upper())}_API_KEY"


def ficha(entrada):
    """De lo guardado en ajustes, {id, nombre, url, clave, modelo}. Una conocida solo trae su id y a veces el modelo; una a medida, todo."""
    if not isinstance(entrada, dict) or not entrada.get("id"):
        raise ValueError("esa nube está mal escrita")
    base = CONOCIDAS.get(entrada["id"], {})
    datos = {"id": entrada["id"], "nombre": entrada.get("nombre") or base.get("nombre") or entrada["id"],
             "url": (entrada.get("url") or base.get("url") or "").rstrip("/"),
             "clave": entrada.get("clave") or clave_de(entrada["id"]),
             "modelo": entrada.get("modelo") or base.get("modelo") or ""}
    if not (datos["url"].startswith("https://") or en_esta_pc(datos["url"])):
        raise ValueError("una nube necesita una dirección que empiece con https://, o que sea de esta PC (http://localhost)")
    if not datos["modelo"]:
        raise ValueError("falta decir qué modelo de esa nube usar")
    return datos


def direccion(url):
    """La dirección como la necesita ORION, aunque la hayan copiado entera."""
    url = re.sub(r"/(?:chat/completions|models)/?$", "", str(url).strip().rstrip("/"))
    return url if "://" in url or not url else ("http://" if re.match(r"(?:127\.0\.0\.1|localhost)\b", url) else "https://") + url


# Lo que devuelve /models pero no sirve para charlar (imágenes, voz, embeddings, etc.).
_NO_CHARLA = ("embed", "tts", "whisper", "image", "imagen", "dall-e", "dalle", "moderation", "rerank",
              "transcrib", "audio", "realtime", "guard", "ocr", "aqa", "veo", "speech", "edit", "-search", "lyria", "banana", "sora", "nvclip", "retriever", "safety")


def modelos_de(respuesta):
    """De lo que contesta {url}/models (estilo OpenAI), los nombres de modelos de chat: sin el 'models/' de Google y sin los que no son para charlar."""
    crudos = respuesta if isinstance(respuesta, list) else (respuesta.get("data") or respuesta.get("models")) if isinstance(respuesta, dict) else None
    todos = [str(m.get("id") or m.get("name") or "").removeprefix("models/") for m in crudos or [] if isinstance(m, dict)]
    todos = [x for x in todos if x]
    buenos = [x for x in todos if not any(p in x.lower() for p in _NO_CHARLA)]
    return sorted(set(buenos or todos))  # si el filtro deja todo afuera, mejor mostrar todo que nada


_BARATOS = {"flash", "mini", "lite", "small", "fast", "nano", "haiku", "turbo", "luna", "air", "lightning", "instant"}


def sugerido(modelos, preferido=""):
    """Con cuál empezar: el de siempre si sigue estando; si no, el más nuevo de los económicos. El usuario lo cambia cuando quiere."""
    if preferido in modelos:
        return preferido

    def vale(m):
        partes = re.split(r"[-_/.: ]+", m.lower())
        version = re.search(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)(?![\d.]|b\b)", m)
        return bool(_BARATOS & set(partes)), not {"preview", "exp", "beta", "free", "experimental"} & set(partes), float(version[1]) if version else 0, -len(m)
    return max(modelos, key=vale, default="")


def validar(nubes):
    """Las entradas de ajustes['nubes'], ya comprobadas. Las mal escritas se saltean."""
    vistas, buenas = set(), []
    for x in nubes if isinstance(nubes, list) else []:
        try:
            f = ficha(x)
        except ValueError:
            continue
        if f["id"] not in vistas:
            vistas.add(f["id"])
            buenas.append(f)
    return buenas
