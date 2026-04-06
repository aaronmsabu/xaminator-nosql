# API Specification (NoSQL MongoDB Edition)

Authentication: JWT Bearer Token required for all endpoints except `/auth/login`. Keep in mind that all object IDs are 24-character hexadecimal MongoDB ObjectIds (strings) instead of integers.

## Authentication
`POST /auth/login`
- Login to obtain a JWT token.

`GET /auth/me`
- Get currently logged in user profile.

## Departments
`GET /departments`
- List all departments.

`POST /departments`
- Create a new department.
- Payload: `{"name": "Computer Science", "code": "CS"}`

`GET /departments/{id}`
- Get department by ObjectId.

## Students
`GET /students`
- List all students. Optional query params: `department_id`, `semester`.

`POST /students`
- Create a single student.

`POST /students/bulk`
- Bulk upload students using a CSV/Excel multipart form.

`PATCH /students/{id}`
- Update a student.

`DELETE /students/{id}`
- Delete a student.

## Exam Halls
`GET /halls`
- List all physical exam halls.

`POST /halls`
- Create a new hall.

`PATCH /halls/{id}/deactivate`
- Mark a hall as inactive.

`POST /halls/bulk`
- Bulk import halls.

## Exam Sessions
`GET /sessions`
- List shared exam sessions.

`POST /sessions`
- Create an exam session. Exam sessions represent a physical time slot.

## Exams (Papers)
`GET /exams`
- List scheduled exams.

`POST /exams`
- Create a department-specific exam. Provide `session_id` to link it to an `ExamSession`.

`POST /exams/bulk`
- Bulk import exams via CSV.

`PATCH /exams/{id}/status`
- Update the lifecycle state of the exam (`scheduled`, `ongoing`, `completed`, `cancelled`).

## Seat Allocation
`POST /generate-seating/session`
- Primary endpoint to assign seats.
- Payload:
  ```json
  {
    "session_id": "60f7a...",
    "hall_ids": ["60f7b...", "60f7c..."],
    "batches": [
      {
        "exam_id": "60f7d...",
        "student_ids": ["60f7e...", "60f7f..."]
      }
    ]
  }
  ```

`GET /seating/session/{session_id}`
- Get the global seating arrangement for the specified session.

`GET /seating/session/{session_id}/export/excel`
- Download the seating chart as an `.xlsx` file, properly formatted with one hall per worksheet.
