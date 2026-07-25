# PathSense

A project combining backend and frontend components for intelligent path sensing.

## Project Structure

```
PathSense/
├─ backend/
│  ├─ app.py
│  ├─ requirements.txt
│  ├─ models/
│  │  └─ best.pt
│  ├─ utils/
│  │  ├─ audio.py
│  │  └─ decision.py
│  └─ uploads/
│
├─ frontend/
│  ├─ src/
│  ├─ public/
│  └─ (React app)
│
└─ README.md
```

## Getting Started

### Backend
### Backend
- Install dependencies: `pip install -r backend/requirements.txt`
- Run the application (recommended - from project root, Windows PowerShell):

```powershell
cd C:\DOW\PathSense
& .venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn backend.app:app --reload --lifespan off --host 127.0.0.1 --port 8000
```

- Run the application (cmd.exe):

```bat
cd C:\DOW\PathSense
.venv\Scripts\activate.bat
pip install -r backend\requirements.txt
uvicorn backend.app:app --reload --lifespan off --host 127.0.0.1 --port 8000
```

- Quick dev fallback (not recommended for reloads):

```powershell
python backend/app.py
```

### Frontend
- Install dependencies: `npm install`
- Start development server: `npm start`

## License

MIT
