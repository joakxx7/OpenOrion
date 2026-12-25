# Ventana de prueba con los controles más comunes. La usan las pruebas; no toca nada de la PC.
param([string]$Titulo = 'Formulario de prueba de ORION')
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$f = New-Object System.Windows.Forms.Form
$f.Text = $Titulo
$f.ClientSize = New-Object System.Drawing.Size(420, 330)
$f.StartPosition = 'Manual'
$f.Location = New-Object System.Drawing.Point(120, 120)

function Agregar($clase, $nombre, $texto, $y, $ancho = 300) {
    $c = New-Object "System.Windows.Forms.$clase"
    $c.Name = $nombre
    if ($clase -in 'TextBox', 'ComboBox') { $c.AccessibleName = $texto } else { $c.Text = $texto }
    $c.Location = New-Object System.Drawing.Point(20, $y)
    $c.Width = $ancho
    $f.Controls.Add($c)
    $c
}
$nombre = Agregar TextBox nombre 'Nombre' 20
$clave = Agregar TextBox clave 'Clave' 55
$clave.UseSystemPasswordChar = $true
$casilla = Agregar CheckBox avisos 'Recibir avisos' 90
$ciudad = Agregar ComboBox ciudad 'Ciudad' 125
$ciudad.DropDownStyle = 'DropDownList'
[void]$ciudad.Items.AddRange(@('Rosario', 'Mendoza', 'Salta'))
$guardar = Agregar Button guardar 'Guardar' 165 120
$enviar = Agregar Button enviar 'Enviar mensaje' 200 120
$estado = Agregar Label estado 'Sin cambios' 240
$nombre.TabIndex = 0
$guardar.Add_Click({ $estado.Text = "Guardado: $($nombre.Text), $($ciudad.Text), avisos $($casilla.Checked)" })
$enviar.Add_Click({ $estado.Text = 'Mensaje enviado' })
[System.Windows.Forms.Application]::Run($f)
