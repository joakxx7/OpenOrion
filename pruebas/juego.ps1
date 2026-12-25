# Un «juego» dibujado a mano: no tiene botones de verdad, así que solo se puede usar mirándolo.
# Al hacerle clic a algo, lo anota en el título de la ventana.
param([string]$Titulo = 'Juego de prueba de ORION')
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object System.Windows.Forms.Form
$f.Text = $Titulo
$f.ClientSize = New-Object System.Drawing.Size(640, 400)
$f.StartPosition = 'Manual'
$f.Location = New-Object System.Drawing.Point(200, 160)
$f.BackColor = [System.Drawing.Color]::FromArgb(24, 28, 48)
$f.FormBorderStyle = 'FixedSingle'
$cosas = @(
    @{ Nombre = 'JUGAR'; Area = New-Object System.Drawing.Rectangle(60, 60, 200, 64); Color = 'ForestGreen'; Forma = 'boton' },
    @{ Nombre = 'TIENDA'; Area = New-Object System.Drawing.Rectangle(380, 60, 200, 64); Color = 'RoyalBlue'; Forma = 'boton' },
    @{ Nombre = 'moneda'; Area = New-Object System.Drawing.Rectangle(100, 230, 90, 90); Color = 'Gold'; Forma = 'circulo' },
    @{ Nombre = 'corazon'; Area = New-Object System.Drawing.Rectangle(500, 280, 60, 60); Color = 'Crimson'; Forma = 'circulo' })
$letra = New-Object System.Drawing.Font('Segoe UI', 18, [System.Drawing.FontStyle]::Bold)
$f.Add_Paint({
    param($origen, $e)
    $e.Graphics.SmoothingMode = 'AntiAlias'
    foreach ($c in $cosas) {
        $pincel = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromName($c.Color))
        if ($c.Forma -eq 'circulo') { $e.Graphics.FillEllipse($pincel, $c.Area) }
        else {
            $e.Graphics.FillRectangle($pincel, $c.Area)
            $medio = New-Object System.Drawing.StringFormat
            $medio.Alignment = $medio.LineAlignment = 'Center'
            $lugar = New-Object System.Drawing.RectangleF($c.Area.X, $c.Area.Y, $c.Area.Width, $c.Area.Height)
            $e.Graphics.DrawString($c.Nombre, $letra, [System.Drawing.Brushes]::White, $lugar, $medio)
        }
    }
    $e.Graphics.DrawString('Nivel 7', $letra, [System.Drawing.Brushes]::White, 270, 350)
})
$f.Add_MouseClick({
    param($origen, $e)
    $tocado = 'nada'
    foreach ($c in $cosas) { if ($c.Area.Contains($e.Location)) { $tocado = $c.Nombre } }
    $f.Text = "${Titulo}: $tocado"
})
[System.Windows.Forms.Application]::Run($f)