SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

CREATE OR ALTER VIEW dbo.v_StudentRoster AS
SELECT s.*, c.class_code, c.class_name, c.entry_year, m.major_id, m.major_code, m.major_name,
       d.department_id, d.department_code, d.department_name, u.display_name AS created_by_name
FROM dbo.Student AS s
JOIN dbo.ClassGroup AS c ON c.class_id = s.class_id
JOIN dbo.Major AS m ON m.major_id = c.major_id
JOIN dbo.Department AS d ON d.department_id = m.department_id
JOIN dbo.SysUser AS u ON u.user_id = s.created_by;
GO

-- 注册时的班级独立保存，转专业后仍能核对当时的注册名册。
CREATE OR ALTER VIEW dbo.v_RegistrationHistory AS
SELECT r.*, s.student_no, s.student_name, sem.semester_name, c.class_code, c.class_name, c.entry_year,
       m.major_id, m.major_name, d.department_id, d.department_name, u.display_name AS registered_by_name
FROM dbo.Registration AS r
JOIN dbo.Student AS s ON s.student_id = r.student_id
JOIN dbo.Semester AS sem ON sem.semester_id = r.semester_id
JOIN dbo.ClassGroup AS c ON c.class_id = r.class_id
JOIN dbo.Major AS m ON m.major_id = c.major_id
JOIN dbo.Department AS d ON d.department_id = m.department_id
JOIN dbo.SysUser AS u ON u.user_id = r.registered_by;
GO

CREATE OR ALTER VIEW dbo.v_ChangeHistory AS
SELECT q.*, s.student_no, s.student_name, c.class_name AS from_class_name, m.major_name AS from_major_name,
       dest.class_name AS target_class_name, dm.major_name AS target_major_name,
       actor.display_name AS submitted_by_name, reviewer.display_name AS reviewed_by_name
FROM dbo.ChangeRequest AS q
JOIN dbo.Student AS s ON s.student_id = q.student_id
JOIN dbo.ClassGroup AS c ON c.class_id = q.from_class_id
JOIN dbo.Major AS m ON m.major_id = c.major_id
JOIN dbo.SysUser AS actor ON actor.user_id = q.submitted_by
LEFT JOIN dbo.ClassGroup AS dest ON dest.class_id = q.target_class_id
LEFT JOIN dbo.Major AS dm ON dm.major_id = dest.major_id
LEFT JOIN dbo.SysUser AS reviewer ON reviewer.user_id = q.reviewed_by;
GO
