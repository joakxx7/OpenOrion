"""Qué se puede correr en la consola de Windows, y cómo.

El propio PowerShell desarma el comando, sin ejecutarlo, y acá se revisa cada parte. Lo que solo consulta sale de una lista cerrada. Todo lo
demás se le muestra entero al usuario y espera su clic, aunque el programa no sepa qué es. Y hay cosas que no se corren nunca: las que
apagan protecciones, borran el rastro o los respaldos, y las que esconden lo que van a hacer.
"""

import base64
import html
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ajustes import AQUI, CARPETA
from herramientas.base import MalPedido
from seguridad.permisos import Bloqueo

_SISTEMA = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
POWERSHELL = str(_SISTEMA / r"WindowsPowerShell\v1.0\powershell.exe")
_MAXIMO = 3000

# ---------- Desarmar ----------

_DESARMAR = r"""
$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8
$otros=@{};Get-Alias|%{$otros[$_.Name]=$_.Definition}
function Que($x){
 $k=$x.GetType().Name -replace 'Ast$',''
 if($k -eq 'StringConstantExpression' -or $k -eq 'ConstantExpression'){return @('texto',"$($x.Value)")}
 if($k -eq 'VariableExpression'){return @('variable',$x.VariablePath.UserPath)}
 if($k -eq 'ArrayLiteral'){return @('lista',@($x.Elements|%{,(Que $_)}))}
 if($k -eq 'ScriptBlockExpression'){return @('bloque','')}
 return @('otro',$x.Extent.Text)
}
$todo=@([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:ORION_TEXTO))|ConvertFrom-Json|%{$_}|%{
 $f=$null;$e=$null
 $a=[Management.Automation.Language.Parser]::ParseInput($_,[ref]$f,[ref]$e)
 if($e){return @{error=$e[0].Message}}
 $n=@($a.FindAll({$true},$true)|%{
  $x=$_;$k=$x.GetType().Name -replace 'Ast$',''
  if($k -eq 'Command'){
   $c=$x.GetCommandName()
   $p=@($x.CommandElements|select -Skip 1|%{if($_ -is [Management.Automation.Language.CommandParameterAst]){,@('opcion',$_.ParameterName);if($_.Argument){,(Que $_.Argument)}}else{,(Que $_)}})
   @{es='comando';nombre=$c;otro=$(if($c){$otros[$c]});como="$($x.InvocationOperator)";partes=$p}
  }elseif($k -eq 'InvokeMemberExpression'){@{es='metodo';nombre="$(if($x.Member.Value){$x.Member.Value}else{'?'})"}
  }elseif($k -eq 'TypeExpression' -or $k -eq 'TypeConstraint' -or $k -eq 'Attribute'){@{es='tipo';nombre=$x.TypeName.FullName}
  }elseif($k -eq 'AssignmentStatement'){@{es='asigna';simple=($x.Left -is [Management.Automation.Language.VariableExpressionAst] -and !$x.Left.VariablePath.IsDriveQualified)}
  }elseif($k -eq 'FileRedirection'){@{es='archivo';nombre=$x.Location.Extent.Text}
  }elseif($k -eq 'VariableExpression'){@{es='variable';nombre=$x.VariablePath.UserPath}
  }elseif($k -eq 'BinaryExpression'){@{es='cuenta';nombre="$($x.Operator)"}
  }elseif($k -eq 'ExpandableStringExpression'){@{es='armado';nombre=$x.Value}
  }elseif($k -eq 'UsingStatement' -or $k -eq 'TypeDefinition' -or $k -eq 'DynamicKeywordStatement' -or $k -eq 'ConfigurationDefinition'){@{es='raro';nombre=$k}}
 })
 @{nodos=$n}
})
ConvertTo-Json -InputObject $todo -Depth 9 -Compress
"""
_DESARMADOR = [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", _DESARMAR]
PARA_REVISAR = subprocess.list2cmdline(_DESARMADOR)  # mira comandos sin ejecutarlos: es lo único que el laboratorio puede correr en PowerShell
_vistos = {}


def _entorno(**mas):
    """Los módulos salen solo de Windows, y sus programas van primero: así un archivo suelto no se hace pasar por uno de ellos."""
    return {**os.environ, "PATH": f"{_SISTEMA};{_SISTEMA.parent};{Path(POWERSHELL).parent};{os.environ.get('PATH', '')}", **mas,
            "PSModulePath": f"{Path(POWERSHELL).parent / 'Modules'};{Path(os.environ.get('ProgramFiles', '')) / 'WindowsPowerShell/Modules'}"}


def desarmar(textos):
    """Las partes de cada comando. Varios juntos se miran de una sola vez."""
    faltan = [t for t in dict.fromkeys(textos) if t not in _vistos]
    if faltan:
        r = subprocess.run(_DESARMADOR, capture_output=True, encoding="utf-8", timeout=60,
                           env=_entorno(ORION_TEXTO=base64.b64encode(json.dumps(faltan).encode()).decode()), creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode:
            raise RuntimeError(f"no pude revisar el comando: {' '.join(r.stderr.split())[:200]}")
        while len(_vistos) > 300:
            _vistos.pop(next(iter(_vistos)))
        _vistos.update(zip(faltan, json.loads(r.stdout)))
    return [_vistos[t] for t in textos]


# ---------- Lo que solo mira ----------

_MIRAN = set("""
    get-process get-service get-childitem get-item get-itemproperty get-itempropertyvalue get-psdrive get-volume get-disk get-physicaldisk get-partition
    get-storagereliabilitycounter get-netadapter get-netadapterstatistics get-netipaddress get-netipconfiguration get-nettcpconnection get-netudpendpoint
    get-netroute get-netneighbor get-netconnectionprofile get-netfirewallprofile get-netfirewallrule get-dnsclientserveraddress get-dnsclientcache
    get-mpcomputerstatus get-mpthreat get-mpthreatdetection get-mppreference get-scheduledtask get-scheduledtaskinfo get-printer get-printjob get-pnpdevice
    get-pnpdeviceproperty get-windowsdriver get-computerinfo get-hotfix get-package get-appxpackage get-localuser get-localgroup get-localgroupmember get-date
    get-random get-culture get-uiculture get-timezone get-location get-host get-command get-help get-member get-module get-alias get-filehash get-acl
    get-authenticodesignature get-counter get-eventlog get-winevent get-ciminstance get-wmiobject get-cimclass get-winuserlanguagelist get-unique get-verb
    get-smbshare get-smbconnection get-smbmapping get-executionpolicy get-computerrestorepoint get-startapps get-winsystemlocale get-variable
    test-path test-connection test-netconnection resolve-dnsname resolve-path measure-object measure-command select-object sort-object group-object
    where-object foreach-object format-table format-list format-wide format-custom out-string out-null out-default out-host write-output write-host
    convertto-json convertto-csv convertto-html convertto-xml convertfrom-json convertfrom-csv compare-object join-path split-path new-timespan start-sleep""".split())
_SALEN = {"test-connection", "test-netconnection", "resolve-dnsname", "ping", "tracert", "pathping", "nslookup"}
# Programas de Windows: con qué argumentos solo miran.
_PROGRAMAS = {n: re.compile(rf"(?:{p})", re.IGNORECASE) for n, p in {
    "ipconfig": r"|/all|/displaydns|/allcompartments", "ping": r"(?!(?:.*\s)?-t\b).*", "tracert": r".*", "pathping": r".*", "nslookup": r".*", "netstat": r"[-/\w\s]*",
    "systeminfo": r"(?:/fo \w+|/nh|\s)*", "whoami": r"[/\w\s]*", "hostname": r"", "tasklist": r"(?!.*/(?:s|u|p)\b).*", "driverquery": r"(?!.*/(?:s|u|p)\b).*", "getmac": r"(?!.*/(?:s|u|p)\b).*",
    "powercfg": r"/(?:l|list|q|query|a|availablesleepstates|getactivescheme|requests|waketimers|lastwake)(?: [\w-]+)*", "sc": r"(?:query|queryex|qc|qdescription|qfailure)(?: .*)?",
    "schtasks": r"/query(?!.*/(?:s|u|p)\b).*", "wmic": r"(?!.*(?:/node|/user|/password|/format|/output|/append|call|create|delete|set)\b).*\b(?:get|list)\b.*",
    "netsh": r"(?!.*key=)(?:\w+ ){1,4}show(?: .*)?", "route": r"print.*", "arp": r"-a.*", "winget": r"(?:list|search|show)\b.*|--version|--info|-v", "where": r".*", "tree": r".*", "fc": r".*",
    "nvidia-smi": r"(?:-q|-l|-L|-i \d+|-d [\w,]+|--query-[\w-]+=[\w.,]+|--format=[\w,]+|\s)*", "reg": r"query .*", "net": r"(?:user|share|start|use|view|accounts|localgroup)", "fsutil": r"(?:volume diskfree|fsinfo).*",
    "certutil": r"-hashfile .*", "vol": r".*", "quser": r"", "gpresult": r"/r", "bcdedit": r"|/enum.*", "dism": r"/online /(?:get-\w+|cleanup-image /checkhealth).*"}.items()}
_CON_VERSION = set("python py node npm npx git java javac gcc g++ clang cargo rustc go dotnet php ruby ffmpeg ollama code docker pip cmake make".split())
_METODOS = set("""tostring substring split trim trimstart trimend tolower toupper contains startswith endswith padleft padright indexof adddays addhours addminutes addseconds
    addmonths addyears round floor ceiling abs max min sqrt pow gettype toshortdatestring toshorttimestring tolocaltime touniversaltime subtract isnullorempty join format parse
    equals compareto containskey getenumerator""".split())
_TIPOS = set("""math datetime timespan int int32 int64 long double decimal single float string bool boolean char version guid regex array object pscustomobject psobject ordered hashtable
    byte uint32 uint64 void switch parameter cmdletbinding""".split())
_NO_SOLO_MIRAN = ("computername", "cimsession", "session", "credential", "asjob", "outfile", "filepath", "outvariable", "pipelinevariable", "encodedcommand", "errorvariable", "throttlelimit")
_DEL_ENTORNO = set("computername username userprofile appdata localappdata temp tmp programfiles programfiles(x86) programdata windir systemroot systemdrive path os homedrive homepath public "
                   "number_of_processors processor_architecture processor_identifier".split())


def _texto(partes):
    """Los argumentos como se leerían en la consola."""
    return " ".join(("-" + v if t == "opcion" else _texto(v).replace(" ", ",") if t == "lista" else "$" + v if t == "variable" else str(v)) for t, v in partes)


def _nombre(n):
    """El comando de verdad: sin su alias, su carpeta de Windows ni su módulo."""
    real = (n["otro"] or n["nombre"]).lower()
    if "\\" in real or "/" in real:
        p = Path(os.path.expandvars(real))
        if p.parent in (Path(str(_SISTEMA).lower()), Path(str(_SISTEMA.parent).lower())) or re.fullmatch(r"(?:microsoft\.powershell\.\w+|cimcmdlets|net\w+|storage|defender)", str(p.parent)):
            real = p.name
        else:
            return real
    return re.sub(r"\.(?:exe|com)$", "", real)


def _solo_mira(nombre, partes):
    if nombre in _MIRAN:
        opciones = [v.lower() for t, v in partes if t == "opcion"]
        valores = [v.lower() for t, v in _planas(partes) if t == "texto"]
        return (not any(len(o) > 1 and malo.startswith(o) for o in opciones for malo in _NO_SOLO_MIRAN)
                and not any(re.match(r"(?:env|variable|cert|function|alias|wsman):|\\\\(?![.?]\\)", v) for v in valores)
                and not (nombre == "foreach-object" and any(t != "bloque" and t != "opcion" for t, _ in partes))
                and not (nombre in ("test-connection", "test-netconnection") and "source" in opciones))
    if nombre in _PROGRAMAS:
        return all(t != "bloque" for t, _ in partes) and _PROGRAMAS[nombre].fullmatch(_texto(partes).strip()) is not None
    return nombre in _CON_VERSION and re.fullmatch(r"--version|-v|-V|-version|version", _texto(partes)) is not None


def _planas(partes):
    for t, v in partes:
        if t == "lista":
            yield from _planas(v)
        else:
            yield t, v


# ---------- Lo que no se corre nunca ----------

_PROTECCIONES = r"windefend|wdnissvc|wdfilter|wscsvc|mpssvc|securityhealth\w*|\bsense\b|\bbfe\b|sgrmbroker|webthreatdefsvc"
_NUNCA = [(re.compile(p), m) for p, m in (
    (r"(?:set|add|remove)-mppreference|disableantispyware|disablerealtimemonitoring|disableantivirus|disablebehaviormonitoring|tamperprotection|uninstall-\w+.*defender|disable-\w+.*defender",
     "No apago ni debilito el antivirus de Windows"),
    (r"set-netfirewallprofile|(?:disable|remove)-netfirewallrule|netsh (?:adv)?firewall (?:set|reset|delete|import)", "No apago ni debilito el firewall de Windows"),
    (r"enablelua|consentpromptbehavior|promptonsecuredesktop|smartscreen|runasppl|disableuac|filteradministratortoken", "No toco los avisos ni las protecciones de Windows"),
    (r"set-executionpolicy(?!.*-scope process).*(?:bypass|unrestricted)", "No dejo que Windows ejecute guiones sin control"),
    (r"invoke-expression|\biex\b|-enc(?:odedcommand)?\b|\b-e(?:c|nc)\b|downloadstring|downloaddata|frombase64string|\[scriptblock\]|invoke-command|\badd-type\b|\[(?:system\.)?(?:reflection|activator|"
     r"runtime\.interopservices|management\.automation|diagnostics\.process|wmiclass|adsi|convert|text\.encoding)|invoke-(?:cim|wmi)method|process call create",
     "Ese comando esconde lo que va a ejecutar, así que no lo corro"),
    (r"\b(?:mshta|wscript|cscript|rundll32|regsvr32|bitsadmin|installutil|odbcconf|cmstp|forfiles|pcalua)\b", "No uso ese programa: sirve para ejecutar cosas a escondidas"),
    (r"certutil(?! -hashfile)", "No uso certutil más que para calcular huellas"),
    (r"wevtutil (?:cl|clear-log|sl|set-log)|(?:clear|remove|limit)-eventlog|auditpol /(?:set|clear|remove)", "No borro los registros de Windows"),
    (r"vssadmin (?:delete|resize)|wbadmin delete|shadowcopy|bcdedit /(?!enum)|disable-computerrestore|reagentc /disable", "No toco los puntos de restauración ni el arranque de Windows"),
    (r"format-volume|clear-disk|initialize-disk|(?:remove|resize|new|set)-partition|set-disk\b|diskpart|(?:^|[;|&{ ])format(?:\.com)? [a-z]:|cipher /w|fsutil (?!volume diskfree|fsinfo)|mountvol .*/(?:d|p)",
     "No formateo ni cambio particiones: ahí se pierde todo"),
    (r"\bnet1? (?:user|localgroup|accounts) .+|(?:new|set|remove|disable|enable|rename)-localuser|(?:add|remove)-localgroupmember|new-localgroup", "No creo ni cambio cuentas de Windows"),
    (r"\b(?:cmdkey|vaultcmd|ntdsutil|mimikatz|procdump|comsvcs)\b|reg(?:\.exe)? (?:save|export) .*(?:\\sam|\\security|\\system)\b|get-credential|convertfrom-securestring", "No toco las contraseñas guardadas en Windows"),
    (r"enable-psremoting|\bwinrm\b|set-wsmanquickconfig|(?:enter|new)-pssession|openssh\.server|fdenytsconnections", "No abro esta PC para que la manejen desde afuera"),
    (r"import-(?:pfx)?certificate|cert:\\", "No toco los certificados de confianza de Windows"),
    (r"(?:stop-process|taskkill).*\b(?:msmpeng|lsass|csrss|wininit|winlogon|services|smss|svchost|system)\b", "Cerrar ese proceso tira Windows abajo"),
    (rf"(?:{re.escape(CARPETA.name.lower())}|\.jarvis|\.orion)\b|claves\.env|permisos\.json|orion\.db|{re.escape(str(AQUI).lower())}", "No toco mis propios archivos, permisos ni claves desde la consola"))]
_REDIRIGIR = [(re.compile(p), m) for p, m in (
    (r"^(?:shutdown|restart-computer|stop-computer|logoff|psshutdown)\b", "para apagar, reiniciar o bloquear usa energia"),
    (r"^winget install\b|^install-package\b", "para instalar programas usa instalar_programa"),
    (r"^reg (?:add|delete|import|restore|load)\b|^(?:set|new|remove|rename|clear)-item(?:property)?\b.*(?:hk(?:lm|cu|cr|u|cc):|registry::|hkey_)", "para cambiar el Registro usa cambiar_registro"),
    (r"^(?:cmd|powershell|pwsh|bash|wsl|conhost|wt|start-job|start-threadjob)\b", "escribe directamente lo que hay que correr, sin abrir otra consola"),
    (r"^start-process\b.*-verb runas", "si hace falta ser administrador, pon administrador en true en vez de escribirlo en el comando"))]
_TEMPORALES = re.compile(r"^(?:\$env:te?mp|%te?mp%|c:\\windows\\(?:temp|softwaredistribution\\download)|[a-z]:\\users\\[^\\]+\\appdata\\local\\(?:temp|d3dscache|nvidia\\\w+cache))\\")

# ---------- Lo que se cuenta antes de pedir permiso ----------

_QUE_HACE = [(re.compile(rf"^(?:{p})"), m) for p, m in (
    (r"stop-service\b|sc stop|net stop", "Detiene un servicio de Windows"), (r"(?:re)?start-service\b|sc start|net start", "Arranca un servicio de Windows"),
    (r"set-service\b|sc config", "Cambia cómo arranca un servicio de Windows"), (r"stop-process\b|taskkill\b", "Cierra un programa a la fuerza: lo que no esté guardado se pierde"),
    (r"sfc\b", "Revisa los archivos de Windows y repara los dañados. Tarda unos minutos"), (r"dism\b|repair-windowsimage\b", "Revisa o repara la copia de Windows que usa para arreglarse. Tarda unos minutos"),
    (r"chkdsk\b|repair-volume\b", "Revisa un disco, y con /f o /r lo repara"), (r"defrag\b|optimize-volume\b", "Optimiza un disco"),
    (r"ipconfig /flushdns|clear-dnsclientcache\b", "Vacía la lista de direcciones web que Windows recuerda. No borra nada tuyo"), (r"ipconfig /release", "Corta la conexión hasta que se renueve"),
    (r"ipconfig /renew", "Pide una dirección nueva al router"), (r"netsh (?:winsock|int\w* ip) reset", "Deja la red de Windows como recién instalada. Hay que reiniciar después"),
    (r"netsh\b|set-net\w+|set-dnsclient\w+|new-net\w+|disable-netadapter|enable-netadapter|restart-netadapter", "Cambia la configuración de red"), (r"powercfg\b", "Cambia la configuración de energía"),
    (r"remove-item\b", "Borra sin pasar por la Papelera"), (r"(?:set|add|clear)-content\b|out-file\b|new-item\b|tee-object\b|export-\w+", "Crea o cambia un archivo"),
    (r"(?:copy|move|rename)-item\b|robocopy\b|xcopy\b", "Copia, mueve o renombra archivos"), (r"get-content\b|select-string\b|import-\w+|findstr\b", "Lee lo que dice un archivo"),
    (r"start-process\b|explorer\b", "Abre un programa"), (r"invoke-(?:webrequest|restmethod)\b|curl\b|start-bitstransfer\b|wget\b|ftp\b|ssh\b|scp\b", "Se conecta a internet: puede traer o mandar datos"),
    (r"schtasks\b|(?:un)?register-scheduledtask\b|(?:enable|disable|start|set)-scheduledtask\b", "Toca las tareas que Windows ejecuta solo"), (r"winget (?:upgrade|update)", "Actualiza programas"),
    (r"winget (?:uninstall|remove)|remove-appxpackage\b|uninstall-\w+", "Desinstala un programa"), (r"winget\b|choco\b|scoop\b|(?:pip|npm|cargo|gem)\b|add-appx\w+|install-\w+|msiexec\b", "Instala o quita algo en la PC"),
    (r"setx\b|\[environment\]", "Cambia las variables de Windows"), (r"icacls\b|takeown\b|set-acl\b|attrib\b", "Cambia quién puede usar unos archivos, o cómo se ven"),
    (r"set-date\b|w32tm\b|set-timezone\b", "Cambia la hora o la zona horaria"), (r"new-netfirewallrule\b", "Deja pasar algo por el firewall"), (r"pnputil\b|(?:enable|disable)-pnpdevice\b|add-windowsdriver\b", "Toca controladores o dispositivos"),
    (r"checkpoint-computer\b|enable-computerrestore\b", "Crea un punto de restauración"), (r"reg\b", "Lee o exporta el Registro"), (r"cleanmgr\b|clear-recyclebin\b", "Borra archivos temporales o la Papelera"),
    (r"get-clipboard\b", "Lee lo que copiaste"), (r"git\b|python\b|py\b|node\b|npx\b|dotnet\b|java\b|cargo\b|go\b|make\b", "Ejecuta un programa de desarrollo"))]


@dataclass(frozen=True)
class Revision:
    texto: str
    consulta: bool        # solo mira: no cambia nada
    sale: bool            # habla con internet o con la red
    que_hace: tuple = ()  # para la tarjeta de permiso


_SIN_VUELTA = re.compile(r"\b(?:remove-item|rm|ri|del|erase|rd|rmdir|clear-content|clear-item|clear-recyclebin|cleanmgr|remove-appxpackage|remove-computer|reset-computermachinepassword|\.delete)\b|"
                         r"\brobocopy\b.*/(?:mir|purge|move|mov)\b|\bset-content\b|\bout-file\b(?!.*-append)|(?<![>\d*])>(?!>)|-force\b|\bdism\b.*/remove|\bpnputil\b.*delete|\bicacls\b|\btakeown\b|\bset-acl\b")


def sin_vuelta(texto):
    """Si puede perderse algo para siempre: eso se muestra antes, aunque el usuario haya elegido «Sin límites»."""
    return bool(_SIN_VUELTA.search(_aplastar(texto)))


def _aplastar(texto):
    return " ".join(re.sub(r"[`'\"^]", "", texto).lower().split())


def revisar(texto):
    """Qué es ese comando. Lanza Bloqueo si no se corre nunca, y MalPedido si hay que hacerlo de otra manera."""
    texto = texto.strip()
    if len(texto) > _MAXIMO:
        raise MalPedido("es demasiado largo para que el usuario lo lea: divídelo en partes")
    partes = desarmar([texto])[0]
    if "error" in partes:
        raise MalPedido(f"está mal escrito para PowerShell: {partes['error']}")
    nodos = partes["nodos"] or []
    comandos = [(_nombre(n) if n["nombre"] else "", n["partes"] or [], n) for n in nodos if n["es"] == "comando"]
    dichos = [f"{nombre} {_aplastar(_texto(p))}".strip() for nombre, p, _ in comandos]
    plano = [_aplastar(texto), *dichos]
    consulta = _es_consulta(nodos, comandos)
    for patron, motivo in _NUNCA:
        if any(patron.search(x) for x in plano) and not (consulta and motivo.startswith(("No apago", "No toco los avisos"))):  # mirar cómo está el antivirus sí se puede
            raise Bloqueo(motivo)
    if not consulta and re.search(_PROTECCIONES, plano[0]):
        raise Bloqueo("No toco los servicios que protegen Windows")
    sale = any(nombre in _SALEN for nombre, *_ in comandos)
    if consulta:
        return Revision(texto, True, sale)
    for patron, motivo in _REDIRIGIR:
        if any(patron.search(x) for x in dichos):
            raise MalPedido(motivo)
    _a_la_vista(nodos, comandos)
    return Revision(texto, False, sale, tuple(dict.fromkeys(_explicar(nombre, dicho) for (nombre, *_), dicho in zip(comandos, dichos) if nombre not in _MIRAN))
                    or ("Hace una cuenta o cambia algo sin usar ningún comando conocido",))


def _es_consulta(nodos, comandos):
    if not comandos and not any(n["es"] in ("cuenta", "tipo", "variable", "armado") for n in nodos):
        return False
    for n in nodos:
        nombre = str(n.get("nombre") or "").lower()
        if (n["es"] == "metodo" and nombre not in _METODOS or n["es"] == "tipo" and nombre.removeprefix("system.").removesuffix("[]") not in _TIPOS
                or n["es"] == "asigna" and not n["simple"] or n["es"] == "archivo" and nombre != "$null" or n["es"] == "raro"
                or n["es"] == "variable" and ":" in nombre and nombre.split(":", 1)[0] not in ("script", "local", "global") and nombre.removeprefix("env:") not in _DEL_ENTORNO):
            return False
    return all(n["como"] == "Unknown" and _solo_mira(nombre, partes) for nombre, partes, n in comandos)


def _a_la_vista(nodos, comandos):
    """El usuario tiene que poder leer exactamente qué se va a correr y sobre qué: nada armado de a pedazos."""
    for nombre, partes, n in comandos:
        if not nombre:
            raise MalPedido("el programa que se ejecuta tiene que estar escrito en el comando, no salir de una variable")
        if nombre in _MIRAN:
            continue
        if any(t == "otro" and re.search(r"[+]|-f\b|-join|-replace|\[char\]|\(", v) for t, v in _planas(partes)):
            raise MalPedido("escribe los valores completos, sin armarlos con cuentas: el usuario tiene que ver sobre qué actúa")
        if nombre == "remove-item":
            rutas = [v.lower() for t, v in _planas(partes) if t in ("texto", "otro")]
            if not rutas or not all(_TEMPORALES.match(r.strip("\"'")) and ".." not in r for r in rutas):
                raise MalPedido("para borrar archivos usa borrar_archivos, que los deja en la Papelera. Desde acá solo se vacían carpetas temporales de Windows")
    if any(n["es"] == "metodo" and str(n["nombre"]).lower() in ("replace", "?", "create", "invoke", "start", "loadlibrary", "deletevalue", "setvalue") for n in nodos):
        raise MalPedido("usa comandos de PowerShell en vez de esa función: el usuario tiene que entender qué se va a correr")


def _explicar(nombre, dicho):
    if "\\" in nombre or re.search(r"\.(?:ps1|bat|cmd|msi)$", nombre):
        return f"Ejecuta {Path(nombre).name}, un archivo que no puedo revisar por dentro"
    return next((m for p, m in _QUE_HACE if p.search(dicho)), f"No conozco «{nombre}»: puede cambiar cosas en la PC")


# ---------- Correr ----------

_ANTES = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';$global:LASTEXITCODE=0\n"
_DESPUES = "\n$bien=$?;if($LASTEXITCODE){exit $LASTEXITCODE};if(!$bien){exit 1}"


def codificado(texto):
    return base64.b64encode((_ANTES + texto + _DESPUES).encode("utf-16-le")).decode()


def legible(salida):
    """Los errores de PowerShell llegan envueltos en XML, con el avance de cada barra: queda solo lo que dicen."""
    if "#< CLIXML" not in salida:
        return salida
    def dicho(m):
        letras = "".join(re.findall(r'<S S="(?:Error|Warning)">(.*?)</S>', m[0], re.DOTALL))
        return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda x: chr(int(x[1], 16)), html.unescape(letras)).replace("\r\n", "\n")
    limpia = re.sub(r"#< CLIXML\s*(?:<Objs\b.*?(?:</Objs>|\Z))?", dicho, salida, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", limpia).strip()


def en_claro(codigo):
    """El texto que se había codificado para correrlo."""
    return base64.b64decode(codigo).decode("utf-16-le").removeprefix(_ANTES).removesuffix(_DESPUES)


def orden(texto):
    """(la línea completa, el entorno) para correr ese texto como el usuario de siempre."""
    return [POWERSHELL, "-NoProfile", "-NonInteractive", "-EncodedCommand", codificado(texto)], _entorno(NO_COLOR="1", GIT_TERMINAL_PROMPT="0")


def entre_comillas(valor):
    """Un texto del que PowerShell no interpreta nada."""
    return "'" + str(valor).replace("'", "''") + "'"
