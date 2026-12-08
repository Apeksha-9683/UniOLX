# UniOLX — Setup & Run

## Prerequisites

Make sure you have the following installed:

- Python 3.13
- Node.js 22.12 or newer
- npm

## 1. Extract the project

Extract the ZIP file and open the `UniOLX-main` folder in VS Code. Open a CMD terminal inside the project directory.

## 2. Backend setup

Create and activate the Python virtual environment:

```cmd
python -m venv .venv
.venv\Scripts\activate
```

Install the required Python dependencies:

```cmd
python -m pip install -r backend\requirements.txt
```

## 3. Frontend setup

Install the required Node.js dependencies:

```cmd
npm ci --legacy-peer-deps
```

Build the frontend:

```cmd
npm run build
```

## 4. Run the application

```cmd
python -m uvicorn backend.app.production:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser.

## 5. Running the project again

After the initial setup, simply run:

```cmd
.venv\Scripts\activate
python -m uvicorn backend.app.production:app --host 127.0.0.1 --port 8000
```

## Important Notes

- The `.env` file contains the required shared credentials. Do not modify or share it publicly.
- Do not initialize, reset or seed the database.
- Everyone uses the same Supabase database.
- No separate frontend server is required.
- Run `npm run build` again only after modifying frontend files.
- Press `Ctrl + C` to stop the application.