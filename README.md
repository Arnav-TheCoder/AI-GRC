# SentinelX AI GRC

SentinelX AI GRC is a prototype platform for organizing AI system assessments. It combines model-package intake and metadata inspection, dataset profiling, an evidence questionnaire, preliminary risk-register generation, framework scoping, and downloadable assessment reports.

> **Project status:** Working local prototype. It is an assessment aid, not a certification tool, legal opinion, or substitute for an independent audit.

## Contents

- [What it does](#what-it-does)
- [Technology stack](#technology-stack)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Run locally on Windows](#run-locally-on-windows)
- [Configuration](#configuration)
- [Using the platform](#using-the-platform)
- [API overview](#api-overview)
- [Security and data handling](#security-and-data-handling)
- [Current limitations](#current-limitations)

## What it does

### Accounts and assessment isolation

- Account registration using full name, email, organization, and password.
- Login using email and password.
- Passwords are stored as PBKDF2-HMAC-SHA256 hashes (310,000 iterations).
- Successful authentication returns a signed bearer token with a 12-hour lifetime.
- Assessment endpoints require authentication. Assessments are associated with their creator, and users can only access their own assessments.

### Model and dataset intake

- Create an assessment with organization, model, intended-use, and deployment-context details.
- Upload a model package as a ZIP file.
- Inspect ZIP metadata, including archive paths and basic archive safety indicators. Uploaded model code is not executed.
- Upload training, validation, and test datasets as CSV files.
- Generate a structural CSV profile. This is not a full data-quality, fairness, or representativeness evaluation.

### Assessment and governance workflow

- Run the preliminary technical assessment and review its findings.
- Complete a persisted, adaptive evidence interview. Answers and evidence references are saved against the assessment.
- Generate targeted follow-up questions when an answer is vague, uncertain or signals a potential risk. Follow-ups are bounded to prevent endless questioning.
- Track answered questions, open questions, generated follow-ups and missing evidence references.
- Generate and review a preliminary risk register across eight AI risk domains.
- Risk scoring uses likelihood and impact values on a 1–5 scale, with a product score from 1–25.
- View framework scope and compliance information for the supported frameworks.

### Frameworks and reports

The project includes framework-oriented assessment views and report exports for:

- NIST AI Risk Management Framework (AI RMF) 1.0
- EU AI Act
- ISO/IEC 42001:2023
- India AI Governance Guidelines

The API provides a consolidated assessment report and framework-specific PDF/DOCX exports. These reports summarize the information captured by the prototype; they do not establish legal compliance or certification readiness.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite, Lucide React |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy |
| Database | SQLite by default; configurable through `DATABASE_URL` |
| Reports | ReportLab (PDF), python-docx (DOCX) |
| Authentication | PBKDF2-HMAC-SHA256 password hashing and signed bearer tokens |

## Project structure

```text
AI GRC/
├── Backend/
│   ├── app/
│   │   ├── routes/          # Authentication and assessment API routes
│   │   ├── services/        # ZIP inspection, CSV inspection, assessment logic
│   │   ├── config.py        # Environment-based configuration
│   │   ├── database.py     # SQLAlchemy database setup
│   │   ├── models.py       # Database models
│   │   ├── schemas.py      # API schemas
│   │   └── security.py     # Password hashing and bearer-token handling
│   ├── .env.example
│   └── requirements.txt
├── Frontend/
│   ├── src/                # React application and API client
│   ├── .env.example
│   └── package.json
├── start_backend.bat
├── start_frontend.bat
└── README.md
```

## Requirements

- Windows 10/11
- Python 3.12 recommended
- Node.js and npm
- Git (for cloning and contributing)

## Run locally on Windows

### 1. Clone the repository

```powershell
git clone https://github.com/Arnav-TheCoder/AI-GRC
cd "AI GRC"
```

If your repository uses a different root folder name, `cd` into that folder instead.

### 2. Configure and start the backend

Open a terminal in the project root:

```powershell
cd Backend
Copy-Item .env.example .env
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The backend runs at `http://127.0.0.1:8000`.

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

### 3. Configure and start the frontend

Open a second terminal in the project root:

```powershell
cd Frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### Optional startup scripts

The repository also includes `start_backend.bat` and `start_frontend.bat`. They create/install the local environment when needed and start the respective development server.

## Configuration

### Backend

Copy `Backend/.env.example` to `Backend/.env` and configure values as needed:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./ai_grc.db` | SQLAlchemy database connection URL |
| `UPLOAD_DIR` | `./storage` | Directory for uploaded files |
| `MAX_UPLOAD_MB` | `100` | Maximum size of an individual upload in MB |
| `MAX_ZIP_FILES` | `5000` | Maximum number of ZIP entries inspected |
| `SECRET_KEY` | Example placeholder | Secret used to sign authentication tokens |
| `GROQ_API_KEY` | Empty | Groq API key used by the adaptive questioning agent |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model used to evaluate answers and generate follow-up questions |

**Before using accounts beyond local development, replace `SECRET_KEY` with a long, randomly generated secret.** Keep it private and stable across restarts. Never commit `.env` files or real secrets.

The ZIP inspector also applies an uncompressed archive-size ceiling and compression-ratio checks. The current configured defaults and implementation should be reviewed before accepting untrusted uploads in a public deployment.

### Frontend

Copy `Frontend/.env.example` to `Frontend/.env`:

```env
VITE_API_URL=http://127.0.0.1:8000
```

Change this value if the API is hosted at another address. The backend CORS configuration currently allows the local Vite origins `http://localhost:5173` and `http://127.0.0.1:5173`; update it deliberately when deploying the frontend elsewhere.

## Using the platform

1. Register an account or sign in.
2. Create an assessment and provide the AI system's organization, model, intended use, and deployment context.
3. Upload the model ZIP package.
4. Optionally upload training, validation, and test CSV files.
5. Run the preliminary assessment and review the technical findings.
6. Start the evidence questionnaire, provide answers, and add supporting evidence notes.
7. Generate and review the preliminary risk register.
8. Review the framework scope/compliance information and export the consolidated or framework-specific report in PDF or DOCX format.

The questioning agent uses transparent, rule-based branching to adapt follow-up questions to response quality and risk signals. It does not call an external LLM or invent evidence. Answers and evidence references are persisted against the assessment. Treat responses as user-provided declarations unless independently supported by evidence.

## API overview

All assessment routes are under `/api/assessments` and require an authenticated bearer token. Authentication routes are under `/api/auth`.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/auth/register` | Create an account |
| `POST` | `/api/auth/login` | Sign in and receive a bearer token |
| `GET` | `/api/auth/me` | Return the authenticated account |
| `GET` | `/api/health` | Backend health check |
| `POST` | `/api/assessments` | Create an assessment |
| `GET` | `/api/assessments` | List the current user's assessments |
| `GET` | `/api/assessments/{assessment_id}` | Retrieve an assessment |
| `POST` | `/api/assessments/{assessment_id}/model` | Upload a model ZIP |
| `POST` | `/api/assessments/{assessment_id}/datasets/{kind}` | Upload a training, validation, or test CSV |
| `POST` | `/api/assessments/{assessment_id}/run` | Run the preliminary assessment |
| `GET` | `/api/assessments/{assessment_id}/report` | Retrieve the assessment report data |
| `POST` | `/api/assessments/{assessment_id}/agent/start` | Initialize the questionnaire |
| `GET` | `/api/assessments/{assessment_id}/agent/questions` | Retrieve questionnaire questions and saved responses |
| `POST` | `/api/assessments/{assessment_id}/agent/questions/{question_id}/answer` | Save an answer and evidence note |
| `GET` | `/api/assessments/{assessment_id}/risks` | Retrieve risk-register entries |
| `POST` | `/api/assessments/{assessment_id}/risks/generate` | Generate preliminary risk entries |
| `GET` | `/api/assessments/{assessment_id}/compliance` | Retrieve framework overview information |
| `GET` | `/api/assessments/{assessment_id}/report/export/{fmt}` | Export the consolidated report (`pdf` or `docx`) |
| `GET` | `/api/assessments/{assessment_id}/frameworks/{framework_key}/report/export/{fmt}` | Export a framework-specific report (`pdf` or `docx`) |

For protected routes, send the token in the HTTP header:

```http
Authorization: Bearer <access_token>
```

For exact request and response schemas, use the interactive Swagger documentation at `/docs` while the backend is running.

Run the adaptive-questionnaire unit tests from the `Backend` directory:

```powershell
python -m unittest discover -s tests -v
```

## Security and data handling

- Passwords are hashed before storage; plaintext passwords are not stored by the authentication implementation.
- Authentication uses signed bearer tokens with a 12-hour expiry.
- Assessment queries are scoped to the authenticated account.
- Uploaded model packages are inspected as archives; the platform does not execute uploaded model code.
- Local database files, uploaded files, virtual environments, dependency folders, and `.env` files are excluded through `.gitignore`.
- Back up the database before upgrading an existing local installation. Pre-v3 assessments without an owner are not automatically assigned to a newly registered account.

## Current limitations

- This is a prototype assessment aid, not a certification, legal opinion, or formal audit.
- Risk scores are preliminary screening estimates based on supplied answers and configured scoring logic.
- Framework coverage is high-level and should not be interpreted as a complete clause-by-clause control library.
- Framework applicability and legal interpretation require qualified contextual review, especially for the EU AI Act.
- ISO/IEC 42001 addresses an organization's AI management system; a model-level assessment alone cannot establish conformity.
- India AI Governance Guidelines alignment does not by itself establish statutory compliance.
- CSV profiling is structural; it does not independently establish data quality, fairness, privacy, or representativeness.
- ZIP metadata inspection is not malware scanning, model validation, or dynamic model evaluation.
- The adaptive interviewer uses deterministic rules, not a connected generative AI/LLM service. User-entered answers and evidence notes are not independently verified.
- Email verification, password reset, rate limiting, organization membership/invitations, production-grade upload isolation, and a full security review are not implemented as production controls.
- The default local configuration is intended for development. Configure secrets, HTTPS, CORS, database backups, upload handling, and deployment security before exposing the service publicly.

---

## License

See [LICENSE](LICENSE).


## Groq-powered adaptive questioning agent

The questionnaire can use Groq to generate contextual follow-up questions from each answer. The default model is `openai/gpt-oss-20b`. The backend sends only assessment context and questionnaire text; uploaded model and dataset files are not sent to Groq.

1. Install backend dependencies: `pip install -r requirements.txt`.
2. Copy `Backend/.env.example` to `Backend/.env` (or create `Backend/.env`).
3. Set `GROQ_API_KEY` to your key and optionally set `GROQ_MODEL=openai/gpt-oss-20b`.
4. Restart the FastAPI backend.

The API generates up to three follow-up questions per answer and up to five follow-ups per assessment domain. If Groq is not configured or temporarily unavailable, the existing rule-based fallback is used so answers are still saved. Keep the API key in the backend environment only; never put it in frontend code or commit `.env`.
