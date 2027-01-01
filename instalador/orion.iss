; El asistente de instalación. Lo compila construir.py, que le pasa /DVersion, /DPrograma (la carpeta con ORION.exe)
; y /DNovedades (qué trae esta versión). Con /DPrueba se instala aparte y pide una carpeta de datos propia (ORION_HOME):
; sin ella no arranca, para no tocar el ORION verdadero.
;
; Para instalar sin preguntas: ORION-Setup.exe /SILENT [/DIR="D:\ORION"] [/MODELOS="D:\Modelos de IA"] [/PERFIL=ligera|equilibrada|avanzada] [/ABRIR=1]
; Termina con el código 10 si el programa quedó instalado pero no se pudo descargar todo.
;
; Hasta la versión 2 se llamaba Jarvis. Si encuentra esa, ORION se instala al lado, se queda con sus datos y la saca.

#ifdef Prueba
  #define Nombre "ORION de prueba"
  #define Viejo "Jarvis de prueba"
  #define Id "{211D851C-D4EB-47C4-8CB7-928B2B6FFC31}"
#else
  #define Nombre "ORION"
  #define Viejo "Jarvis"
  #define Id "{5BE91A65-5332-464B-A830-192D120A1AA7}"
#endif

[Setup]
AppId={{#Id}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
VersionInfoVersion={#Version}
VersionInfoDescription=Instalador de ORION
UninstallDisplayName={#Nombre}
UninstallDisplayIcon={app}\ORION.exe
DefaultDirName={code:DondeInstalar}
UsePreviousAppDir=no
PrivilegesRequired=lowest
; Protege a los instaladores que corren como administrador, y este nunca lo hace. ORION la hereda cuando lo abre el instalador, y con ella Windows no lo deja
; pasar por el enlace que queda al llevar los modelos o los datos a otro disco (error 448).
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableWelcomePage=no
DisableProgramGroupPage=yes
AlwaysShowDirOnReadyPage=yes
InfoBeforeFile={#Novedades}
UsePreviousTasks=no
RestartApplications=no
SetupMutex=OrionInstalador
SetupLogging=yes
Compression=lzma2/ultra64
SolidCompression=yes
OutputBaseFilename=ORION-Setup
SetupIconFile=..\icono.ico
WizardStyle=modern dark hidebevels includetitlebar
WizardSizePercent=125,140
WizardBackColor=#0b0506
WizardImageBackColor=#0b0506
WizardImageFile=imagenes\lateral-*.png
WizardSmallImageFile=imagenes\chica-*.png

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
SetupWindowTitle=Instalar %1
UninstallAppFullTitle=Desinstalar %1
ExitSetupTitle=Salir
ExitSetupMessage=Todavía no terminé de instalarme.%n%n¿Quieres salir igual?
ButtonBack=&Atrás
ButtonNext=&Siguiente
ButtonFinish=&Terminar
ButtonBrowse=&Examinar…
ButtonWizardBrowse=&Examinar…
ClickNext=Toca Siguiente para seguir.
WelcomeLabel1=Hola, soy ORION
WelcomeLabel2=Un asistente que vive en tu PC: me hablas o me escribes, y yo busco, organizo y hago cosas por ti.%n%nEste instalador trae todo lo necesario y no pide permisos de administrador. Primero reviso tu PC, para elegir juntos qué descargar.
WizardInfoBefore=Qué hay de nuevo
InfoBeforeLabel=Lo que trae la versión {#Version}
InfoBeforeClickLabel=
WizardSelectDir=Dónde instalarme
SelectDirDesc=Elige el disco y la carpeta del programa y de los modelos. Después también se pueden cambiar.
SelectDirLabel3=El programa va en esta carpeta:
SelectDirBrowseLabel=Si prefieres otra, toca Examinar. Ocupa poco.
DiskSpaceMBLabel=El programa necesita [mb] MB.
DirExistsTitle=La carpeta ya existe
DirExists=Esta carpeta ya existe:%n%n%1%n%n¿Me instalo ahí igual?
WizardSelectTasks=Últimos detalles
SelectTasksDesc=Todo esto también se cambia después.
SelectTasksLabel2=Elige lo que quieras:
WizardReady=Todo listo
ReadyLabel1=Esto es lo que voy a hacer:
ReadyLabel2a=Toca Instalar para empezar, o Atrás para cambiar algo.
ReadyLabel2b=Toca Instalar para empezar.
ReadyMemoDir=Carpeta:
ReadyMemoTasks=Además:
WizardPreparing=Un momento
PreparingDesc=Cierro la versión anterior, si está abierta.
WizardInstalling=Instalando
InstallingLabel=Copiando el programa.
FinishedHeadingLabel=Listo, ya estoy en tu PC
FinishedLabelNoIcons=Instalé todo y probé que ande.%n%nPara hablarme, di «Orión» o mantén Ctrl + Alt + J. Para frenar cualquier cosa que esté haciendo, Ctrl + Mayús + F12.
FinishedLabel=Instalé todo y probé que ande.%n%nPara hablarme, di «Orión» o mantén Ctrl + Alt + J. Para frenar cualquier cosa que esté haciendo, Ctrl + Mayús + F12.
ClickFinish=
ConfirmUninstall=¿Quieres desinstalar %1?%n%nAntes de empezar te pregunto qué hago con tus datos y con los modelos.
UninstallStatusLabel=Desinstalando %1.
UninstalledAll=Listo: %1 ya no está en tu PC.
UninstalledMost=Listo: %1 ya no está en tu PC.%n%nEn su carpeta quedaron algunos archivos. Si no los necesitas, puedes borrarlos.
UninstalledAndNeedsRestart=Para terminar de sacar %1 hay que reiniciar la PC.%n%n¿La reinicio ahora?
WizardUninstalling=Desinstalando
SetupAlreadyRunning=Ya hay otro instalador de ORION abierto.
SetupFileMissing=Falta el archivo %1. Vuelve a descargar el instalador.
SetupFileCorrupt=Este instalador está dañado. Vuelve a descargarlo.
SetupFileCorruptOrWrongVer=Este instalador está dañado. Vuelve a descargarlo.
WinVersionTooLowError=Necesito Windows 10, versión 1809, o uno más nuevo.
OnlyOnTheseArchitectures=Necesito un Windows de 64 bits.
ButtonNewFolder=&Crear carpeta
NewFolderName=Carpeta nueva
BrowseDialogTitle=Elegir carpeta
BrowseDialogLabel=Elige una carpeta y toca Aceptar.
InvalidPath=Escribe la ruta completa, con la letra del disco. Por ejemplo:%n%nC:\ORION
InvalidDrive=Ese disco no existe o no puedo usarlo. Elige otro.
CannotInstallToNetworkDrive=No puedo instalarme en una carpeta de red.
CannotInstallToUNCPath=No puedo instalarme en una carpeta de red.
DiskSpaceWarningTitle=Falta espacio
DiskSpaceWarning=El programa necesita %1 KB, y en ese disco quedan %2 KB.%n%n¿Sigo igual?
DirNameTooLong=Esa ruta es demasiado larga.
InvalidDirName=Ese nombre de carpeta no sirve.
BadDirName32=El nombre de la carpeta no puede llevar ninguno de estos caracteres:%n%n%1
PreviousInstallNotCompleted=Quedó otra instalación a medias. Reinicia la PC y vuelve a abrir este instalador.
CannotContinue=Para salir, toca Cancelar.
ApplicationsFound=Estos programas están usando archivos que tengo que reemplazar. Puedo cerrarlos yo, o los cierras tú y sigues.
CloseApplications=&Cerrarlos por mí
DontCloseApplications=&No cerrarlos
ErrorCloseApplications=No pude cerrarlos a todos. Ciérralos tú antes de seguir.
PrepareToInstallNeedsRestart=Tengo que reiniciar la PC antes de seguir. Después, vuelve a abrir este instalador.%n%n¿La reinicio ahora?
FinishedRestartLabel=Para terminar hay que reiniciar la PC. ¿La reinicio ahora?
FinishedRestartMessage=Para terminar hay que reiniciar la PC.%n%n¿La reinicio ahora?
YesRadio=&Sí, reiniciar ahora
NoRadio=&No, la reinicio después
ErrorRestartingComputer=No pude reiniciar la PC. Reiníciala tú.
SetupAborted=No terminé de instalarme.%n%nCorrige el problema y vuelve a abrir este instalador.
AbortRetryIgnoreSelectAction=¿Qué hago?
RetryCancelSelectAction=¿Qué hago?
StatusClosingApplications=Cerrando programas…
StatusExtractFiles=Copiando el programa…
StatusCreateIcons=Poniendo los accesos…
StatusSavingUninstall=Anotando cómo desinstalarme…
StatusRunProgram=Terminando…
StatusRollback=Deshaciendo los cambios…

[Tasks]
Name: "escritorio"; Description: "Poner un acceso en el Escritorio"
Name: "inicio"; Description: "Abrirme al encender la PC"
Name: "internet"; Description: "Usar internet por mi cuenta: avisarte de versiones nuevas, estudiar y buscar modelos"; Check: EsNueva

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"; Check: YaEstaba

[Files]
Source: "privacidad.txt"; Flags: dontcopy
Source: "{#Programa}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#Nombre}"; Filename: "{app}\ORION.exe"
Name: "{userdesktop}\{#Nombre}"; Filename: "{app}\ORION.exe"; Tasks: escritorio; Check: PonerAcceso

[Run]
Filename: "{app}\ORION.exe"; Description: "Abrir ORION"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Code]
type
  TOpciones = array of TNewRadioButton;

const
  RUN = 'Software\Microsoft\Windows\CurrentVersion\Run';
  SUAVE = $A6A6BB;   { al revés que en la web: azul, verde, rojo }
  OJO = $3DC5FF;

var
  PaginaQue, PaginaPC: TWizardPage;
  PaginaPrivacidad: TOutputMsgMemoWizardPage;
  Revisando: TOutputMarqueeProgressWizardPage;
  Preparando: TOutputProgressWizardPage;
  BotonDespues: TNewButton;
  Ques, Perfiles: TOpciones;
  Claves: TArrayOfString;      { de cada perfil: ligera, equilibrada, avanzada, actual }
  Ahora: TNewCheckBox;
  Quiere: Boolean;             { descargar ahora lo que falta }
  Anterior: String;            { la versión que ya estaba }
  Vieja: String;               { la carpeta de la que se llamaba Jarvis, si es la que estaba }
  Desde: String;               { la carpeta de donde se va, si ORION se está mudando }
  TeniaAcceso, TeniaInicio: Boolean;
  MasNueva: Integer;           { la de este instalador contra la que ya estaba: 1, 0 o -1 }
  Revisada, TareasPuestas, SinPreguntar, Incompleto: Boolean;
  BorrarDatos, BorrarModelos: Boolean;
  DondeEstaba: String;         { la carpeta del programa que ya estaba, si es ORION }
  Modelos: TNewEdit;           { la carpeta para los modelos }
  LugarModelos: TNewStaticText;
  ModelosAntes: String;        { dónde están hoy }

function GetDriveType(Raiz: String): Cardinal; external 'GetDriveTypeW@kernel32.dll stdcall';

#ifdef Prueba
function Aislado: Boolean;
begin
  { ORION_APARTE: con otro USERPROFILE, para probar cómo pasa los datos de Jarvis }
  Result := (GetEnv('ORION_HOME') <> '') or (GetEnv('ORION_APARTE') <> '');
  if not Result then
    SuppressibleMsgBox('La versión de prueba necesita su propia carpeta de datos (ORION_HOME).', mbError, MB_OK, IDOK);
end;

function InitializeSetup: Boolean;
begin
  Result := Aislado;
end;

function InitializeUninstall: Boolean;
begin
  Result := Aislado;
end;
#endif

{ ---------- Lugares ---------- }

function Datos: String;
begin
  Result := RemoveBackslashUnlessRoot(ExpandConstant('{%ORION_HOME|{%USERPROFILE}\.orion}'));
end;

function Registrada: String;   { dónde quedó la instalación anterior }
begin
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1', 'Inno Setup: App Path', Result) then
    Result := '';
  Result := RemoveBackslashUnlessRoot(Result);
end;

function DeJarvis: String;   { la carpeta de la que se llamaba Jarvis, si todavía está }
begin
  Result := Registrada;
  if (Result = '') and ('{#Nombre}' = 'ORION') then
    Result := ExpandConstant('{%USERPROFILE}\Jarvis');   { la primera no quedaba anotada }
  if not FileExists(Result + '\Jarvis.exe') then
    Result := '';
end;

function DondeInstalar(Nada: String): String;
begin
  Result := Registrada;
  if DeJarvis <> '' then
    Result := ExtractFilePath(DeJarvis) + '{#Nombre}'   { al lado }
  else if Result = '' then
    Result := ExpandConstant('{localappdata}\Programs\{#Nombre}');
end;

function Instalado: String;
begin
  Result := AddBackslash(WizardDirValue) + 'ORION.exe';
end;

function YaEstaba: Boolean;
begin
  Result := Anterior <> '';
end;

function EsNueva: Boolean;   { al actualizar, manda lo que ya eligió en Ajustes }
begin
  Result := not YaEstaba;
end;

function Privacidad: String;
var
  Crudo: AnsiString;
begin
  ExtractTemporaryFile('privacidad.txt');
  if LoadStringFromFile(ExpandConstant('{tmp}\privacidad.txt'), Crudo) then
    Result := UTF8Decode(Crudo);
end;

function Desinstalador: String;
begin
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1', 'UninstallString', Result) then
    Result := RemoveQuotes(Result);
  if not FileExists(Result) then
    Result := '';
end;

function SeAbreConWindows(Nombre, Programa: String): Boolean;
var
  Valor: String;
begin
  Result := RegQueryStringValue(HKCU, RUN, Nombre, Valor) and (CompareText(RemoveQuotes(Valor), Programa) = 0);
end;

{ ---------- Revisar la PC: el programa nuevo corre desde una carpeta temporal, antes de tocar nada ---------- }

function DeLaPC(Parte, Clave: String): String;
begin
  Result := GetIniString(Parte, Clave, '', ExpandConstant('{tmp}\pc.ini'));
end;

function RevisarPC: String;
var
  Nuevo, Informe: String;
  Codigo, Vuelta: Integer;
begin
  Nuevo := ExpandConstant('{tmp}') + '\{app}\ORION.exe';
  Informe := ExpandConstant('{tmp}\pc.ini');
  Revisando.SetText('Miro qué tiene y pruebo que ORION pueda andar acá.', '');
  Revisando.Show;
  try
    Revisando.Animate;
    if not FileExists(Nuevo) then
      ExtractTemporaryFiles('{app}\*');
    if not Exec(Nuevo, '--mirar "' + Informe + '"', '', SW_HIDE, ewNoWait, Codigo) then
    begin
      Result := 'Windows no me dejó arrancar: ' + SysErrorMessage(Codigo);
      Exit;
    end;
    for Vuelta := 1 to 1200 do   { hasta dos minutos: la primera vez, el antivirus puede revisar el programa entero }
    begin
      Revisando.Animate;
      Sleep(100);
      if FileExists(Informe) then
        Break;
    end;
  finally
    Revisando.Hide;
  end;
  if FileExists(Informe) then
    Result := DeLaPC('pc', 'problema')
  else
    Result := 'No pude revisar esta PC: el programa no contestó. Si tu antivirus preguntó algo, permite ORION y toca Siguiente para probar otra vez';
end;

{ ---------- Páginas ---------- }

function Escribir(Pagina: TWizardPage; Texto: String; X, Y: Integer; Color: TColor): TNewStaticText;
begin
  Result := TNewStaticText.Create(Pagina);
  Result.Parent := Pagina.Surface;
  Result.AutoSize := False;
  Result.WordWrap := True;
  Result.ShowAccelChar := False;
  Result.SetBounds(X, Y, Pagina.SurfaceWidth - X, ScaleY(15));
  if Color <> 0 then
  begin
    Result.StyleElements := [seClient, seBorder];
    Result.Font.Color := Color;
  end;
  Result.Caption := Texto;
  Result.AdjustHeight;
end;

procedure AlTocarDetalle(Sender: TObject);
var
  I: Integer;
begin
  for I := 0 to GetArrayLength(Ques) - 1 do
    if TNewStaticText(Sender).FocusControl = Ques[I] then
      Ques[I].Checked := True;
  for I := 0 to GetArrayLength(Perfiles) - 1 do
    if TNewStaticText(Sender).FocusControl = Perfiles[I] then
      Perfiles[I].Checked := True;
end;

procedure Agregar(Pagina: TWizardPage; var Lista: TOpciones; Titulo, Detalle: String; var Y: Integer);
var
  N: Integer;
  T: TNewStaticText;
begin
  N := GetArrayLength(Lista);
  SetArrayLength(Lista, N + 1);
  Lista[N] := TNewRadioButton.Create(Pagina);
  Lista[N].Parent := Pagina.Surface;
  Lista[N].SetBounds(0, Y, Pagina.SurfaceWidth, ScaleY(19));
  Lista[N].Font.Style := [fsBold];
  Lista[N].Caption := Titulo;
  T := Escribir(Pagina, Detalle, ScaleX(18), Y + ScaleY(20), SUAVE);
  T.FocusControl := Lista[N];
  T.OnClick := @AlTocarDetalle;
  Y := T.Top + T.Height + ScaleY(9);
end;

function Marcada(Lista: TOpciones): Integer;
begin
  for Result := 0 to GetArrayLength(Lista) - 1 do
    if Lista[Result].Checked then
      Exit;
  Result := 0;
end;

function Repara: Boolean;
begin
  Result := (GetArrayLength(Ques) > 0) and (Marcada(Ques) = 1);
end;

function Elegido: String;
begin
  Result := Claves[Marcada(Perfiles)];
end;

function Falta: Boolean;
begin
  Result := StrToIntDef(DeLaPC(Elegido, 'megas'), 0) > 0;
end;

{ ---------- Las carpetas ---------- }

function ParaModelos: String;
begin
  Result := RemoveBackslashUnlessRoot(Trim(Modelos.Text));
end;

function MudaModelos: Boolean;   { si eligió otra carpeta para los modelos }
begin
  Result := (ModelosAntes <> '') and (CompareText(ParaModelos, ModelosAntes) <> 0);
end;

function Existente(Carpeta: String): String;   { la primera de arriba que ya existe }
begin
  Result := RemoveBackslashUnlessRoot(Carpeta);
  while (Length(Result) > 3) and not DirExists(Result) do
    Result := RemoveBackslashUnlessRoot(ExtractFileDir(Result));
end;

function MegasLibres(Carpeta: String): Integer;
var
  Libres, Total: Int64;
begin
  Result := 0;
  if GetSpaceOnDisk64(Existente(Carpeta), Libres, Total) then
    Result := Libres div 1048576;
end;

function NoSirve(Carpeta: String): String;   { por qué no se puede usar esa carpeta, o nada }
var
  Prueba: String;
begin
  Result := '';
  if (Length(Carpeta) < 3) or (Copy(Carpeta, 2, 2) <> ':\') then
    Result := 'Escribe la ruta completa, con la letra del disco. Por ejemplo: D:\ORION'
  else if GetDriveType(Copy(Carpeta, 1, 3)) <> 3 then
    Result := Copy(Carpeta, 1, 2) + ' no es un disco fijo de esta PC. Elige otro'
  else
  begin
    Prueba := AddBackslash(Existente(Carpeta)) + 'orion-prueba.tmp';
    if CreateDir(Prueba) then
      RemoveDir(Prueba)
    else
      Result := 'Para escribir en ' + Carpeta + ' hace falta ser administrador. Elige otra carpeta, por ejemplo D:\ORION';
  end;
end;

function Mismo(Una, Otra: String): Boolean;   { si están en el mismo disco }
begin
  Result := CompareText(Copy(Una, 1, 2), Copy(Otra, 1, 2)) = 0;
end;

function NoAlcanza: String;   { en qué disco falta lugar para lo que hay que descargar, o nada }
var
  Pesan, Resto, Margen: Integer;
begin
  Result := '';
  Pesan := StrToIntDef(DeLaPC(Elegido, 'modelos'), 0);
  Resto := StrToIntDef(DeLaPC(Elegido, 'resto'), 0);
  Margen := StrToIntDef(DeLaPC('pc', 'margen'), 2048);
  if Mismo(ParaModelos, Datos) then
  begin
    Resto := Resto + Pesan;
    Pesan := 0;
  end;
  if (Pesan > 0) and (MegasLibres(ParaModelos) < Pesan + Margen) then
    Result := 'En ' + Copy(ParaModelos, 1, 2) + ' no alcanza el lugar: hacen falta ' + IntToStr((Pesan + Margen + 1023) div 1024) + ' GB libres'
  else if (Resto > 0) and (MegasLibres(Datos) < Resto + Margen) then
    Result := 'En ' + Copy(Datos, 1, 2) + ' no alcanza el lugar: hacen falta ' + IntToStr((Resto + Margen + 1023) div 1024) + ' GB libres';
end;

procedure AlCambiarModelos(Sender: TObject);
begin
  LugarModelos.Caption := '';
  if (Length(ParaModelos) >= 3) and (Copy(ParaModelos, 2, 2) = ':\') then
    LugarModelos.Caption := 'En ' + Copy(ParaModelos, 1, 2) + ' quedan ' + IntToStr(MegasLibres(ParaModelos) div 1024) + ' GB libres.';
  if MudaModelos and (StrToIntDef(DeLaPC('pc', 'pesan'), 0) > 100) then
    LugarModelos.Caption := LugarModelos.Caption + ' Paso ahí los que ya tienes.';
end;

procedure AlExaminarModelos(Sender: TObject);
var
  Carpeta: String;
begin
  Carpeta := Existente(ParaModelos);
  if BrowseForFolder('Elige dónde guardar los modelos.', Carpeta, True) then
  begin
    if (CompareText(Carpeta, ModelosAntes) <> 0) and (CompareText(ExtractFileName(Carpeta), 'Modelos de IA') <> 0) then
      Carpeta := AddBackslash(Carpeta) + 'Modelos de IA';
    Modelos.Text := Carpeta;
  end;
end;

procedure ArmarModelos;   { en la misma página que la carpeta del programa }
var
  Y: Integer;
  T: TNewStaticText;
  Examinar: TNewButton;
begin
  ModelosAntes := DeLaPC('pc', 'modelos');
  Y := WizardForm.DirEdit.Top + WizardForm.DirEdit.Height + ScaleY(26);
  T := TNewStaticText.Create(WizardForm);
  T.Parent := WizardForm.SelectDirPage;
  T.AutoSize := False;
  T.WordWrap := True;
  T.SetBounds(0, Y, WizardForm.SelectDirPage.Width, ScaleY(15));
  T.Caption := 'Los modelos de IA, que son lo que más ocupa, van en esta otra. Puede ser en otro disco:';
  T.AdjustHeight;
  Modelos := TNewEdit.Create(WizardForm);
  Modelos.Parent := WizardForm.SelectDirPage;
  Modelos.SetBounds(0, T.Top + T.Height + ScaleY(8), WizardForm.DirEdit.Width, WizardForm.DirEdit.Height);
  Examinar := TNewButton.Create(WizardForm);
  Examinar.Parent := WizardForm.SelectDirPage;
  Examinar.SetBounds(WizardForm.DirBrowseButton.Left, Modelos.Top + (WizardForm.DirBrowseButton.Top - WizardForm.DirEdit.Top), WizardForm.DirBrowseButton.Width, WizardForm.DirBrowseButton.Height);
  Examinar.Caption := 'E&xaminar…';
  Examinar.OnClick := @AlExaminarModelos;
  LugarModelos := TNewStaticText.Create(WizardForm);
  LugarModelos.Parent := WizardForm.SelectDirPage;
  LugarModelos.SetBounds(0, Modelos.Top + Modelos.Height + ScaleY(6), WizardForm.SelectDirPage.Width, ScaleY(15));
  LugarModelos.StyleElements := [seClient, seBorder];
  LugarModelos.Font.Color := SUAVE;
  Modelos.OnChange := @AlCambiarModelos;
  Modelos.Text := ExpandConstant('{param:MODELOS|}');
  if Modelos.Text = '' then
    Modelos.Text := ModelosAntes;
end;

procedure AlElegirPerfil(Sender: TObject);
var
  Problema: String;
begin
  Problema := NoAlcanza;
  Ahora.Visible := Falta;
  Ahora.Enabled := Problema = '';
  Ahora.Checked := Ahora.Enabled and Quiere;
  if Problema <> '' then
    Ahora.Caption := Problema + '.'
  else
    Ahora.Caption := 'Descargar ahora lo que falta. Si no, te lo recuerdo al abrirme.';
end;

procedure AlTildarAhora(Sender: TObject);
begin
  if Ahora.Enabled then
    Quiere := Ahora.Checked;
end;

procedure ArmarPaginaQue;
var
  Y: Integer;
  Que: String;
begin
  Y := 0;
  case MasNueva of
    1: Que := 'Actualizar a la versión {#Version}';
    0: Que := 'Cambiar los modelos o las opciones';
  else
    Que := 'Volver a la versión {#Version}';
  end;
  Agregar(PaginaQue, Ques, Que, 'Tus recuerdos, charlas, rutinas y ajustes quedan como están.', Y);
  Agregar(PaginaQue, Ques, 'Reparar', 'Vuelvo a copiar el programa y compruebo, pieza por pieza, que no haya nada dañado ni incompleto.', Y);
  if Desinstalador <> '' then
    Agregar(PaginaQue, Ques, 'Desinstalar', 'Antes te pregunto qué hago con tus datos y con los modelos.', Y);
  Ques[0].Checked := True;
end;

procedure ArmarPaginaPC;
var
  Y, I: Integer;
  T: TNewStaticText;
  Titulo, Pedido, Recomendado: String;
begin
  Y := 0;
  for I := 1 to 4 do
  begin
    T := Escribir(PaginaPC, DeLaPC('pc', 'linea' + IntToStr(I)), 0, Y, SUAVE);
    Y := Y + T.Height + ScaleY(2);
  end;
  if DeLaPC('pc', 'nota') <> '' then
  begin
    T := Escribir(PaginaPC, DeLaPC('pc', 'nota'), 0, Y + ScaleY(4), OJO);
    Y := T.Top + T.Height;
  end;
  Y := Y + ScaleY(12);

  Recomendado := DeLaPC('pc', 'recomendado');
  Claves := ['actual', 'ligera', 'equilibrada', 'avanzada'];
  if DeLaPC('actual', 'titulo') = '' then
    Claves := ['ligera', 'equilibrada', 'avanzada'];
  for I := 0 to GetArrayLength(Claves) - 1 do
  begin
    Titulo := DeLaPC(Claves[I], 'titulo');
    if Claves[I] = Recomendado then
      Titulo := Titulo + ' (la que mejor le va a tu PC)';
    Agregar(PaginaPC, Perfiles, Titulo, DeLaPC(Claves[I], 'detalle') + ' ' + DeLaPC(Claves[I], 'descarga'), Y);
    Perfiles[I].OnClick := @AlElegirPerfil;
  end;

  Ahora := TNewCheckBox.Create(PaginaPC);
  Ahora.Parent := PaginaPC.Surface;
  Ahora.SetBounds(0, Y + ScaleY(4), PaginaPC.SurfaceWidth, ScaleY(19));
  Ahora.OnClick := @AlTildarAhora;

  Pedido := Lowercase(ExpandConstant('{param:PERFIL|}'));
  if Pedido = '' then
    Pedido := Claves[0];
  if ((Pedido <> 'actual') or (Vieja <> '')) and (ExpandConstant('{param:PERFIL|}') = '') then   { desde Jarvis conviene pasar a lo nuevo }
    Pedido := Recomendado;
  for I := 0 to GetArrayLength(Claves) - 1 do
    if Claves[I] = Pedido then
      Perfiles[I].Checked := True;
  AlElegirPerfil(nil);
end;

procedure AlTocarDespues(Sender: TObject);
begin
  SaveStringToFile(ExpandConstant('{tmp}\estado.cancelar'), '', False);   { la mira el programa que está descargando }
  BotonDespues.Enabled := False;
  BotonDespues.Caption := 'Deteniendo…';
end;

procedure InitializeWizard;
var
  Suya, Esta: Int64;
  Estaba: String;
begin
  Quiere := True;
  Vieja := DeJarvis;
  Estaba := Instalado;
  if Vieja <> '' then
    Estaba := Vieja + '\Jarvis.exe';
  Desde := RemoveBackslashUnlessRoot(ExpandConstant('{param:DESDE|}'));
  if (Desde = '') or not FileExists(Desde + '\ORION.exe') or (CompareText(Desde, RemoveBackslashUnlessRoot(WizardDirValue)) = 0) then
    Desde := ''
  else
    Estaba := Desde + '\ORION.exe';
  TeniaAcceso := FileExists(ExpandConstant('{userdesktop}\{#Nombre}.lnk')) or FileExists(ExpandConstant('{userdesktop}\{#Viejo}.lnk'));
  TeniaInicio := SeAbreConWindows('{#Nombre}', Estaba) or SeAbreConWindows('{#Viejo}', Estaba);
  if FileExists(Estaba) then
  begin
    if not GetVersionNumbersString(Estaba, Anterior) then
      Anterior := '1.0.0.0';   { la primera no lo decía }
    StrToVersion(Anterior, Suya);
    StrToVersion('{#Version}', Esta);
    MasNueva := ComparePackedVersion(Esta, Suya);
    if (Length(Anterior) > 5) and (Copy(Anterior, Length(Anterior) - 1, 2) = '.0') then
      Anterior := Copy(Anterior, 1, Length(Anterior) - 2);
    if Vieja = '' then
      DondeEstaba := ExtractFileDir(Estaba);
  end;

  Revisando := CreateOutputMarqueeProgressPage('Revisando tu PC', 'Son unos segundos.');
  PaginaQue := CreateCustomPage(wpWelcome, 'Ya estoy en esta PC', 'Tienes la versión ' + Anterior + '. ¿Qué quieres hacer?');
  PaginaPrivacidad := CreateOutputMsgMemoPage(PaginaQue.ID, 'Tu privacidad', 'Qué se queda en tu PC y qué sale a internet.', '', '');
  PaginaPrivacidad.RichEditViewer.UseRichEdit := False;
  PaginaPrivacidad.RichEditViewer.Lines.Text := Privacidad;
  PaginaPC := CreateCustomPage(wpSelectDir, 'Tu PC y los modelos', 'Pienso con modelos que quedan en tu PC, sin cuentas ni cuotas. Elige cuánto quieres descargar.');
  Preparando := CreateOutputProgressPage('Preparando todo', 'Descargo lo que falta y pruebo que ande. Si se corta, después sigue desde donde quedó.');
  BotonDespues := TNewButton.Create(Preparando);
  BotonDespues.Parent := Preparando.Surface;
  BotonDespues.SetBounds(0, Preparando.ProgressBar.Top + Preparando.ProgressBar.Height + ScaleY(18), ScaleX(130), WizardForm.CancelButton.Height);
  BotonDespues.OnClick := @AlTocarDespues;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  if PageID = PaginaQue.ID then
    Result := not YaEstaba
  else if PageID = PaginaPrivacidad.ID then
    Result := YaEstaba
  else if PageID = wpInfoBefore then
    Result := not YaEstaba or (MasNueva <= 0) or Repara
  else
    Result := ((PageID = PaginaPC.ID) or (PageID = wpSelectTasks) or (PageID = wpSelectDir)) and Repara;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Problema: String;
  Codigo: Integer;
begin
  Result := True;
  if (CurPageID = wpWelcome) and not Revisada then
  begin
    Problema := RevisarPC;
    Revisada := Problema = '';
    if Revisada then
    begin
      if YaEstaba then
        ArmarPaginaQue;
      ArmarModelos;
      ArmarPaginaPC;
    end
    else
    begin
      Log('No se puede instalar: ' + Problema);
      SuppressibleMsgBox(Problema + '.', mbError, MB_OK, IDOK);
      Result := False;
    end;
  end
  else if CurPageID = wpSelectDir then
  begin
    Problema := NoSirve(RemoveBackslashUnlessRoot(WizardDirValue));
    if (Problema = '') and MudaModelos then
      Problema := NoSirve(ParaModelos);
    if (Problema = '') and MudaModelos and (MegasLibres(ParaModelos) < StrToIntDef(DeLaPC('pc', 'pesan'), 0) + 1024) then
      Problema := 'En ' + Copy(ParaModelos, 1, 2) + ' no entran los modelos que ya tienes';
    Result := Problema = '';
    if not Result then
    begin
      Log('Esa carpeta no sirve: ' + Problema);
      SuppressibleMsgBox(Problema + '.', mbError, MB_OK, IDOK);
    end
    else if DondeEstaba <> '' then   { si eligió otra para el programa, se muda: en la de antes no queda nada }
    begin
      Desde := '';
      if CompareText(DondeEstaba, RemoveBackslashUnlessRoot(WizardDirValue)) <> 0 then
        Desde := DondeEstaba;
    end;
  end
  else if (CurPageID = PaginaQue.ID) and (Marcada(Ques) = 2) then
  begin
    Result := False;
    if Exec(Desinstalador, '', '', SW_SHOWNORMAL, ewNoWait, Codigo) then
    begin
      SinPreguntar := True;
      WizardForm.Close;
    end;
  end;
end;

procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  Confirm := Confirm and not SinPreguntar;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = PaginaPC.ID then
    AlElegirPerfil(nil)   { según los discos que haya elegido recién }
  else if (CurPageID = wpSelectTasks) and YaEstaba and not TareasPuestas then
  begin
    TareasPuestas := True;   { al actualizar, empieza por lo que ya tiene }
    if not TeniaAcceso then
      WizardSelectTasks('!escritorio');
    if not TeniaInicio then
      WizardSelectTasks('!inicio');
  end
  else if (CurPageID = wpFinished) and Incompleto then
  begin
    WizardForm.FinishedHeadingLabel.Caption := 'Ya casi está';
    WizardForm.FinishedLabel.Caption := 'El programa quedó instalado, pero falta descargar una parte.' + #13#10#13#10 +
      'Al abrirme te lo recuerdo: con un clic sigo desde donde quedó.';
    WizardForm.FinishedLabel.AdjustHeight;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine;
  if Repara then
    Result := Result + 'Reparar:' + NewLine + Space + 'Copiar el programa de nuevo y comprobar cada pieza'
  else
  begin
    Result := Result + 'Modelos:' + NewLine + Space + DeLaPC(Elegido, 'titulo') + NewLine + Space + 'En ' + ParaModelos + NewLine + Space;
    if Falta and not Ahora.Checked then
      Result := Result + 'Se descargan después'
    else
      Result := Result + DeLaPC(Elegido, 'descarga');
    if MemoTasksInfo <> '' then
      Result := Result + NewLine + NewLine + MemoTasksInfo;
  end;
end;

{ ---------- Instalar ---------- }

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
  Carpeta: String;
begin
  Carpeta := RemoveBackslashUnlessRoot(WizardDirValue);
  if Vieja <> '' then
    Carpeta := Vieja;
  if Desde <> '' then
    Carpeta := Desde;
  { Lo cierra el programa nuevo, que sabe hablarle al que está abierto }
  if not Exec(ExpandConstant('{tmp}') + '\{app}\ORION.exe', '--cerrar --carpeta "' + Carpeta + '"', '', SW_HIDE,
    ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
    Result := 'ORION sigue abierto y no contesta. Ciérralo desde el Administrador de tareas (Ctrl + Mayús + Esc). Después toca Atrás y otra vez Instalar.';
end;

function PonerAcceso: Boolean;
begin
  { En una actualización sin preguntas, si había quitado el acceso no se lo vuelve a poner }
  Result := not (WizardSilent and YaEstaba) or TeniaAcceso;
end;

procedure PonerInicio;
var
  Va: Boolean;
begin
  Va := WizardIsTaskSelected('inicio');
  if WizardSilent and YaEstaba then
    Va := TeniaInicio;   { manda lo que haya elegido en Ajustes }
  if Va then
    RegWriteStringValue(HKCU, RUN, '{#Nombre}', '"' + Instalado + '"')
  else if SeAbreConWindows('{#Nombre}', Instalado) then
    RegDeleteValue(HKCU, RUN, '{#Nombre}');
end;

procedure SacarJarvis;   { solo lo que había puesto su instalador }
begin
  if SeAbreConWindows('{#Viejo}', Vieja + '\Jarvis.exe') then
    RegDeleteValue(HKCU, RUN, '{#Viejo}');
  DeleteFile(ExpandConstant('{userdesktop}\{#Viejo}.lnk'));
  DeleteFile(ExpandConstant('{userprograms}\{#Viejo}.lnk'));
  DelTree(Vieja + '\_internal', True, True, True);
  DelTree(Vieja + '\unins0*.*', False, True, False);
  DeleteFile(Vieja + '\Jarvis.exe');
  RemoveDir(Vieja);   { solo si quedó vacía }
end;

procedure SacarLaDeAntes;   { ORION se mudó: en la carpeta de antes queda solo lo que no puso él }
begin
  DelTree(Desde + '\_internal', True, True, True);
  DelTree(Desde + '\unins0*.*', False, True, False);
  DeleteFile(Desde + '\ORION.exe');
  RemoveDir(Desde);
end;

function Mirar(Clave: String): String;
begin
  Result := GetIniString('orion', Clave, '', ExpandConstant('{tmp}\estado.ini'));
end;

function UnIntento(Como: String): String;   { «listo», «cancelado» o qué falló }
var
  Codigo, Callado: Integer;
begin
  DeleteFile(ExpandConstant('{tmp}\estado.ini'));
  DeleteFile(ExpandConstant('{tmp}\estado.cancelar'));
  BotonDespues.Caption := 'Terminar después';
  BotonDespues.Enabled := True;
  if not Exec(Instalado, '--preparar --estado "' + ExpandConstant('{tmp}\estado.ini') + '"' + Como, '', SW_HIDE, ewNoWait, Codigo) then
  begin
    Result := 'Windows no dejó abrir el programa: ' + SysErrorMessage(Codigo);
    Exit;
  end;
  Callado := 0;
  repeat
    Sleep(100);
    Preparando.SetText(Mirar('paso'), Mirar('detalle'));
    Preparando.SetProgress(StrToIntDef(Mirar('total'), 0), 1000);
    if CheckForMutexes('OrionPreparando') then   { existe mientras el programa trabaja }
      Callado := 0
    else
      Callado := Callado + 1;
    Result := Mirar('estado');
  until (Result = 'listo') or (Result = 'cancelado') or (Result = 'error') or (Callado > 300);
  if Result = 'error' then
    Result := Mirar('error')
  else if (Result <> 'listo') and (Result <> 'cancelado') then
    Result := 'el programa se cerró antes de terminar';
end;

function Intentar(Titulo, Como: String): Boolean;   { insiste mientras el usuario quiera }
var
  Que: String;
begin
  Preparando.Show;
  try
    repeat
      Que := UnIntento(Como);
      Log('Preparar' + Como + ': ' + Que);
      if (Que = 'listo') or (Que = 'cancelado') then
        Break;
    until SuppressibleTaskDialogMsgBox(Titulo, Uppercase(Copy(Que, 1, 1)) + Copy(Que, 2, Length(Que)) + '.', mbError, MB_RETRYCANCEL, ['Reintentar', 'Seguir después'], 0, IDCANCEL) <> IDRETRY;
    Result := Que = 'listo';
  finally
    Preparando.Hide;
  end;
end;

procedure Preparar;
var
  Como: String;
  Codigo: Integer;
begin
  if MudaModelos and not Repara then   { antes de bajar nada, para que ya vaya ahí. Si no se puede, siguen donde estaban }
    Intentar('No pude guardar los modelos en esa carpeta. Siguen en la de antes', ' --modelos-en "' + ParaModelos + '"');
  if WizardSilent and YaEstaba and (ExpandConstant('{param:PERFIL|}') = '') then
    Exit;   { una actualización pedida desde ORION: no descarga nada que no le hayan pedido }
  Como := '';
  if Repara then
    Como := ' --reparar'
  else if Elegido <> 'actual' then
    Como := ' --perfil ' + Elegido;

  if not Repara then
  begin
    if Falta and not Ahora.Checked then
      Incompleto := True;
    if Incompleto or (YaEstaba and not Falta) then
    begin
      if Como <> '' then
        Exec(Instalado, '--elegir' + Como, '', SW_HIDE, ewWaitUntilTerminated, Codigo);
      Exit;
    end;
  end;

  Incompleto := not Intentar('No pude terminar de preparar todo', Como);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Copia: String;
  Codigo: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    if Vieja <> '' then
    begin
      Exec(Instalado, '--mudar', '', SW_HIDE, ewWaitUntilTerminated, Codigo);   { si no puede ahora, los pasa al abrirse }
      Log('Los datos de Jarvis: ' + IntToStr(Codigo));
      SacarJarvis;
    end;
    if Desde <> '' then
      SacarLaDeAntes;
    ForceDirectories(Datos + '\instaladores');
    SaveStringToFile(Datos + '\arranque_configurado', '', False);   { que el programa no active solo el inicio con Windows }
    PonerInicio;
    if EsNueva and not WizardIsTaskSelected('internet') then
      Exec(Instalado, '--sin-internet-solo', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
    Copia := Datos + '\instaladores\ORION-Setup-{#Version}.exe';   { para poder volver a esta versión }
    if CompareText(ExpandConstant('{srcexe}'), Copia) <> 0 then
      CopyFile(ExpandConstant('{srcexe}'), Copia, False);
    Preparar;
  end
  else if (CurStep = ssDone) and WizardSilent and (ExpandConstant('{param:ABRIR|0}') = '1') then
    Exec(Instalado, '', '', SW_SHOWNORMAL, ewNoWait, Codigo);
end;

function GetCustomSetupExitCode: Integer;
begin
  if Incompleto then
    Result := 10
  else
    Result := 0;
end;

{ ---------- Desinstalar ---------- }

function Tilde(Ventana: TSetupForm; Texto, Detalle: String; var Y: Integer): TNewCheckBox;
var
  T: TNewStaticText;
begin
  Result := TNewCheckBox.Create(Ventana);
  Result.Parent := Ventana;
  Result.SetBounds(ScaleX(16), Y, Ventana.ClientWidth - ScaleX(32), ScaleY(19));
  Result.Caption := Texto;
  T := TNewStaticText.Create(Ventana);
  T.Parent := Ventana;
  T.AutoSize := False;
  T.WordWrap := True;
  T.SetBounds(ScaleX(34), Y + ScaleY(20), Ventana.ClientWidth - ScaleX(50), ScaleY(15));
  T.StyleElements := [seClient, seBorder];
  T.Font.Color := SUAVE;
  T.Caption := Detalle;
  T.AdjustHeight;
  Y := T.Top + T.Height + ScaleY(12);
end;

function Boton(Ventana: TSetupForm; Texto: String; Derecha, Contesta: Integer): TNewButton;
begin
  Result := TNewButton.Create(Ventana);
  Result.Parent := Ventana;
  Result.Caption := Texto;
  Result.SetBounds(Ventana.ClientWidth - ScaleX(Derecha), Ventana.ClientHeight - ScaleY(39), ScaleX(100), ScaleY(25));
  Result.ModalResult := Contesta;
end;

procedure Preguntar;
var
  Ventana: TSetupForm;
  ConDatos, ConModelos: TNewCheckBox;
  Y: Integer;
begin
  BorrarDatos := ExpandConstant('{param:BORRARDATOS|0}') = '1';
  BorrarModelos := ExpandConstant('{param:BORRARMODELOS|0}') = '1';
  if UninstallSilent then
    Exit;
  Ventana := CreateCustomForm(430, 215, False, True);
  try
    Ventana.Caption := 'Desinstalar {#Nombre}';
    Y := ScaleY(16);
    ConDatos := Tilde(Ventana, 'Borrar también lo que sé de ti', 'Recuerdos, charlas, rutinas, ajustes, contraseñas y copias de seguridad. Si no lo borras, sigue ahí cuando vuelvas a instalarme.', Y);
    ConModelos := Tilde(Ventana, 'Borrar también los modelos', 'Ocupan varios GB. Si otro programa los usa con Ollama, también se queda sin ellos.', Y);
    Boton(Ventana, 'Desinstalar', 224, mrOk).Default := True;
    Boton(Ventana, 'Cancelar', 116, mrCancel).Cancel := True;
    if Ventana.ShowModal <> mrOk then
      Abort;   { todavía no se borró nada }
    BorrarDatos := ConDatos.Checked;
    BorrarModelos := ConModelos.Checked;
  finally
    Ventana.Free;
  end;
end;

procedure LimpiarDatos;
var
  Donde: String;
begin
  Donde := Datos + '\';
  { Lo que se vuelve a bajar o a crear solo }
  DelTree(Donde + 'oido', True, True, True);
  DelTree(Donde + 'descargas', True, True, True);
  DelTree(Donde + 'instaladores', True, True, True);
  DelTree(Donde + 'ventana', True, True, True);
  DelTree(Donde + 'navegador', True, True, True);
  DelTree(Donde + 'modelo', True, True, True);
  DelTree(Donde + 'entrenador', True, True, True);
  DelTree(Donde + 'programas', True, True, True);
  DeleteFile(Donde + 'sesion.json');
  DeleteFile(Donde + 'arranque_configurado');
  if BorrarDatos then
  begin
    DelTree(Donde + 'proyectos', True, True, True);
    DelTree(Donde + 'respaldos', True, True, True);
    DelTree(Donde + 'extensiones', True, True, True);
    DelTree(Donde + 'laboratorio', True, True, True);
    DelTree(Donde + 'mejoras', True, True, True);
    DelTree(Donde + 'propio', True, True, True);
    DelTree(Donde + 'taller', True, True, True);
    DelTree(Donde + 'skills', True, True, True);
    DelTree(Donde + 'conectores', True, True, True);
    DelTree(Donde + 'ias', True, True, True);
    DelTree(Donde + 'modelos', True, True, True);
    DelTree(Donde + 'orion*.db*', False, True, False);
    DelTree(Donde + 'datos*.json', False, True, False);
    DelTree(Donde + 'errores.log*', False, True, False);
    DelTree(Donde + '*.danado', False, True, False);   { un archivo de ajustes que no se pudo leer y se apartó }
    DeleteFile(Donde + 'orion-respaldo.tmp');
    DeleteFile(Donde + 'config.json');
    DeleteFile(Donde + 'mudanza.json');
    DeleteFile(Donde + 'permisos.json');
    DeleteFile(Donde + 'claves.env');
    DeleteFile(Donde + 'caida.log');
    RemoveDir(Datos);   { solo si quedó vacía }
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Programa: String;
  Codigo: Integer;
begin
  Programa := ExpandConstant('{app}\ORION.exe');
  if CurUninstallStep = usUninstall then
  begin
    Preguntar;
    while FileExists(Programa) and Exec(Programa, '--cerrar --carpeta "' + ExpandConstant('{app}') + '"', '', SW_HIDE, ewWaitUntilTerminated, Codigo) and (Codigo <> 0) do
      if SuppressibleMsgBox('ORION sigue abierto y no contesta. Ciérralo desde el Administrador de tareas (Ctrl + Mayús + Esc).', mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
        Abort;
    if BorrarModelos then
    begin
      UninstallProgressForm.StatusLabel.Caption := 'Borrando los modelos.';
      UninstallProgressForm.Update;
      Exec(Programa, '--quitar-modelos', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
    end
    else if BorrarDatos then   { los que no son de Ollama no los usa nadie más, y pueden estar en otro disco }
      Exec(Programa, '--quitar-los-mios', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
    if BorrarDatos then
      Exec(Programa, '--quitar-claves', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
    if SeAbreConWindows('{#Nombre}', Programa) then
      RegDeleteValue(HKCU, RUN, '{#Nombre}');
  end
  else if CurUninstallStep = usPostUninstall then
    LimpiarDatos;
end;
