# OpenClaw Desktop App

Local Tkinter control app for the OpenClaw Employee Activity Agent.

## Setup

```powershell
cd desktop
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Verify Tkinter is available:

```powershell
python -m tkinter
```

## Run

```powershell
python -m oc_desktop
```

## Test

```powershell
pytest
```
