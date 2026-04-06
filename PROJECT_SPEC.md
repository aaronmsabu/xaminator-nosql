Project: Xaminator (NoSQL Edition)

Xaminator is an automated exam seat arrangement system for colleges.

Problem:
Exam cells currently generate seating arrangements manually which is time consuming and error prone.

Goal:
Automatically allocate seats to students across exam halls while respecting constraints.

Users:
- Exam Cell Admin
- Invigilators
- Students (view seat allocation)

Tech Stack:
Backend: FastAPI (Python)
Database: MongoDB (async)
ODM: Beanie & Motor
Frontend: HTML, CSS, JavaScript (Vanilla API driven)

Core Features:
- Manage students
- Manage departments
- Manage exam halls
- Create standalone exams and shared sessions
- Generate seating arrangement ensuring randomization and preventing double booking
- View seating allocation
- Export seating reports to Excel

Seat Allocation Constraints:
- Hall capacity must not be exceeded
- Physical seat booking must be unique per session (no double booking)
- Students from the same department should be distributed across halls in an interleaved fashion
- Seat allocation should be randomized to reduce cheating opportunities

System Modules:
1. Student Management
2. Exam Hall Management
3. Exam Scheduling (Sessions & Papers)
4. Seat Allocation Engine
5. Seating Visualization
6. Reporting & Export