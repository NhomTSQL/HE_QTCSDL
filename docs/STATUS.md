# Trạng thái dự án AR-IMMS

Cập nhật: 2026-11-29 trên `dev-hoangminh-flask` (baseline `8203868`). Nội dung trạng thái chỉ được xem là đã kiểm chứng khi có lệnh/kịch bản, môi trường và kết quả tương ứng. Tài liệu trạng thái này không thay thế log kiểm thử hoặc Jira acceptance evidence.

## Kiến trúc hiện tại

- Database chạy/nộp: SQL Server Developer.
- Backend/API: Flask; nghiệp vụ dữ liệu gọi Stored Procedure trên SQL Server. SQLAlchemy quản lý connection pool và thực thi procedure.
- Frontend: Next.js BFF/dashboard; không kết nối SQL Server trực tiếp.
- Collector: Python + psutil, gửi telemetry qua HTTP bằng API key.
- Luồng chính:

```text
Next.js BFF → Flask REST API → SQL Server Stored Procedures
Collector ──HTTP + X-API-Key──> Flask REST API
```

## Trạng thái theo bằng chứng

| Hạng mục | Trạng thái | Cách xác minh / ghi chú |
|---|---|---|
| Bộ script SQL Server, migration và schema | Đã có trong repo | Xem `database/database.md`, migration guide, ERD/data dictionary; chạy trên SQL Server theo hướng dẫn |
| Backup, restore, SQL Agent, partition/Columnstore | Có script và tài liệu kiểm chứng | Kết quả phụ thuộc đúng cấu hình SQL Server; không suy ra đã chạy thành công chỉ từ sự tồn tại của script |
| Backend unit và integration tests | Hiện định nghĩa 61 test | Chạy `py -m unittest discover -s backend/tests -t . -p "test_*.py" -v`; 60/60 bên dưới là lượt trước khi thêm test cấu trúc mới, không phải kết quả 61/61 |
| Collector tests | Có bộ test | Chạy `py -m unittest discover -s collector/tests -v` |
| Frontend tests/type/build | Có scripts npm | Chạy `npm test`, `npx tsc --noEmit`, `npm run build` trong `web/` |
| Cài đặt trên máy thứ hai | Chưa ghi nhận tại đây | Ghi lại máy/môi trường và `/health` khi kiểm chứng xong |
| Demo và báo cáo cuối kỳ | Còn cần hoàn thiện theo kế hoạch nhóm | Xem `docs/DEMO.md` và backlog |

## Baseline cũ ngày 2026-11-23

- Backend baseline: `py -m unittest discover -s backend/tests -t . -p "test_*.py"` — **chưa xác nhận PASS**. Có log cảnh báo bỏ qua đồng bộ mật khẩu vì database/schema không sẵn sàng và lỗi `usp_authenticate_user`; cần chạy lại khi SQL Server và schema đã khởi tạo.
- Không ghi PASS cho collector, frontend, SQL Agent, backup/restore hoặc benchmark nếu chưa chạy các lệnh tương ứng trong môi trường hiện tại.

## Kết quả kiểm chứng ngày 2026-11-29

Đã sửa lỗi chuyển thư mục khiến script SQL không được đưa vào Git: quy tắc ignore
chặn các thư mục con `database/`. Khôi phục đủ 27 script từ commit `1946525`, giữ
nguyên nội dung T-SQL. Sau đợt dọn trùng, mỗi script chỉ có một bản tại
`canonical/`, `verification/tests/`, `verification/benchmarks/` hoặc
`verification/operations/`; lịch sử cũ có trong Git.

Môi trường lượt kiểm chứng: Windows, Python 3.14 trong `.venv`, Next.js 16.4.6, Docker SQL
Server 2022 Developer (execution plan build `16.0.4305.5`). Mỗi lượt kiểm chứng
dùng container riêng, cổng loopback ngẫu nhiên, giới hạn 4 GiB/container và 2048 MB
SQL Server. Password chỉ sinh trong tiến trình; không thay `.env` hoặc volume cũ.

| Kiểm tra | Kết quả đã chạy |
|---|---|
| Cài mới CSDL | 19/19 script `canonical/` PASS |
| Chạy lại migration | 19/19 script PASS lần thứ hai |
| SQL verifier | `06`, `07`, `11`, `18` PASS; bao gồm SQL Agent heartbeat/chống trùng và batch/retention |
| Backend | **60/60 PASS, không skipped** với DB thật và tài khoản demo tạm trong lượt trước khi thêm test cấu trúc thứ ba |
| Collector | **7/7 PASS** |
| Cấu trúc và công cụ | Backend structure 3/3 PASS trong lượt focused sau dọn; scripts 10/10 PASS, gồm installer/provider giả lập và cleanup failure |
| Frontend | **6/6 security tests PASS**, `tsc --noEmit` PASS, `npm run build` PASS |
| HTTP production | Next.js BFF → Flask → SQL: health, login 3 role, 401/403, collector gửi metric/cảnh báo, ticket assign → xử lý → ghi chú → yêu cầu đóng → phê duyệt → audit PASS |
| Backup/restore | Full → Differential → Log được restore vào `AR_IMMS_RestoreTest`, ONLINE; `DBCC CHECKDB` không lỗi, số bảng khớp, đủ ba bản ghi đánh dấu theo từng giai đoạn backup |
| Benchmark | Script `21` (50 nghìn dòng) và `24` (1 triệu dòng) PASS, rollback sau đo; đã lưu IO/time và actual execution plans |
| Dọn môi trường | Hai container kiểm chứng riêng đã được xóa sau khi chạy |

Lệnh tái lập từ gốc repo (Docker phải chạy, image SQL Server 2022 phải có sẵn;
phase operations cần frontend đã build):

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r collector/requirements.txt
cd web
npm.cmd ci
npm.cmd test
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe scripts\verify-isolated.py
.\.venv\Scripts\python.exe scripts\verify-isolated.py --phase operations
```

Log cục bộ không commit: `.verification/20261129T105954Z-e4bc030486/` và
`.verification/20261129T114901Z-5eeff9ddae/`. Báo cáo đọc được và giới hạn phép đo:
[TEST-PLAN-AND-REPORT.md](TEST-PLAN-AND-REPORT.md).

### Việc vẫn cần xử lý

- **Cấu hình DB cục bộ:** trong lượt kiểm chứng 2026-11-29, container Compose tại
  `localhost:1434` từ chối password `sa` và báo unhealthy. Chưa ghi nhận đã sửa.
  Không đặt lại tài khoản hoặc xóa volume.
  Các kết quả PASS ở trên thuộc môi trường Developer cô lập, không phải container này.
- Chưa xác nhận máy thứ hai, tương tác UI bằng trình duyệt/mobile, quét camera/QR,
  video, báo cáo cuối kỳ hoặc trạng thái Jira.
- Benchmark là một lượt đo với execution-plan instrumentation, không phải cam kết
  tải sản xuất. Columnstore giảm CPU nhưng elapsed time trong lượt này cao hơn
  rowstore; không được kết luận mọi truy vấn đều nhanh hơn.
- Build có cảnh báo React 18 sẽ hết hỗ trợ trong Next.js 17; chưa nâng major version
  trong đợt kiểm chứng này.

## Dọn file trùng lặp

- Xóa 27 bản sao SQL trong `database/legacy/`, giữ đủ 19 script triển khai và 8
  script kiểm chứng/vận hành, không sửa nội dung T-SQL.
- Xóa 9 file backend/test kiểu cũ ở gốc `backend/`; giữ triển khai trong
  `api/`, `core/`, `tools/` và bộ test trong `tests/`. Giữ entrypoint `backend/app.py`.
- Đối chiếu AST các bản Python trước khi xóa; khác biệt chỉ là import/đường dẫn
  hoặc helper truy vấn đã được chuyển sang gateway chung.
- Sau dọn: 30/30 test backend không cần DB thật PASS. Các kết quả tích hợp 60/60,
  restore và benchmark ở trên thuộc lượt kiểm chứng trước khi dọn bản sao;
  không chạy lại migration/database chỉ cho thay đổi cấu trúc này.

## Cập nhật trạng thái

Khi hoàn tất một kiểm tra, ghi: ngày, commit/nhánh nếu hữu ích, lệnh hoặc kịch bản, môi trường (SQL Server/service/dependency), kết quả PASS/FAIL/SKIPPED và lỗi liên quan. Tách “đã có code” khỏi “đã kiểm chứng”.
