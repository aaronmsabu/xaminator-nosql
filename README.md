# Xaminator (NoSQL Edition)

Xaminator is an automated exam seat arrangement system for colleges. This NoSQL edition is built on FastAPI and MongoDB, replacing the traditional SQLAlchemy/MySQL stack with the Beanie ODM for a modern, schemaless architecture.

## Features

- **Department & Student Management**: Manage academic departments and their enrolled students. Bulk import students via CSV/Excel.
- **Exam Hall Organization**: Configure physical exam rooms with capacities and building locations.
- **Exam Scheduling**: Create and manage both standalone and shared-session exams.
- **Seat Allocation Engine**: Automatically generate seating arrangements. Students from different departments are interleaved to minimize cheating.
- **Excel Export**: Export hall-by-hall seating charts for invigilators and public notice boards.

## Tech Stack

- **Backend Framework**: FastAPI
- **Database**: MongoDB (async)
- **ODM (Object Document Mapper)**: Beanie & Motor
- **Data Validation**: Pydantic v2
- **Auth**: JWT (JSON Web Tokens) with strictly hashed passwords
- **Frontend**: Vanilla HTML/JS/CSS (API driven)

## Getting Started

### 1. Prerequisites
- Python 3.10+
- MongoDB instance (local or MongoDB Atlas)

### 2. Environment Setup
```bash
# Clone the repository
# git clone <url>
# cd xaminator-nosql

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configuration
Copy the provided `.env.example` to `.env` and configure your database connection:

```bash
cp .env.example .env
```
Ensure `MONGODB_URL` points to your MongoDB instance (e.g., `mongodb://localhost:27017` or your Atlas connection string).

### 4. Running the Application

Because MongoDB is schemaless and Beanie manages the collections and indexes on startup, you do **not** need to run any database migrations (Alembic has been removed).

Simply start the server:

```bash
uvicorn app.main:app --reload
```

On the very first run, a default admin account is automatically created using the `DEFAULT_ADMIN_PASSWORD` defined in your `.env` file (default is `admin123`).

### 5. Accessing the System
- **Web App**: Open `frontend/index.html` in your browser.
- **API Documentation**: Navigate to `http://localhost:8000/docs` to view the interactive Swagger UI.

## Migrating from SQL version
If you are coming from the original Xaminator codebase, please read the `MIGRATION_GUIDE.md` for a comprehensive overview of the changes, particularly regarding primary keys (ObjectIds vs Integers).

## Resetting the Database
For development purposes, you can quickly wipe the entire database by running:
```bash
python reset_db.py
```
This will drop all Xaminator collections. Restarting the server will recreate them and provision a fresh admin account.
