# Hudoorak Edge Gateway — read-only Windows inventory
# Compatible with Windows PowerShell 5.1 / PowerShell 7.
# This script does not install packages, modify files, access .env files, or contact the network.

$ErrorActionPreference = "Continue"

Write-Host "=== Hudoorak Edge Gateway: Read-only Environment Inventory ===" -ForegroundColor Cyan
Write-Host ("Collected at: {0}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"))
Write-Host ""

Write-Host "--- Operating system ---" -ForegroundColor Yellow
try {
    Get-CimInstance Win32_OperatingSystem |
        Select-Object Caption, Version, OSArchitecture, LastBootUpTime |
        Format-List
} catch {
    Write-Warning ("Could not read OS details: {0}" -f $_.Exception.Message)
}

Write-Host "--- Hardware ---" -ForegroundColor Yellow
try {
    Get-CimInstance Win32_Processor |
        Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed |
        Format-List
    $computer = Get-CimInstance Win32_ComputerSystem
    [pscustomobject]@{
        TotalPhysicalMemoryGB = [math]::Round($computer.TotalPhysicalMemory / 1GB, 2)
        SystemManufacturer = $computer.Manufacturer
        SystemModel = $computer.Model
    } | Format-List
} catch {
    Write-Warning ("Could not read hardware details: {0}" -f $_.Exception.Message)
}

Write-Host "--- Disk free space ---" -ForegroundColor Yellow
try {
    Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" |
        Select-Object DeviceID,
            @{Name="SizeGB";Expression={[math]::Round($_.Size / 1GB, 2)}},
            @{Name="FreeGB";Expression={[math]::Round($_.FreeSpace / 1GB, 2)}} |
        Format-Table -AutoSize
} catch {
    Write-Warning ("Could not read disk details: {0}" -f $_.Exception.Message)
}

Write-Host "--- Python interpreters ---" -ForegroundColor Yellow
$pythonCandidates = @()
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pythonCommand) {
    $pythonCandidates += $pythonCommand.Source
}

# Include the project's known external virtual environment and a repository-local .venv.
$knownVenvPython = "C:\SmartAttendance-venv\Scripts\python.exe"
$repoVenvPython = Join-Path (Get-Location).Path ".venv\Scripts\python.exe"
foreach ($candidate in @($knownVenvPython, $repoVenvPython)) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $pythonCandidates += $candidate
    }
}

$pythonCandidates = @($pythonCandidates | Select-Object -Unique)
if ($pythonCandidates.Count -eq 0) {
    Write-Warning "No Python interpreter was found on PATH or in the known project virtual-environment locations."
}

$pythonProbe = @"
import sys, platform, importlib, importlib.metadata as metadata
print("executable:", sys.executable)
print("python:", sys.version.replace("\\n", " "))
print("machine:", platform.machine())
print("platform:", platform.platform())
packages = [
    ("insightface", "insightface"),
    ("onnxruntime", "onnxruntime"),
    ("onnxruntime-gpu", "onnxruntime-gpu"),
    ("opencv-python", "opencv-python"),
    ("opencv-contrib-python", "opencv-contrib-python"),
    ("numpy", "numpy"),
    ("SQLAlchemy", "SQLAlchemy"),
]
for label, dist in packages:
    try:
        print(f"{label} version:", metadata.version(dist))
    except metadata.PackageNotFoundError:
        print(f"{label} version: NOT INSTALLED")
for module in ("numpy", "cv2", "onnxruntime", "insightface"):
    try:
        importlib.import_module(module)
        print(f"{module} import: OK")
    except Exception as exc:
        print(f"{module} import: FAILED ({type(exc).__name__}: {exc})")
try:
    ort = importlib.import_module("onnxruntime")
    print("ONNX Runtime providers:", ort.get_available_providers())
except Exception:
    print("ONNX Runtime providers: unavailable")
"@

foreach ($pythonPath in $pythonCandidates) {
    Write-Host ""
    Write-Host ("--- Python environment: {0} ---" -f $pythonPath) -ForegroundColor Yellow
    & $pythonPath --version
    Write-Host "Package and import probe (no model download/load):"
    # Feed the script through stdin to avoid PowerShell 5.1 native-argument quote mangling.
    $pythonProbe | & $pythonPath -
    Write-Host ("Python probe exit code: {0}" -f $LASTEXITCODE)
}

$pyLauncher = Get-Command py -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pyLauncher) {
    Write-Host ""
    Write-Host "--- Python Launcher installations ---" -ForegroundColor Yellow
    & $pyLauncher.Source -0p
}

Write-Host ""
Write-Host "=== End of inventory ===" -ForegroundColor Cyan
Write-Host "No package installation, file modification, model loading, camera capture, or network request was performed."
