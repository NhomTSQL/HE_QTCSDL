# Chạy migration SQL Server

Hướng dẫn cài đặt Docker, ODBC Driver 18, cấu hình `.env` và kiểm tra backend nằm tại [docs/SETUP-WINDOWS.md](../docs/SETUP-WINDOWS.md). Phân loại đầy đủ script xem [database.md](database.md).

Sau khi SQL Server khởi động, kết nối SSMS tới `localhost,<MSSQL_PORT>` bằng SQL
Authentication (`sa`); cổng mẫu là `1433`. Bật **Query → SQLCMD Mode** khi chạy
script `23`, vì file có lệnh `:setvar`. Chạy đúng thứ tự sau. Đây là **chỉ danh
sách triển khai**, không bao gồm test, benchmark, reset hoặc restore drill:

1. `database/canonical/01_create_database.sql`
2. `database/canonical/02_create_tables.sql`
3. `database/canonical/03_seed_data.sql`
4. `database/canonical/04_procedures_triggers_views.sql`
5. `database/canonical/05_retention_policy.sql`
6. `database/canonical/08_dev_node_api_key.sql`
7. `database/canonical/09_auth_procedures.sql`
8. `database/canonical/10_agent_job_heartbeat.sql`
9. `database/canonical/12_backup_recovery_model.sql`
10. `database/canonical/13_backup_jobs.sql`
11. `database/canonical/14_backup_cleanup.sql`
12. `database/canonical/16_alert_dedupe.sql`
13. `database/canonical/17_dashboard_api_procedures.sql`
14. `database/canonical/19_security_and_core_fixes.sql`
15. `database/canonical/20_extended_features_procedures.sql`
16. `database/canonical/22_scale_architecture.sql`
17. `database/canonical/23_least_privilege_login.sql`
18. `database/canonical/25_password_recovery.sql`
19. `database/canonical/26_security_hardening.sql`

Có thể chạy entrypoint từ thư mục gốc thay cho mở từng file:

```powershell
$credential = Get-Credential -UserName sa -Message 'SQL Server local'
.\scripts\setup-database.ps1 -Provider Sqlcmd -Server 'localhost,1433' -Credential $credential
```

Đổi cổng cho khớp `.env`. Cần có `sqlcmd` trong PATH. Provider `Invoke-Sqlcmd`
cần module PowerShell `SqlServer`; nhánh này đã kiểm tra điều phối bằng provider
giả lập, chưa ghi nhận chạy module thật. Bộ script hiện tạo database `AR_IMMS`;
tham số `-Database` không đổi các câu `USE AR_IMMS` bên trong SQL.

Script `23` mặc định để trống `AR_IMMS_APP_PASSWORD`, do đó chỉ tạo user ứng dụng
WITHOUT LOGIN. Chưa được xem là đã cấp login sản xuất hoặc chuyển kết nối Flask
sang quyền tối thiểu. Dòng `:setvar` trong file ghi đè giá trị cùng tên truyền
qua `sqlcmd -v`; cần quy trình cấp credential riêng nếu muốn kích hoạt nhánh login.

`02_create_tables.sql` tạo schema chuẩn hóa và nâng cấp dữ liệu trong transaction. JSON không hợp lệ, thuộc tính không nhận diện hoặc unit telemetry không nhất quán phải làm script fail/rollback.

## Kiểm chứng sau migration

- `database/verification/tests/06_verify_seed_data.sql`
- `database/verification/tests/07_test_normalized_schema.sql`
- `database/verification/tests/11_test_heartbeat_job.sql`
- `database/verification/tests/18_test_retention_batch.sql`

## Script không thuộc migration

- Benchmark: `database/verification/benchmarks/21_performance_benchmark.sql`, `database/verification/benchmarks/24_scale_benchmark_1m.sql`.
- Vận hành: `database/verification/operations/15_restore_disaster_recovery.sql`.
- Reset dev phá hủy dữ liệu: `database/verification/operations/00_reset.sql`; không chạy trên database đang dùng.

Sau khi chạy migration và đặt `AR_IMMS_DEV_PASSWORD` hợp lệ trong `.env`, Flask
đồng bộ mật khẩu cho ba user demo khi khởi động ở chế độ phát triển. Cơ chế này
không chạy nếu `AR_IMMS_ENV` hoặc `FLASK_ENV` là `production`; không dùng như quy
trình cấp mật khẩu cho triển khai thật.

ERD và từ điển dữ liệu: [docs/ERD-DATA-DICTIONARY.md](../docs/ERD-DATA-DICTIONARY.md).
