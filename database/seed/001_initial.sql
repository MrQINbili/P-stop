-- 仅在全空的专用学籍库中由初始化向导执行，不预填学生或真实学校资料。
INSERT dbo.[Role](role_code,role_name) VALUES ('ADMIN',N'管理员'),('REGISTRAR',N'学籍员');
INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    SELECT role_id, @login, @digest, @login, 1 FROM dbo.[Role] WHERE role_code = 'ADMIN';
