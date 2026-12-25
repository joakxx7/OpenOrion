// Los lenguajes que se reconocen en un bloque de código: cómo se llaman, con qué extensión se guardan y de qué color va cada parte.
// Es liviano a propósito: no entiende el código, solo separa comentarios, textos, números y palabras del lenguaje.

const TOPE = 120_000;  // con más letras que estas no se pinta: tardaría más de lo que ayuda

// id: [cómo se lee, extensión, familia, otros nombres]
const LENGUAJES = {
  python: ["Python", "py", "py", "py python3 pyw"], javascript: ["JavaScript", "js", "c", "js mjs cjs node"], typescript: ["TypeScript", "ts", "c", "ts"], jsx: ["React", "jsx", "c", ""], tsx: ["React", "tsx", "c", ""],
  html: ["HTML", "html", "html", "htm xhtml"], css: ["CSS", "css", "css", "scss less sass"], json: ["JSON", "json", "json", "jsonc json5"], java: ["Java", "java", "c", ""], c: ["C", "c", "c", "h"],
  cpp: ["C++", "cpp", "c", "c++ cc hpp cxx"], csharp: ["C#", "cs", "c", "cs c#"], go: ["Go", "go", "c", "golang"], rust: ["Rust", "rs", "c", "rs"], kotlin: ["Kotlin", "kt", "c", "kt kts"],
  swift: ["Swift", "swift", "c", ""], dart: ["Dart", "dart", "c", ""], php: ["PHP", "php", "php", ""], ruby: ["Ruby", "rb", "rb", "rb"], lua: ["Lua", "lua", "lua", "luau"], gdscript: ["GDScript", "gd", "py", "gd"],
  arduino: ["Arduino", "ino", "c", "ino"], sql: ["SQL", "sql", "sql", "sqlite mysql postgres postgresql"], bash: ["Bash", "sh", "sh", "sh shell zsh console"], powershell: ["PowerShell", "ps1", "ps", "ps1 pwsh"],
  bat: ["Batch", "bat", "bat", "cmd batch dos"], yaml: ["YAML", "yaml", "ini", "yml"], toml: ["TOML", "toml", "ini", ""], ini: ["Configuración", "ini", "ini", "cfg conf properties editorconfig"], xml: ["XML", "xml", "html", "csproj xaml plist"],
  svg: ["SVG", "svg", "html", ""], vue: ["Vue", "vue", "html", "svelte"], markdown: ["Markdown", "md", "", "md"], csv: ["Planilla CSV", "csv", "", "tsv"], diff: ["Cambios", "txt", "diff", "patch"],
  r: ["R", "r", "sh", ""], text: ["Texto", "txt", "", "txt plain plaintext texto log"]};
const POR_NOMBRE = new Map(Object.entries(LENGUAJES).flatMap(([id, x]) => [id, ...x[3].split(" ").filter(Boolean)].map(n => [n, id])));

/** De «py», «python» o «gastos.py» a {id, nombre, extension, familia}. */
export function lenguaje(dicho) {
  const limpio = (dicho || "").toLowerCase().trim(), id = POR_NOMBRE.get(limpio) || POR_NOMBRE.get(limpio.split(".").pop()) || "";
  const [nombre, extension, familia] = LENGUAJES[id] || [dicho && !dicho.includes(".") ? dicho.charAt(0).toUpperCase() + dicho.slice(1) : "Código", "txt", ""];
  return {id, nombre, extension, familia};
}

// ---------- Las palabras de cada familia ----------

const juego = t => new Set(t.split(" "));
const FIJAS = juego("true false null undefined None True False nil self this super NaN Infinity NULL TRUE FALSE");
const PALABRAS = {
  py: juego("and as assert async await break class continue def del elif else except finally for from func global if import in is lambda match case nonlocal not or pass raise return try while with yield var extends signal onready export"),
  c: juego("abstract as async await auto break case catch class const constexpr continue debugger declare default defer delete do else enum export extends extern final finally fn for foreach from func function get go goto guard if impl implements import in include instanceof interface internal is let loop match mod module move mut namespace new of open operator override package private protected pub public readonly record ref return sealed select set sizeof static struct switch template throw throws trait try type typedef typeof union unsafe use using val var virtual void volatile when where while with yield int long short float double char bool boolean string byte unsigned signed any number unknown never usize i32 u32 i64 u64 f32 f64 u8 str String"),
  sh: juego("if then else elif fi for while until do done case esac in function return exit export local readonly source echo cd sudo set unset shift trap library"),
  ps: juego("if else elseif for foreach while do until switch function param return throw try catch finally begin process end in break continue class enum using filter trap exit"),
  bat: juego("echo set if else for in do goto call exit rem pause start cd copy move del md mkdir rd rmdir not exist defined errorlevel setlocal endlocal"),
  lua: juego("and break do else elseif end for function goto if in local not or repeat return then until while"),
  rb: juego("alias and begin break case class def defined do else elsif end ensure for if in module next not or redo rescue retry return then unless until when while yield require include attr_accessor puts"),
  sql: juego("select from where and or not in is like between join inner left right full outer on group by order having limit offset as distinct union all insert into values update set delete create table view index drop alter add column primary key foreign references default unique check constraint case when then else end exists with recursive asc desc begin commit rollback integer text real blob varchar int date timestamp boolean")};
PALABRAS.php = new Set([...PALABRAS.c, ..."echo elseif endif endforeach endwhile array isset unset empty require require_once include_once".split(" ")]);

// ---------- Cómo se separa cada una ----------

const COMILLAS = String.raw`"(?:[^"\\\n]|\\.)*"?|'(?:[^'\\\n]|\\.)*'?`, NUMERO = String.raw`\b(?:0[xX][\da-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)[a-zA-Z%]*`, NOMBRE = String.raw`[A-Za-z_$À-ÿ][\w$À-ÿ]*`;
const BARRAS = String.raw`\/\/.*|\/\*[\s\S]*?(?:\*\/|$)`, INVERTIDAS = "`(?:[^`\\\\]|\\\\[\\s\\S])*`?";
const reglas = {}, armadas = {};
const regla = (id, comentario, cadena, nombre = NOMBRE) => { reglas[id] = () => new RegExp(`(?<c>${comentario})|(?<s>${cadena})|(?<n>${NUMERO})|(?<w>${nombre})`, "g"); };
regla("py", "#.*", String.raw`(?:\b[rbfuRBFU]{1,2})?(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|${COMILLAS})`, "@?" + NOMBRE);
regla("c", BARRAS, INVERTIDAS + "|" + COMILLAS, "[@#]?" + NOMBRE);
regla("php", BARRAS + "|#(?!\\[).*", COMILLAS);
regla("sh", "(?<![\\w$\\{&])#.*", COMILLAS, String.raw`\$\{?[\w@?*#]+\}?|--?[a-zA-Z][\w-]*|` + NOMBRE);
regla("ps", String.raw`<#[\s\S]*?(?:#>|$)|#.*`, String.raw`@"[\s\S]*?(?:"@|$)|@'[\s\S]*?(?:'@|$)|"(?:[^"\x60]|\x60[\s\S])*"?|'[^']*'?`, String.raw`\$[\w:]+|-[a-zA-Z]+|[A-Za-z]+-[A-Za-z]+|` + NOMBRE);
regla("bat", String.raw`(?<=^|\n)[ \t]*(?:::|[rR][eE][mM]\b).*`, String.raw`"[^"\n]*"?`, String.raw`%~?\w+%?|` + NOMBRE);
regla("lua", String.raw`--\[\[[\s\S]*?(?:\]\]|$)|--.*`, String.raw`\[\[[\s\S]*?(?:\]\]|$)|` + COMILLAS);
regla("rb", "#.*", COMILLAS, "[@:]?" + NOMBRE);
regla("sql", String.raw`--.*|\/\*[\s\S]*?(?:\*\/|$)`, String.raw`'(?:[^']|'')*'?|"[^"\n]*"?`);

const parte = (clase, texto) => { const s = document.createElement("span"); s.className = "col-" + clase; s.textContent = texto; return s; };

/** Separa un texto con una expresión: cual(m) dice el color de cada hallazgo, o nada. */
function separar(texto, expresion, cual) {
  const salida = [];
  let ultimo = 0;
  for (const m of texto.matchAll(expresion)) {
    const clase = m[0] && cual(m);
    if (!clase) continue;
    if (m.index > ultimo) salida.push(texto.slice(ultimo, m.index));
    salida.push(parte(clase, m[0]));
    ultimo = m.index + m[0].length;
  }
  if (ultimo < texto.length) salida.push(texto.slice(ultimo));
  return salida;
}

function comun(texto, familia) {
  const palabras = PALABRAS[familia], sinMayusculas = ["sql", "ps", "bat"].includes(familia);
  return separar(texto, armadas[familia] ??= reglas[familia](), m => {
    const {c, s, n, w} = m.groups;
    if (c) return "c";
    if (s) return "s";
    if (n || FIJAS.has(w)) return "n";
    if (palabras.has(sinMayusculas ? w.toLowerCase() : w)) return "p";
    if (/^[$%@#:-]/.test(w)) return "v";
    if (texto[m.index + w.length] === "(" || familia === "ps" && w.includes("-")) return "f";
    return /^[A-Z][a-z]/.test(w) && familia !== "sh" ? "t" : "";
  });
}

const grupos = (texto, expresion) => separar(texto, expresion, m => Object.keys(m.groups).find(k => m.groups[k] !== undefined));

function pagina(texto) {
  const salida = [], etiqueta = /<!--[\s\S]*?(?:-->|$)|<(script|style)\b[^>]*>|<[!?\/]?[\w:-]+(?:"[^"]*"|'[^']*'|[^'"<>])*>?/gi;
  let ultimo = 0, m;
  while ((m = etiqueta.exec(texto))) {
    if (m.index > ultimo) salida.push(texto.slice(ultimo, m.index));
    if (m[0].startsWith("<!--")) salida.push(parte("c", m[0]));
    else salida.push(...grupos(m[0], /(?<p>^<[!?\/]?[\w:-]+|\/?>$)|(?<s>"[^"]*"?|'[^']*'?)|(?<f>[\w:@.-]+(?==))/g));
    ultimo = m.index + m[0].length;
    if (!m[1]) continue;
    const resto = texto.slice(ultimo).search(new RegExp(`</${m[1]}`, "i")), hasta = resto < 0 ? texto.length : ultimo + resto;  // lo de adentro va con los colores de su lenguaje
    salida.push(...pintar(texto.slice(ultimo, hasta), m[1].toLowerCase() === "style" ? "css" : "c"));
    ultimo = etiqueta.lastIndex = hasta;
  }
  if (ultimo < texto.length) salida.push(texto.slice(ultimo));
  return salida;
}

function pintar(texto, familia) {
  if (reglas[familia]) return comun(texto, familia);
  if (familia === "html") return pagina(texto);
  if (familia === "css") return grupos(texto, /(?<c>\/\*[\s\S]*?(?:\*\/|$)|\/\/.*)|(?<s>"[^"\n]*"?|'[^'\n]*'?)|(?<p>@[\w-]+)|(?<v>--[\w-]+)|(?<f>[a-z-]+(?=\s*:[^{}\n]*(?:[;}\n]|$)))|(?<n>#[\da-fA-F]{3,8}\b|-?\b\d*\.?\d+(?:[a-z%]+)?)/g);
  if (familia === "json") return grupos(texto, /(?<f>"(?:[^"\\\n]|\\.)*"(?=\s*:))|(?<s>"(?:[^"\\\n]|\\.)*"?)|(?<c>\/\/.*|\/\*[\s\S]*?(?:\*\/|$))|(?<n>-?\b\d[\d.eE+-]*\b|\b(?:true|false|null)\b)/g);
  if (familia === "ini") return grupos(texto, /(?<c>(?<=^|\s)[#;].*)|(?<p>^[ \t]*\[.*\][ \t]*$)|(?<f>^[ \t-]*[\w.$/"'-]+(?=[ \t]*[:=](?:\s|$)))|(?<s>"(?:[^"\\\n]|\\.)*"?|'[^'\n]*'?)|(?<n>\b(?:true|false|null|yes|no)\b|\b\d[\d.]*\b)/gm);
  if (familia === "diff") return grupos(texto, /(?<v>^@@.*$|^(?:\+\+\+|---).*$)|(?<s>^\+.*$)|(?<k>^-.*$)/gm);
  return [texto];
}

/** El código en pedazos, listo para meter en un <code>. El texto siempre entra como texto. */
export const colorear = (texto, familia) => !familia || texto.length > TOPE ? [texto] : pintar(texto, familia);
