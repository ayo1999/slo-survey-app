# SLO Survey Web App (Flask)

A small web app to collect and manage "Sertifikasi Layak Operasi" survey data.
- Form input + file upload (photo/pdf)
- Rekap + filter + export Excel
- Simple login (single admin password)
- Edit & delete records
- One-click deploy on Render using `render.yaml` (Docker)

## Quick Start (No local Python needed)
1. Create a **GitHub repo** (empty).
2. Upload all files from this folder (use GitHub web UI: *Add file → Upload files*).
3. Go to **render.com** → New → **Blueprint** → connect your repo.
4. It will detect `render.yaml`. Set environment variable:
   - `SLO_ADMIN_PASSWORD` → your admin password
   - `SECRET_KEY` → a random long string
5. Click **Deploy**. After done, open the URL provided by Render.

## Local dev (optional)
```
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:5000
```
Login route: `/login` with password from env `SLO_ADMIN_PASSWORD`.
