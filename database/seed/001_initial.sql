-- 仅由 provision 在锁定的全空项目库中执行。@login 为登录名，@digest 为 Argon2 摘要。
INSERT dbo.[Role](role_code,role_name) VALUES ('ADMIN',N'管理员'),('CASHIER',N'收费员');
INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    SELECT role_id, @login, @digest, @login, 1 FROM dbo.[Role] WHERE role_code = 'ADMIN';
DECLARE @admin int = SCOPE_IDENTITY();
INSERT dbo.VehicleType(type_name) VALUES (N'小型汽车');
DECLARE @type int = SCOPE_IDENTITY();
INSERT dbo.ChargingRule(type_id,effective_at,free_minutes,first_minutes,first_fee,
                        step_minutes,step_fee,cap_minutes,cap_fee,published_by)
    VALUES (@type,dbo.fn_LocalNow(),20,60,5.00,60,1.00,1440,28.00,@admin);
