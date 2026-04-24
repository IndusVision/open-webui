# Generates "OI" icon assets (PNG + SVG + ICO) used by Open WebUI splash/sidebar/favicon.
# This script intentionally keeps the same filenames and pixel dimensions to avoid layout changes.

$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms | Out-Null

function New-RoundedRectPath {
  param(
    [System.Drawing.RectangleF] $Rect,
    [float] $Radius
  )

  $path = New-Object System.Drawing.Drawing2D.GraphicsPath
  if ($Radius -le 0) {
    $path.AddRectangle($Rect)
    return $path
  }

  $d = [float](2.0 * $Radius)
  $arc = New-Object System.Drawing.RectangleF($Rect.X, $Rect.Y, $d, $d)

  $path.AddArc($arc, 180.0, 90.0) | Out-Null
  $arc.X = $Rect.Right - $d
  $path.AddArc($arc, 270.0, 90.0) | Out-Null
  $arc.Y = $Rect.Bottom - $d
  $path.AddArc($arc, 0.0, 90.0) | Out-Null
  $arc.X = $Rect.X
  $path.AddArc($arc, 90.0, 90.0) | Out-Null
  $path.CloseFigure() | Out-Null
  return $path
}

function New-OiBitmap {
  param(
    [int] $Size
  )

  $bmp = New-Object System.Drawing.Bitmap $Size, $Size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  try {
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
    $g.Clear([System.Drawing.Color]::Transparent)

    function f([double] $v) { return [float]$v }
    function clampi([int] $v, [int] $min) { if ($v -lt $min) { return $min } return $v }

    # White circle with a subtle border so it still reads on white backgrounds.
    $circleR = f(0.42 * $Size)
    $circleStroke = clampi ([int][math]::Round(0.01 * $Size)) 1
    $circleRect = New-Object System.Drawing.RectangleF(
      (f($Size/2.0) - $circleR),
      (f($Size/2.0) - $circleR),
      (f(2.0 * $circleR)),
      (f(2.0 * $circleR))
    )

    $circleFill = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255, 255, 255, 255))
    $circlePen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(255, 230, 230, 230)), $circleStroke
    try {
      $g.FillEllipse($circleFill, $circleRect)
      $g.DrawEllipse($circlePen, $circleRect)
    } finally {
      $circleFill.Dispose()
      $circlePen.Dispose()
    }

    # "O" ring + "I" bar. Use geometry so it renders consistently without fonts.
    $oOuterR = f(0.16 * $Size)
    $oStroke = f([math]::Max(1.0, 0.055 * $Size))
    $iW = f(0.06 * $Size)
    $iH = f(0.34 * $Size)
    $gap = f(0.06 * $Size)

    $groupW = f(2.0 * $oOuterR + $gap + $iW)
    $startX = f(($Size - $groupW) / 2.0)
    $centerY = f($Size / 2.0)

    $oCx = f($startX + $oOuterR)
    $oCy = $centerY

    $oRect = New-Object System.Drawing.RectangleF(
      (f($oCx - $oOuterR)),
      (f($oCy - $oOuterR)),
      (f(2.0 * $oOuterR)),
      (f(2.0 * $oOuterR))
    )

    $pen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(255, 0, 0, 0)), $oStroke
    try {
      $pen.Alignment = [System.Drawing.Drawing2D.PenAlignment]::Center
      $pen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
      $pen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
      $g.DrawEllipse($pen, $oRect)
    } finally {
      $pen.Dispose()
    }

    $iX = f($startX + 2.0 * $oOuterR + $gap)
    $iY = f($centerY - ($iH / 2.0))
    $iRect = New-Object System.Drawing.RectangleF($iX, $iY, $iW, $iH)
    $iRadius = f([math]::Max(1.0, 0.25 * $iW))

    $iBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255, 0, 0, 0))
    try {
      $path = New-RoundedRectPath -Rect $iRect -Radius $iRadius
      try {
        $g.FillPath($iBrush, $path)
      } finally {
        $path.Dispose()
      }
    } finally {
      $iBrush.Dispose()
    }

    return $bmp
  } finally {
    $g.Dispose()
  }
}

function Write-Png {
  param(
    [string] $Path,
    [int] $Size
  )
  $dir = Split-Path -Parent $Path
  if ($dir -and -not (Test-Path $dir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
  }
  $bmp = New-OiBitmap -Size $Size
  try {
    $bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
  } finally {
    $bmp.Dispose()
  }
}

function Write-Ico {
  param(
    [string] $Path,
    [int[]] $Sizes
  )

  $images = @()
  foreach ($s in $Sizes) {
    $bmp = New-OiBitmap -Size $s
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    $images += [pscustomobject]@{ Size = $s; Bytes = $ms.ToArray() }
    $ms.Dispose()
  }

  $count = $images.Count
  $headerSize = 6
  $entrySize = 16
  $offset = $headerSize + ($count * $entrySize)

  $fs = [System.IO.File]::Open($Path, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
  $bw = New-Object System.IO.BinaryWriter($fs)
  try {
    # ICONDIR
    $bw.Write([UInt16]0)   # reserved
    $bw.Write([UInt16]1)   # type = icon
    $bw.Write([UInt16]$count)

    # ICONDIRENTRY table
    foreach ($img in $images) {
      $w = $img.Size
      $h = $img.Size
      $wByte = if ($w -ge 256) { [byte]0 } else { [byte]$w }
      $hByte = if ($h -ge 256) { [byte]0 } else { [byte]$h }
      $bytesInRes = [UInt32]$img.Bytes.Length

      $bw.Write($wByte)
      $bw.Write($hByte)
      $bw.Write([byte]0)       # color count
      $bw.Write([byte]0)       # reserved
      $bw.Write([UInt16]1)     # planes
      $bw.Write([UInt16]32)    # bit count
      $bw.Write($bytesInRes)
      $bw.Write([UInt32]$offset)

      $offset += $img.Bytes.Length
    }

    # image data
    foreach ($img in $images) {
      $bw.Write($img.Bytes)
    }
  } finally {
    $bw.Dispose()
    $fs.Dispose()
  }
}

function Write-FaviconSvg {
  param(
    [string] $Path
  )

  $svg = @'
<svg xmlns="http://www.w3.org/2000/svg" width="500" height="500" viewBox="0 0 500 500">
  <circle cx="250" cy="250" r="210" fill="#ffffff" stroke="#e6e6e6" stroke-width="5"/>
  <circle cx="215" cy="250" r="80" fill="none" stroke="#000000" stroke-width="28" stroke-linecap="round"/>
  <rect x="330" y="165" width="30" height="170" rx="7.5" fill="#000000"/>
</svg>
'@

  $dir = Split-Path -Parent $Path
  if ($dir -and -not (Test-Path $dir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
  }
  Set-Content -Path $Path -Value $svg -Encoding UTF8
}

function Write-AllAssetsToDir {
  param(
    [string] $Dir
  )

  Write-Png -Path (Join-Path $Dir "splash.png") -Size 500
  Write-Png -Path (Join-Path $Dir "splash-dark.png") -Size 500
  Write-Png -Path (Join-Path $Dir "logo.png") -Size 500
  Write-Png -Path (Join-Path $Dir "favicon.png") -Size 500
  if (Test-Path (Join-Path $Dir "favicon-dark.png")) {
    Write-Png -Path (Join-Path $Dir "favicon-dark.png") -Size 500
  }
  Write-Png -Path (Join-Path $Dir "favicon-96x96.png") -Size 96
  Write-Png -Path (Join-Path $Dir "apple-touch-icon.png") -Size 180
  Write-Png -Path (Join-Path $Dir "web-app-manifest-192x192.png") -Size 192
  Write-Png -Path (Join-Path $Dir "web-app-manifest-512x512.png") -Size 512

  Write-FaviconSvg -Path (Join-Path $Dir "favicon.svg")
  Write-Ico -Path (Join-Path $Dir "favicon.ico") -Sizes @(16, 32, 48, 64, 128, 256)
}

$targets = @(
  "open-webui/backend/open_webui/static",
  "open-webui/static/static"
)

foreach ($t in $targets) {
  if (Test-Path $t) {
    Write-AllAssetsToDir -Dir $t
    Write-Host "Updated icon assets in $t"
  }
}

# Also keep the legacy `open-webui/static/favicon.png` in sync if it exists.
$legacyFavicon = "open-webui/static/favicon.png"
if (Test-Path $legacyFavicon) {
  Write-Png -Path $legacyFavicon -Size 500
  Write-Host "Updated $legacyFavicon"
}
