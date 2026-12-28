-- 在已完成首次配置的学籍演示库中整批执行。所有姓名、学号和业务均为虚构。
-- 不含 GO、USE、删除或重置语句。重复运行以导入日志为准，保留现场已办业务。
IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR (@@OPTIONS & 2) <> 0
    THROW 51800, N'请在专用学籍库中使用独立会话，关闭隐式事务。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

IF OBJECT_ID(N'dbo.v_StudentRoster', N'V') IS NULL OR OBJECT_ID(N'dbo.usp_ReviewChange', N'P') IS NULL
    THROW 51801, N'请先通过一键启动初始化高校学籍系统。', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @lock int;
    EXEC @lock = sys.sp_getapplock @Resource=N'Campus.Demo.001',
        @LockMode='Exclusive', @LockOwner='Transaction', @LockTimeout=10000;
    IF @lock < 0 THROW 51802, N'其他窗口正在导入，请稍后再试。', 1;
    IF EXISTS (SELECT 1 FROM dbo.OperationLog WHERE action_code='DEMO_IMPORT' AND target_type='CampusDemo' AND target_id=1)
    BEGIN
        COMMIT TRANSACTION;
        SELECT N'已导入过，本次没有更改数据。' AS result;
        RETURN;
    END;

    DECLARE @admin int, @clerk int, @now datetime2(0)=dbo.fn_LocalNow();
    SELECT @admin=role_id FROM dbo.[Role] WHERE role_code='ADMIN';
    SELECT @clerk=role_id FROM dbo.[Role] WHERE role_code='REGISTRAR';
    IF @clerk IS NULL OR NOT EXISTS (SELECT 1 FROM dbo.SysUser WHERE role_id=@admin AND is_enabled=1)
        THROW 51803, N'请先在网页中创建管理员。', 1;

    IF EXISTS (SELECT 1 FROM dbo.Student WHERE student_no LIKE N'DEMO-%')
       OR EXISTS (SELECT 1 FROM dbo.Department WHERE department_code LIKE N'DEMO-%')
       OR EXISTS (SELECT 1 FROM dbo.Major WHERE major_code LIKE N'DEMO-%')
       OR EXISTS (SELECT 1 FROM dbo.ClassGroup WHERE class_code LIKE N'DEMO-%')
       OR EXISTS (SELECT 1 FROM dbo.SysUser WHERE username IN (N'demo.archive.registrar',N'demo.archive.reviewer'))
        THROW 51804, N'演示编号已有占用，停止导入。请选择其他专用演示库。', 1;

    -- 两个合成经办人仅供本事务调用现有业务过程，使用不可登录的摘要，提交前停用。
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    VALUES (@clerk,N'demo.archive.registrar','!disabled',N'演示学籍员',1);
    SET @clerk=SCOPE_IDENTITY();
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    VALUES (@admin,N'demo.archive.reviewer','!disabled',N'演示复核员',1);
    SET @admin=SCOPE_IDENTITY();

    INSERT dbo.Department(department_code,department_name) VALUES
      (N'DEMO-D1',N'计算机学院（演示）'),(N'DEMO-D2',N'经济管理学院（演示）'),(N'DEMO-D3',N'人文学院（演示）');
    INSERT dbo.Major(department_id,major_code,major_name)
    SELECT d.department_id,CONCAT(N'DEMO-M',m.n),m.title
    FROM (VALUES (1,1,N'计算机科学与技术'),(2,1,N'数据科学与大数据技术'),
                 (3,2,N'会计学'),(4,2,N'电子商务'),(5,3,N'汉语言文学'),(6,3,N'新闻学')) m(n,dept,title)
    JOIN dbo.Department d ON d.department_code=CONCAT(N'DEMO-D',m.dept);

    -- 用导入日所在的模拟学期及其上学期，不依赖某一年的校历。
    DECLARE @year int=YEAR(@now)-CASE WHEN MONTH(@now)<9 THEN 1 ELSE 0 END;
    DECLARE @start date=DATEFROMPARTS(@year,9,1);
    IF MONTH(@now) BETWEEN 3 AND 8 SET @start=DATEADD(month,6,@start);
    DECLARE @previous int,@current int;
    INSERT dbo.Semester(semester_name,start_date,end_date)
    VALUES (CONCAT(N'演示学期 ',CONVERT(char(7),DATEADD(month,-6,@start),126)),DATEADD(month,-6,@start),DATEADD(day,-1,@start));
    SET @previous=SCOPE_IDENTITY();
    INSERT dbo.Semester(semester_name,start_date,end_date)
    VALUES (CONCAT(N'演示学期 ',CONVERT(char(7),@start,126)),@start,DATEADD(day,-1,DATEADD(month,6,@start)));
    SET @current=SCOPE_IDENTITY();

    INSERT dbo.ClassGroup(major_id,class_code,class_name,entry_year)
    SELECT m.major_id,CONCAT(N'DEMO-C',RIGHT(m.major_code,1),g.cohort,b.num),
           CONCAT(m.major_name,N' ',g.yr,N' 级 ',b.num,N' 班'),g.yr
    FROM dbo.Major m CROSS JOIN (VALUES (1,@year-1),(2,@year-4)) g(cohort,yr)
    CROSS JOIN (VALUES (1),(2)) b(num) WHERE m.major_code LIKE N'DEMO-M%';

    -- 每个年级 60 人，学号固定，便于在不同电脑上按同一份讲稿查询。
    DECLARE @students TABLE(n int PRIMARY KEY, student_id int, class_id int);
    INSERT dbo.Student(student_no,student_name,gender,admission_date,class_id,status,created_at,created_by)
    SELECT CONCAT(N'DEMO-',RIGHT(CONCAT('000',n),3)),
           CONCAT(SUBSTRING(N'陈李王张周刘赵吴宋郑孙林',(n-1)/10+1,1),
                  CHOOSE((n-1)%10+1,N'明远',N'雨桐',N'知行',N'书宁',N'子墨',N'思涵',N'嘉禾',N'若晴',N'景川',N'清妍')),
           CASE WHEN n%2=0 THEN 'F' ELSE 'M' END,DATEFROMPARTS(c.entry_year,9,1),c.class_id,'ACTIVE',
           DATEFROMPARTS(c.entry_year,9,1),@clerk
    FROM (SELECT a.tens*10+b.ones AS n
          FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11)) a(tens)
          CROSS JOIN (VALUES (1),(2),(3),(4),(5),(6),(7),(8),(9),(10)) b(ones)) seq
    JOIN dbo.ClassGroup c ON c.class_code=CONCAT(N'DEMO-C',((n-1)%60)/10+1,(n-1)/60+1,((n-1)%10)/5+1);
    INSERT @students SELECT CONVERT(int,RIGHT(student_no,3)),student_id,class_id FROM dbo.Student WHERE student_no LIKE N'DEMO-%';
    IF (SELECT COUNT(*) FROM @students)<>120 THROW 51805,N'建档数量不符。',1;

    INSERT dbo.Registration(student_id,semester_id,class_id,registered_at,registered_by)
    SELECT student_id,@previous,class_id,DATEADD(month,-6,@start),@clerk FROM @students
    UNION ALL
    SELECT student_id,@current,class_id,@start,@clerk FROM @students WHERE n NOT BETWEEN 10 AND 15;

    -- 先注册后异动。原班级由注册表保存，审批通过后只更新当前档案。
    DECLARE @cases TABLE(seq int PRIMARY KEY,n int,kind varchar(20),dest nvarchar(32),reason nvarchar(100),decision varchar(16));
    INSERT @cases VALUES
      (1,1,'TRANSFER_MAJOR',N'DEMO-C311',N'申请从计算机科学与技术转入会计学','APPROVED'),
      (2,2,'TRANSFER_CLASS',N'DEMO-C112',N'同专业教学班调整','APPROVED'),
      (3,3,'SUSPEND',NULL,N'因个人安排申请休学','APPROVED'),
      (4,4,'SUSPEND',NULL,N'暂时中断学习','APPROVED'),
      (5,4,'RESUME',NULL,N'具备返校学习条件，申请复学','APPROVED'),
      (6,5,'WITHDRAW',NULL,N'本人申请退学','APPROVED'),
      (7,61,'GRADUATE',NULL,N'毕业资格已完成线下核验','APPROVED'),
      (8,6,'TRANSFER_MAJOR',N'DEMO-C211',N'申请调整专业方向','REJECTED'),
      (9,7,'TRANSFER_CLASS',N'DEMO-C111',N'申请调入同专业一班','PENDING'),
      (10,8,'SUSPEND',NULL,N'申请暂缓本阶段学习','PENDING'),
      (11,9,'TRANSFER_MAJOR',N'DEMO-C511',N'申请转入汉语言文学专业','PENDING');

    DECLARE @i int=1,@student int,@kind varchar(20),@dest int,@reason nvarchar(100),
            @decision varchar(16),@req int,@note nvarchar(100);
    WHILE @i <= (SELECT COUNT(*) FROM @cases)
    BEGIN
        SELECT @student=s.student_id,@kind=t.kind,@dest=c.class_id,@reason=t.reason,@decision=t.decision
        FROM @cases t JOIN @students s ON s.n=t.n LEFT JOIN dbo.ClassGroup c ON c.class_code=t.dest
        WHERE t.seq=@i;
        EXEC dbo.usp_SubmitChange @student,@kind,@dest,@reason,@clerk;
        IF @decision<>'PENDING'
        BEGIN
            SELECT @req=request_id FROM dbo.ChangeRequest WHERE student_id=@student AND status='PENDING';
            SET @note=CASE WHEN @decision='APPROVED' THEN N'演示材料核对通过' ELSE N'材料不完整，请补充后重新申请' END;
            EXEC dbo.usp_ReviewChange @req,@decision,@note,@admin;
        END;
        SET @i+=1;
    END;
    UPDATE dbo.SysUser SET is_enabled=0 WHERE user_id IN (@clerk,@admin);
    INSERT dbo.OperationLog(user_id,occurred_at,action_code,target_type,target_id,detail)
    VALUES (@clerk,@now,'DEMO_IMPORT','CampusDemo',1,N'导入合成教学资料：120 名学生、234 条注册、11 项异动');
    COMMIT TRANSACTION;
    SELECT N'导入成功：3 个院系、6 个专业、24 个班级、2 个学期、120 名学生、234 条注册、11 项异动。' AS result;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
