# RDMS (Disaster Response Management System)

A Django web application for reporting incidents, coordinating responders, and managing end-to-end disaster response workflows.

## What it includes

- Role-based flows for `Reporter`, `Responder`, and `Admin`
- Reporter and responder registration with approval/verification workflow
- Incident reporting (normal and emergency modes) with geolocation and attachments
- Incident lifecycle tracking (`pending` to `closed`) with activity history
- Auto-assignment/redispatch of nearby responders
- In-app notification feed for admins/responders/reporters
- Fake report review and enforcement actions (warning/block)
- Responder ranking based on response points
- Password reset via email OTP flow
- Basic AI triage and consequence/risk forecast stubs

## Tech stack

- Python `3.14` (project currently runs on this in local environment)
- Django `6.0.2`
- SQLite (default database: `db.sqlite3`)

## Project layout

- `rdms/` - project settings and root URL config
- `diaster_management_app/` - core app models, views, forms, services, tests
- `templates/` - Django templates
- `static/` - static assets
- `media/` - uploaded files (ignored by git)

Note: the app directory is intentionally named `diaster_management_app` (spelling in code is `diaster`).

## Local setup

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install "Django==6.0.2"
```

3. Create environment file:

```bash
cp .env.example .env
```

4. Update `.env` values.

Important for local development:

- If you do not have SMTP credentials, set:
  - `DJANGO_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend`
- If `DJANGO_EMAIL_BACKEND` is left as SMTP in debug mode, this project expects valid `DJANGO_EMAIL_HOST_USER` and `DJANGO_EMAIL_HOST_PASSWORD`.

5. Run migrations:

```bash
python manage.py migrate
```

6. Create an admin user:

```bash
python manage.py createsuperuser
```

7. Start the server:

```bash
python manage.py runserver
```

App entry points:

- `http://127.0.0.1:8000/login/`
- `http://127.0.0.1:8000/register/`
- `http://127.0.0.1:8000/dashboard/` (after login)
- `http://127.0.0.1:8000/health/`

## Configuration

Environment variables are loaded from `.env` by `rdms/settings.py`.

Key variables (see `.env.example`):

- `DJANGO_DEBUG`
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS`
- `DJANGO_CSRF_TRUSTED_ORIGINS`
- Email/OTP settings:
  - `DJANGO_EMAIL_BACKEND`
  - `DJANGO_EMAIL_HOST`
  - `DJANGO_EMAIL_PORT`
  - `DJANGO_EMAIL_USE_TLS`
  - `DJANGO_EMAIL_HOST_USER`
  - `DJANGO_EMAIL_HOST_PASSWORD`
  - `DJANGO_DEFAULT_FROM_EMAIL`
  - `DJANGO_PASSWORD_RESET_OTP_*`
- Security settings for production:
  - `DJANGO_SECURE_SSL_REDIRECT`
  - `DJANGO_SESSION_COOKIE_SECURE`
  - `DJANGO_CSRF_COOKIE_SECURE`
  - `DJANGO_SECURE_HSTS_*`

## API endpoints (current)

- `POST /api/incidents/report/`
- `POST /api/responders/availability/`

## Tests and checks

Run Django system checks:

```bash
python manage.py check
```

Run test suite:

```bash
python manage.py test
```

Current local status: `50` tests passing.

## Useful script

Generate a Word document of database table structure:

```bash
python generate_table_structure_word.py
```
