# Instala el servidor de voz RVC de Claudia en rvc\venv.
# No toca el disco C: los temporales y la cache de pip van a rvc\tmp y rvc\pipcache.
# Requiere Python 3.10-3.12 en el PATH (python o py -3) y, para la voz, una GPU NVIDIA con CUDA 12.1
# (sin GPU tambien instala, pero convierte en CPU muy lento).
$ErrorActionPreference = 'Continue'
$rvc = $PSScriptRoot                                   # carpeta rvc
$venv = Join-Path $rvc 'venv'
$py = Join-Path $venv 'Scripts\python.exe'
$tmp = Join-Path $rvc 'tmp'
New-Item -ItemType Directory -Force $tmp, (Join-Path $rvc 'pipcache'), (Join-Path $rvc 'modelos') | Out-Null
$env:TMP = $tmp; $env:TEMP = $tmp; $env:PIP_CACHE_DIR = Join-Path $rvc 'pipcache'
$env:HF_HOME = Join-Path $rvc 'hf'; $env:TORCH_HOME = Join-Path $rvc 'torch'

# --- 1) crear rvc\venv si no existe ---
if (-not (Test-Path $py)) {
    $base = (Get-Command python -ErrorAction SilentlyContinue).Source
    if ($base) {
        & $base -m venv $venv
    } else {
        $py3 = (Get-Command py -ErrorAction SilentlyContinue).Source
        if ($py3) { & $py3 -3 -m venv $venv }
    }
}
if (-not (Test-Path $py)) {
    Write-Host "No pude crear rvc\venv. Instala Python 3.10-3.12 (python.org) y volve a correr instalar.ps1." -ForegroundColor Red
    exit 1
}

function Pip([string[]]$a) {
    $p = Start-Process $py -ArgumentList (@('-m', 'pip', 'install', '--default-timeout=120', '--retries', '10', '--no-cache-dir') + $a) -NoNewWindow -PassThru
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    $p.WaitForExit()
    "pip $($a -join ' ') -> codigo $($p.ExitCode)"
}

& $py -m pip install --upgrade pip setuptools wheel

# --- 2) todo lo que importan los .py de rvc ---
# torch con CUDA 12.1 (si no hay GPU, cambia cu121 por cpu en la linea de abajo)
Pip @('torch', 'torchaudio', 'torchvision', '--index-url', 'https://download.pytorch.org/whl/cu121')
# infer-rvc-python y sus dependencias (pyworld sin fijar version para usar una ya compilada)
Pip @('infer-rvc-python', '--no-deps')
Pip @('--only-binary', 'pyworld,faiss-cpu,praat-parselmouth,soxr', 'pyworld', 'faiss-cpu==1.10.0', 'praat-parselmouth>=0.4.2',
      'soxr==1.1.0', 'librosa', 'soundfile', 'scipy', 'torchcrepe==0.0.20', 'transformers', 'typeguard==4.2.0',
      'ffmpeg-python', 'numpy<2.3')
# utilidades del canto y la separacion (buscar_cancion, cantar, separar_kim)
Pip @('yt-dlp', 'ytmusicapi', 'rapidfuzz', 'demucs', 'imageio-ffmpeg')
# separador Mel-Band RoFormer (opcional; si falla, el canto separa con demucs)
Pip @('audio-separator', '--no-deps')
Pip @('onnxruntime')

# --- 3) comprobar que TODO importa ---
& $py -c "import torch, torchaudio, numpy, scipy, librosa, soundfile, infer_rvc_python; print('torch', torch.__version__, 'cuda', torch.cuda.is_available()); print('RVC OK')"
& $py -c "import yt_dlp, ytmusicapi, rapidfuzz, demucs, imageio_ffmpeg; print('canto OK')"

# --- 4) bajar lo publico necesario (HuBERT de RVC; el primer uso baja tambien RMVPE) ---
try {
    & $py -m pip install --upgrade huggingface_hub
    & $py -c "from huggingface_hub import snapshot_download; snapshot_download('r3gm/hubert_base'); print('HuBERT OK')"
} catch {
    "Aviso: no pude bajar HuBERT ahora; se baja solo en el primer uso (necesita internet)."
}

Remove-Item "$tmp\*" -Recurse -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "Listo. Falta tu voz:" -ForegroundColor Green
Write-Host "  Pon tu modelo RVC en: $rvc\modelos\claudia.pth   (y, si tienes, claudia.index al lado)"
Write-Host "  Solo usa un modelo que tengas derecho a usar (ver rvc\LEEME.md)."
Write-Host "FIN"
