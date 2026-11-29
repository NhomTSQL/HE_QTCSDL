# Database SQL Server

Thư mục này chứa T-SQL của AR-IMMS. SQL Server Developer là database duy nhất của bản nộp.

## Cấu trúc

```text
database/
├── canonical/                 # 19 script triển khai theo thứ tự số
├── verification/
│   ├── tests/                 # 4 verifier/test nghiệp vụ
│   ├── benchmarks/            # 2 script đo hiệu năng
│   └── operations/            # reset dev và restore drill
├── database.md
└── MIGRATION_GUIDE_SQLSERVER.md
```

## Chạy triển khai

Chạy [MIGRATION_GUIDE_SQLSERVER.md](MIGRATION_GUIDE_SQLSERVER.md). Migration chỉ gồm `database/canonical/`; không chạy test, benchmark hoặc operations như migration.

## Phân loại file

| Nhóm | File |
|---|---|
| Migration | `canonical/01`–`05`, `08`–`10`, `12`–`14`, `16`–`17`, `19`–`20`, `22`–`23`, `25`–`26` |
| Test | `verification/tests/06`, `07`, `11`, `18` |
| Benchmark | `verification/benchmarks/21`, `24` |
| Operations | `verification/operations/00_reset.sql`, `verification/operations/15_restore_disaster_recovery.sql` |

Tên file, số thứ tự và nội dung T-SQL được giữ nguyên. Mỗi script chỉ có một bản:
`canonical/` dùng triển khai, `verification/` dùng kiểm chứng và vận hành. Các bản
lịch sử được giữ trong Git, không sao chép thêm vào thư mục `legacy/`.

Liệt kê thứ tự cài mà không kết nối SQL Server:

```powershell
.\scripts\setup-database.ps1 -Provider Sqlcmd -DryRun
```

## An toàn

- Không chạy `verification/operations/00_reset.sql` trên database đang dùng.
- Không chạy benchmark hoặc restore drill trên môi trường production/database dùng chung.
- Không commit `.bak`, `.trn` hoặc dữ liệu backup thật.
- Nếu migration fail, dừng và xử lý lỗi SQL; không bỏ qua bước.
- Migration `23_least_privilege_login.sql` mặc định tạo user WITHOUT LOGIN và
  role EXECUTE. Login thật cần credential được cấp riêng; file mẫu Flask vẫn
  minh họa tài khoản `sa`, không tự chuyển sang quyền tối thiểu.

## Tài liệu liên quan

- [Migration guide](MIGRATION_GUIDE_SQLSERVER.md)
- [ERD và từ điển dữ liệu](../docs/ERD-DATA-DICTIONARY.md)
- [Quy ước T-SQL](../docs/CONVENTIONS.md)
- [Test backup/restore](../docs/BACKUP-TEST-CASES.md)
