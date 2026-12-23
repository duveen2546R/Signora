Add-Type -AssemblyName System.Drawing

$out = Join-Path $PSScriptRoot '..\docs\architecture-phase2-youtube-subtitle-signing.jpg'
$bitmap = [System.Drawing.Bitmap]::new(3600, 4400)
$g = [System.Drawing.Graphics]::FromImage($bitmap)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.Clear([System.Drawing.Color]::White)
$g.ScaleTransform(2, 2)

$ink = [System.Drawing.Color]::FromArgb(28, 28, 28)
$gray = [System.Drawing.Color]::FromArgb(245, 245, 245)
$black = [System.Drawing.Pen]::new($ink, 2)
$dash = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(80, 80, 80), 2)
$dash.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash
$title = [System.Drawing.Font]::new('Arial', 17, [System.Drawing.FontStyle]::Bold)
$head = [System.Drawing.Font]::new('Arial', 13, [System.Drawing.FontStyle]::Bold)
$body = [System.Drawing.Font]::new('Arial', 10)
$layer = [System.Drawing.Font]::new('Arial', 10, [System.Drawing.FontStyle]::Bold)
$fmt = [System.Drawing.StringFormat]::new()
$fmt.Alignment = [System.Drawing.StringAlignment]::Center
$fmt.LineAlignment = [System.Drawing.StringAlignment]::Center
$left = [System.Drawing.StringFormat]::new()
$left.Alignment = [System.Drawing.StringAlignment]::Near
$left.LineAlignment = [System.Drawing.StringAlignment]::Center

function Txt([string]$s, [System.Drawing.Font]$f, [float]$x, [float]$y, [float]$w, [float]$h, [System.Drawing.StringFormat]$form = $fmt) {
  $script:g.DrawString($s, $f, [System.Drawing.Brushes]::Black, [System.Drawing.RectangleF]::new($x,$y,$w,$h), $form)
}
function Box([float]$x,[float]$y,[float]$w,[float]$h,[string]$heading,[string]$detail='',[bool]$fill=$false,[bool]$dashed=$false) {
  if ($fill) { $brush = [System.Drawing.SolidBrush]::new($script:gray); $script:g.FillRectangle($brush,$x,$y,$w,$h); $brush.Dispose() }
  $pen = if ($dashed) { $script:dash } else { $script:black }
  $script:g.DrawRectangle($pen,$x,$y,$w,$h)
  Txt $heading $script:head $x ($y+10) $w 27
  if ($detail) { Txt $detail $script:body ($x+6) ($y+42) ($w-12) ($h-48) }
}
function DiagramGroup([float]$x,[float]$y,[float]$w,[float]$h) { $script:g.DrawRectangle($script:dash,$x,$y,$w,$h) }
function Arrow([float]$x1,[float]$y1,[float]$x2,[float]$y2,[bool]$dashed=$false) {
  $p = if ($dashed) { [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(50,50,50),2) } else { [System.Drawing.Pen]::new([System.Drawing.Color]::Black,2) }
  if ($dashed) { $p.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash }
  $p.CustomEndCap = [System.Drawing.Drawing2D.AdjustableArrowCap]::new(5,6,$true)
  $script:g.DrawLine($p,$x1,$y1,$x2,$y2); $p.Dispose()
}

Txt '1. SIGNING & AVATAR' $title 55 22 560 42
Txt '2. YOUTUBE SUBTITLE SIGNING' $title 650 22 500 42
Txt '3. MOTION-CAPTURE VALIDATION' $title 1160 22 590 42

Txt 'INPUTS' $layer 10 115 45 70
Txt 'BROWSER' $layer 10 410 45 90
Txt 'SERVER' $layer 10 905 45 90
Txt 'BACKEND SERVICES' $layer 10 1290 45 190
Txt 'DATA & MODELS' $layer 10 1930 45 140

# Inputs
Box 80 90 250 100 'Rokoko suit FBX' "Mixamo skeleton, 60 fps`nbody, hands, face"
Box 370 90 210 100 'Unity 6 project' "avatar tracking project`nWebGL build"
Box 650 90 500 100 'YouTube video and subtitle source' "YouTube URL; SRT or WebVTT; bundled`nor YouTube timed captions"
Box 1190 90 260 100 'Two-phone videos' "front + side of`none performance"
Box 1490 90 240 100 'Suit FBX of the take' "from the same`nperformance"

# Browser
DiagramGroup 60 230 1680 630
Box 85 275 165 75 'Capture' 'upload, phases'
Box 270 275 165 75 'Sign' 'typed signing'
Box 455 275 185 75 'Watch' 'video + subtitles'
Box 85 395 555 80 'Avatar stage and frame player' 'calibration and frame timing' $true
Box 85 515 555 85 'Unity WebGL avatar' 'receiver, filter, then body, hand, head and face motion' $true
Box 650 275 500 80 'Watch page or YouTube extension' 'subtitle source selection and plan progress'
Box 650 395 500 85 'Caption timeline and signing overlay' 'current caption, glosses, coverage and sync status'
Box 650 520 500 100 'YouTube sign scheduler' 'play, pause, seek, buffering, advertisement and overrun policies'
Box 1190 275 540 75 'Analysis page' 'upload takes, job status, figures and reports'
Arrow 205 190 205 275; Arrow 475 190 475 515; Arrow 168 350 168 395; Arrow 352 350 352 395; Arrow 547 350 547 395; Arrow 362 475 362 515
Arrow 900 190 900 275; Arrow 900 355 900 395; Arrow 900 480 900 520; Arrow 650 570 640 570
Arrow 1320 190 1320 275; Arrow 1610 190 1610 275

# Server gateway
Box 60 920 570 90 'Capture, sign library and avatar APIs' 'FBX upload, motion, calibration and sign playback' $true
Box 650 920 500 90 'Video signing API' 'video plans, subtitle units, progress and motion artifacts' $true
Box 1190 920 550 90 'Motion analysis API' 'start a job, follow progress and get results' $true
Arrow 168 600 168 920; Arrow 900 620 900 920; Arrow 1460 350 1460 920

# Service column 1
Box 80 1090 260 95 'Ingest' 'reads FBX file, phase segmentation, QC'
Box 380 1090 260 95 'Phase editing' 'adjust sign boundaries'
Box 80 1230 260 90 'Translate' 'meaning to canonical clips'
Box 380 1230 260 90 'Compose' 'blend clips into one continuous track'
Arrow 210 1010 210 1090; Arrow 510 1010 510 1090; Arrow 210 1185 210 1230; Arrow 510 1185 510 1230; Arrow 340 1275 380 1275

# Updated column 2
Box 650 1080 500 95 'Subtitle parser and normaliser' 'SRT, WebVTT, JSON3 or XML to clean timed caption units'
Box 650 1210 500 95 'Caption-to-sign resolution' 'phrase and gloss lookup; controlled fingerspelling or unsupported-unit status'
Box 650 1340 500 95 'Video signing plan generation' 'asynchronous units, progress, coverage and stale-plan detection'
Box 650 1470 500 95 'Caption motion composition' 'saved Sign intervals + bounded transitions; compressed unit-motion artifacts'
Arrow 900 1010 900 1080; Arrow 900 1175 900 1210; Arrow 900 1305 900 1340; Arrow 900 1435 900 1470; Arrow 650 1518 640 1518

# Validation column - retained
DiagramGroup 1185 1080 550 670
Box 1210 1110 500 70 'Input quality checks' 'videos, frame rate, FBX, still hold'
Box 1210 1220 235 80 'Video keypoints' 'RTMW + YOLOX, SynthPose'
Box 1475 1220 235 80 'FBX motion' ''
Box 1210 1340 500 70 'Multiview 3D' 'sync, self-calibration, triangulation, filtering'
Box 1210 1450 235 75 'Measures' 'angles, fingers, timing'
Box 1475 1450 235 75 'HaMeR hand model' 'runs as its own process' $false $true
Box 1210 1570 500 85 'Equivalence test' 'statistics against pre-fixed pass and fail margins; similarity score' $true
Box 1210 1690 500 65 'Report and figures' ''
Arrow 1460 1010 1460 1110; Arrow 1327 1180 1327 1220; Arrow 1592 1180 1592 1220; Arrow 1327 1300 1327 1340; Arrow 1592 1300 1592 1340; Arrow 1460 1410 1460 1450; Arrow 1460 1525 1460 1570; Arrow 1460 1655 1460 1690

# Data
Box 80 1880 260 145 'SQLite database' 'vocabulary, sign recordings, avatar settings, imports, video plans' $true
Box 380 1880 260 145 'Motion files' 'uploaded FBX files, motion JSON, sign motion, transitions and video plans' $true
Box 650 1880 500 145 'Video plan data' 'subtitle hash, caption units, glosses, coverage, issues and compressed motion per playable unit' $true
Box 1210 1880 235 145 'Analysis data' 'jobs and reports; saved video keypoints; pass and fail margins' $true
Box 1475 1880 235 145 'Model weights' 'RTMW, YOLOX, SynthPose, HaMeR + MANO' $true
Arrow 210 1320 210 1880; Arrow 510 1320 510 1880; Arrow 900 1565 900 1880; Arrow 1327 1755 1327 1880; Arrow 1592 1880 1592 1755 $true

Arrow 90 2120 145 2120; Txt 'data flow' $body 160 2105 100 30 $left
Arrow 360 2120 415 2120 $true; Txt 'feedback or loading' $body 430 2105 150 30 $left
Box 700 2100 50 30 '' '' $false $true; Txt 'separate process or external service' $body 770 2105 280 30 $left
Box 1200 2100 50 30 '' '' $true; Txt 'local storage and models' $body 1270 2105 230 30 $left

$encoder = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$params = [System.Drawing.Imaging.EncoderParameters]::new(1)
$params.Param[0] = [System.Drawing.Imaging.EncoderParameter]::new([System.Drawing.Imaging.Encoder]::Quality, [long]95)
$bitmap.Save($out, $encoder, $params)
$params.Dispose(); $bitmap.Dispose(); $g.Dispose()
Write-Output $out
