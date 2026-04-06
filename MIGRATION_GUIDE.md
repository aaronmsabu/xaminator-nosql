# Migration Guide: SQL to NoSQL (MongoDB)

This document outlines the architectural changes made when migrating Xaminator from the original SQLAlchemy/MySQL stack to MongoDB using the Beanie ODM.

## 1. Database Drivers & ODM

*   **Removed**: `SQLAlchemy`, `PyMySQL`, `alembic`
*   **Added**: `motor` (the official async MongoDB driver) and `beanie` (an async ODM built on top of Pydantic v2).

Beanie provides a similar developer experience to SQLAlchemy but works natively with MongoDB and FastAPI.

## 2. Migrations are Gone

MongoDB is schemaless. You no longer need to use Alembic.
Beanie automatically creates collections and builds indexes (as defined in the `Settings` class of each Document) every time the FastAPI application starts.

## 3. Primary Keys: Integers vs ObjectIds

The most significant change for the API contract concerns primary keys.

*   **SQL Version**: Used auto-incrementing integers (`id: 1, 2, 3`).
*   **NoSQL Version**: Uses MongoDB `ObjectId` strings (e.g., `"65fa3f...c890"`).

**Impact on the frontend:**
The frontend HTML/JS applications remain largely unaffected. Because the frontend code treated the IDs as opaque endpoints (e.g., `/students/${studentId}`), it flawlessly handles the 24-character hex strings without requiring any logic changes.

**Impact on the API Payloads:**
All schema constraints defining references (`department_id`, `student_id`, etc.) now expect a string containing a valid ObjectId instead of an integer.

## 4. Fully Async Architecture

SQLAlchemy sessions are synchronous by default and required dependency injection (`Depends(get_db)`) in every route.

Because Motor provides a truly non-blocking MongoDB driver, all database operations are now heavily `async/await`.
We removed the database dependency injection. Beanie uses a global async connection initialized once at startup, so routes simply call static model methods (e.g., `await Student.get(id)`).

## 5. Model Relationships (No eager joins)

In the SQL version with SQLAlchemy, we frequently used `.options(joinedload(...))` to pull deeply nested relational graphs (e.g., fetching a `SeatAllocation` along with the `Student`, and the `Student`'s `Department`).

In MongoDB, we avoid complex `$lookup` aggregations where possible. Instead, the `SeatAllocation` service implements manual, highly efficient application-level joins. It fetches all necessary IDs in a single pass, runs one batch query against the `students`, `halls`, and `departments` collections (`{"$in": [...]}`), and enriches the payload in memory.

## 6. Development Workflow

To reset the database, the `reset_db.py` script no longer issues SQL `DROP TABLE` commands. Instead, it securely iterates over the expected application collections and uses Motor to invoke `db.drop_collection()`.
