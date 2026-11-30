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
| Backend unit và integration tests | Hiện định nghĩa 63 test | Chạy `py -m unittest discover -s backend/tests -t . -p "test_*.py" -v`; lượt cô lập mới nhất đạt 63/63 |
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
| Backend | **63/63 PASS, không skipped** với DB thật và tài khoản demo tạm |
| Collector | **7/7 PASS** |
| Cấu trúc và công cụ | Backend structure 3/3 PASS trong bộ backend 63/63; scripts 11/11 PASS, gồm installer/provider giả lập, fail-fast và cleanup failure |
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

Log cục bộ không commit: lượt xác minh sau review dùng
`.verification/20261129T140654Z-fabf972c76/` và
`.verification/20261129T140933Z-75841d7f84/`. Báo cáo đọc được và giới hạn phép đo:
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

### Lịch sử ghi nhận tới 2026-11-19 (được thay thế bởi trạng thái và bằng chứng mới hơn ở trên)

#### Các hạng mục đã hoàn thiện tại thời điểm ghi nhận

- **Lõi T-SQL & Bảo mật (`database/19_security_and_core_fixes.sql`)**:
  - `usp_health_check`, `usp_authenticate_collector_agent` (cập nhật `last_heartbeat_at`), `usp_record_telemetry` có nested-safe transaction và tự phục hồi trạng thái node (`ONLINE`/`WARNING`/`CRITICAL`/`UNAVAILABLE`) + auto-resolve `NODE_UNAVAILABLE`.
  - Trigger `trg_audit_logs_immutable` (`AFTER UPDATE, DELETE`, mã lỗi `51090`), `trg_ticket_status_audit` đọc `SESSION_CONTEXT(N'actor_user_id')`.
  - Database role quyền tối thiểu `db_ar_imms_executor` (`GRANT EXECUTE`, `DENY UPDATE, DELETE ON dbo.audit_logs`).
  - Covering index `IX_telemetry_node_metric_time_inc` tối ưu snapshot & lịch sử telemetry.
- **Mở rộng đầy đủ 25 bảng (`database/20_extended_features_procedures.sql`)**:
  - Seed dữ liệu cho `containers`, `asset_specs`, `asset_network_interfaces`, `warranty_info`, `maintenance_histories`, `notifications`.
  - Digital Twin 5 cấp, điều hướng 3-click sơ đồ Tủ Rack U-slot, quản lý hạ tầng `Site/Room/Rack` & cập nhật/di dời Node (`usp_list_racks`, `usp_list_sites_and_rooms`, `usp_manage_hierarchy`, `usp_update_node`, `usp_list_containers`, `usp_restart_container`, `usp_register_node`), tra cứu & quản lý AR/QR (`usp_lookup_node_by_marker`, `usp_manage_marker`).
  - Vòng đời Alert đầy đủ `OPEN → ACKNOWLEDGED → RESOLVED → CLOSED` (cả mức `WARNING` và `CRITICAL` trong `usp_record_telemetry`, `usp_update_alert_status`) + Chuông thông báo (`usp_list_notifications`, `usp_mark_notification_read`).
  - Quy trình Ticket đầy đủ cho cả `SYSTEM_OPERATOR` & `FIELD_TECHNICIAN` (`usp_assign_ticket`, `usp_list_ticket_notes`, `usp_add_ticket_note`, `usp_submit_ticket_closure_request`, `usp_review_ticket_closure_request`, `usp_update_ticket_status`).
  - Quản lý ngưỡng cảnh báo (`usp_list_alert_thresholds`, `usp_update_alert_threshold`), tài sản & bảo hành (`usp_list_assets`, `usp_upsert_asset_warranty`, `usp_list_maintenance_histories`), báo cáo PUE/Capacity/Trends & tổng hợp 4 cấp `Site/Room/Rack/Node` (`usp_get_analytics_summary`, `usp_get_capacity_report`, `usp_get_telemetry_history`, `usp_get_hierarchical_report`), và quản trị Admin + Collector Agents (`usp_list_users`, `usp_manage_user`, `usp_list_audit_logs`, `usp_list_assignable_technicians`, `usp_list_collector_agents`, `usp_manage_collector_agent`).
- **Real-time Streaming & Collector Container Sync**:
  - Backend Flask `GET /api/stream` (SSE `EventHub`) + Next.js BFF `web/app/api/stream/route.ts` giúp Dashboard tự cập nhật tức thì khi có telemetry/alert/ticket mới (kèm fallback polling 5s).
  - Collector `collector/agent.py` đồng bộ tự động cả telemetry hệ thống và Docker container stats (`POST /telemetry/containers`).
- **SQL Server Agent & Backup/Restore**:
  - Đã tạo và kích hoạt 5 job: `AR_IMMS_Check_Stale_Nodes`, `AR_IMMS_Job_Full_Backup`, `AR_IMMS_Job_Diff_Backup`, `AR_IMMS_Job_Log_Backup`, `AR_IMMS_Job_Cleanup_Old_Backups`.
  - Đã sửa lỗi `QUOTED_IDENTIFIER` cho `usp_check_stale_nodes` và `trg_alert_audit` tương thích filtered unique index `UX_alerts_one_open`; `database/11_test_heartbeat_job.sql` **PASS** (job chuyển node stale sang `UNAVAILABLE` sau ~9s, chỉ tạo đúng 1 alert chống trùng, `run_status = 1`).
  - Đã chạy kiểm chứng tạo Full/Diff/Log backup trong `backups/` và diễn tập khôi phục sang `AR_IMMS_RestoreTest` (`DBCC CHECKDB` sạch, `25/25` bảng).
- **Web Command Center & Mobile Web AR (`web/`)**:
  - Gỡ tiêu đề trang trí “Phân hệ/Modules” khỏi thanh điều hướng, giữ nguyên các mục phân hệ và nhãn truy cập.
  - BFF catch-all `web/app/api/[...path]/route.ts`, `POST /api/nodes` và `POST /api/telemetry/batch`.
  - Nút chuyển đổi ngôn ngữ **EN / VI** (`web/lib/i18n.ts`).
  - 5 phân hệ: **Overview & Digital Twin** (drill-down container, biểu đồ SVG lịch sử, onboard node cấp API key, ngưỡng cảnh báo, xác nhận cảnh báo, phân trang `25` mục/trang & luồng ticket Operator/Technician), **AR / QR Scanner** (`ArScannerTab` hỗ trợ camera/BarcodeDetector + preset marker testbed + HUD overlay), **Assets & Maintenance** (`AssetsTab`), **Analytics & PUE** (`AnalyticsTab` + xuất CSV UTF-8 BOM báo cáo 4 cấp), và **Admin & Audit** (`AdminTab` + phân trang `audit_logs` & xuất CSV UTF-8 BOM).
  - Tối ưu frontend chịu tải: tab-aware lazy polling (chỉ gọi API cần cho tab đang mở), SSE debounce `1500ms`, lưu phiên `sessionStorage` tự dọn khi 401/logout.
- **Scale Architecture, Columnstore & Least-Privilege (`database/22_scale_architecture.sql`, `23_least_privilege_login.sql`, `24_scale_benchmark_1m.sql`)**:
  - Bảng snapshot O(1) `dbo.node_latest_metrics` + cập nhật `dbo.vw_latest_telemetry` & `usp_record_telemetry`.
  - Partition `telemetry_metrics` theo tháng (`PF_TelemetryMonth`/`PS_TelemetryMonth`, PK `(id, timestamp)`, aligned indexes), bảng staging `dbo.telemetry_metrics_archive_staging` và `dbo.usp_purge_telemetry_partition` dùng `SWITCH PARTITION` tức thời.
  - Nonclustered Columnstore Index `NCCI_telemetry_analytics` phục vụ tổng hợp phân tích quy mô lớn.
  - `dbo.usp_record_telemetry_batch` (`OPENJSON`, rollback nguyên tử nếu có item sai, mã lỗi `51032`) nối với `POST /telemetry/batch` và collector `USE_BATCH=1`.
  - Bổ sung chỉ mục vận hành (`IX_agents_api_key_hash`, `IX_alerts_status_triggered`, `IX_tickets_status_created`, `IX_tickets_node_id`, `IX_notifications_user_read`) và phân trang `OFFSET...FETCH` + lọc tại SQL (`@node_id`, `@rack_id`) cho `usp_list_nodes_latest`, `usp_list_alerts`, `usp_list_tickets`, `usp_list_audit_logs`.
  - User quyền tối thiểu `ar_imms_app` thuộc role `db_ar_imms_executor` (`database/23_least_privilege_login.sql`).
- **Security Hardening, Session/MFA/Recovery & Bàn giao ca (`database/25_password_recovery.sql`, `26_security_hardening.sql`, `backend/security.py`, `docs/SECURITY-REVIEW.md`)**:
  - Quản lý phiên JWT có trạng thái (`auth_sessions`, `usp_validate_auth_session`, thu hồi phiên khác / đăng xuất fail-closed), trigger `trg_users_revoke_changed_credentials` tự tăng `security_version` khi đổi mật khẩu/role/trạng thái.
  - MFA TOTP + 10 backup codes cho `ADMINISTRATOR`, luồng yêu cầu cấp tài khoản & khôi phục mật khẩu 1 lần (`usp_request_account_access`, `usp_review_account_access_request`, `usp_issue_password_recovery`, `usp_redeem_password_recovery`), sổ bàn giao ca (`shift_handover_notes`).
  - Bảo vệ chống BOLA (`usp_authorize_ticket_write`, `usp_authorize_container_restart`), rate limiter `AttemptLimiter`, giới hạn kích thước JSON `1 MiB`, header `no-store`/`nosniff`, chống SSRF proxy & CSV Formula Injection.
  - Tự động đồng bộ mật khẩu dev qua `AR_IMMS_DEV_PASSWORD` trong `.env` (`sync_dev_passwords` khi `create_app()` khởi chạy, thay thế `scripts/set_dev_passwords.py`).

#### Bằng chứng kiểm chứng (2026-11-19)

- **Compose smoke (`.\scripts\test-compose.ps1`)**: **PASS** (SQL Agent chạy, giới hạn RAM 3072 MB trong container 4 GiB, backup bind mount).
- **Backup/Restore & Agent Jobs**: **PASS** — cả 4 job backup (`Full`, `Diff`, `Log`, `Cleanup`) chạy thành công (`run_status = 1`), sinh `.bak`/`.trn` trong `backups/`; restore chuỗi `Full → Diff → Log` vào `AR_IMMS_RestoreTest` ở trạng thái `ONLINE`, `DBCC CHECKDB` 0 lỗi, `25/25` bảng khớp.
- **SQL Verification & Benchmark**:
  - `database/06_verify_seed_data.sql`: **PASS**.
  - `database/07_test_normalized_schema.sql`: **PASS** (3/3 ca kiểm thử).
  - `database/11_test_heartbeat_job.sql`: **PASS** (SQL Agent Job `AR_IMMS_Check_Stale_Nodes` đạt `run_status = 1`).
  - `database/18_test_retention_batch.sql`: **PASS** (`rows_deleted = 25000`, `remaining_rows = 0`).
  - `database/22_scale_architecture.sql`: **PASS** (idempotent qua 2 lần chạy liên tiếp; `usp_purge_telemetry_partition @partition_number = 2` thực thi `SWITCH PARTITION` sạch trong transaction rollback).
  - `database/23_least_privilege_login.sql`: **PASS** (`EXECUTE AS USER = N'ar_imms_app'` chạy thành công `usp_health_check` & `usp_list_nodes_latest`; bị từ chối `SELECT dbo.users` và `DELETE dbo.audit_logs` với lỗi SQL `229`).
  - `database/24_scale_benchmark_1m.sql` (**1,000,060 dòng** trải trên 4 partition tháng trong transaction rollback):
    - Đọc snapshot mới nhất: `[1A]` legacy `ROW_NUMBER` (Scan count 20, `4,747` logical reads, `9,456` read-ahead, `1,653 ms` CPU / `915 ms` elapsed) → `[1B]` O(1) `dbo.node_latest_metrics` (Scan count 1, **`2` logical reads** trên `node_latest_metrics` + `32` key-lookup reads trên `metric_types`, **`0 ms` CPU / `0 ms` elapsed**).
    - Tổng hợp toàn bảng: `[2A]` Rowstore (`4,747` logical reads, `269 ms` CPU / `70 ms` elapsed) → `[2B]` Columnstore `NCCI_telemetry_analytics` (`Segment reads 1`, `4,728` logical reads + `10` lob reads trong transaction chưa commit, **`131 ms` CPU** / `131 ms` elapsed).
    - Partition Pruning 1 tháng `[3]` (`250,000` dòng tháng `2026-10`): Scan count 1, **`1,186` logical reads**, `24 ms` CPU / `26 ms` elapsed.
- **Collector unit tests (`unittest discover -s collector/tests`)**: **7/7 PASS** (gồm test batch endpoint, fallback `404` và parser Docker stats/host specs).
- **Backend suite (`unittest discover -s backend -p "test_*.py" -v`)**: **53/53 PASS, 0 skipped** (gồm `test_auth_api.py`, `test_dashboard_api.py`, `test_telemetry_api.py`, `test_security_regressions.py`).
- **Frontend check & security tests (`cd web && npm test && npx tsc --noEmit`)**: **6/6 PASS** (chống SSRF proxy & CSV formula injection) + `tsc --noEmit` (`noUnusedLocals`/`noUnusedParameters`) sạch (`0` lỗi) + security headers (`next.config.mjs`).
- **Next.js build (`cd web && npm run build`)**: **PASS** (TypeScript strict + Turbopack build sạch).

#### Việc còn lại tại thời điểm ghi nhận

- Thực hiện kiểm thử cài đặt trên máy thứ hai theo `docs/SETUP-WINDOWS.md` và ghi nhận kết quả tại mục 7 của tài liệu.
- Commit/push nhánh `dev-hoangminh-flask`, thực hiện kịch bản demo trên trình duyệt (`http://localhost:3000`) theo `docs/DEMO.md`, quay video và hoàn thiện báo cáo/slide vấn đáp.

### Cập nhật 2026-11-30

- Hòa `origin/develop` vào `dev-hoangminh-flask` để giải quyết xung đột PR #35.
- Backend tests không cần SQL live: `py -m unittest backend.tests.test_auth_api backend.tests.test_config backend.tests.test_dashboard_api backend.tests.test_db_gateway backend.tests.test_security_regressions backend.tests.test_structure -v` — **53 tests, 32 PASS, 21 SKIPPED** do thiếu `AR_IMMS_DEV_PASSWORD`.
- `py -m compileall -q backend` và `git diff --cached --check` — **PASS**.
- Full backend discovery bị chặn ở `TelemetryApiTest.setUpClass`: SQL Server từ chối user `sa` (18456); không phải lỗi assertion của merge.
