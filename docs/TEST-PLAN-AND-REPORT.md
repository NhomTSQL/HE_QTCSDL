# Kế hoạch và báo cáo kiểm thử

## Nguyên tắc

Mỗi kết quả phải ghi lệnh/kịch bản, môi trường, ngày và PASS/FAIL/SKIPPED. Có code không đồng nghĩa đã kiểm chứng.

## Kiểm thử tự động

| Khu vực | Lệnh | Điều kiện |
|---|---|---|
| Backend | `py -m unittest discover -s backend/tests -t . -p "test_*.py" -v` | Python dependencies; một số test cần SQL Server/schema |
| Collector | `py -m unittest discover -s collector/tests -v` | Collector dependencies |
| Frontend tests | `cd web; npm test` | Node dependencies |
| TypeScript | `cd web; npx tsc --noEmit` | Node dependencies |
| Build | `cd web; npm run build` | Node dependencies và env phù hợp |

## Kiểm thử SQL Server

- `06_verify_seed_data.sql`: seed expected.
- `07_test_normalized_schema.sql`: ràng buộc/normalization.
- `11_test_heartbeat_job.sql`: stale-node và job result.
- `18_test_retention_batch.sql`: retention/batch rollback.
- `21_performance_benchmark.sql`: baseline query.
- `24_scale_benchmark_1m.sql`: scale/partition/columnstore; chạy riêng.
- `15_restore_disaster_recovery.sql`: restore vào DB thử nghiệm.

## Smoke checks

```powershell
.\scripts\test-health.ps1
.\scripts\test-compose.ps1
```

## Checklist regression

- health thành công khi SQL Server/schema sẵn sàng;
- login và session invalid/expired bị từ chối;
- collector thiếu/sai API key bị từ chối;
- telemetry invalid không gọi thành công procedure;
- batch quá giới hạn bị từ chối;
- role không đủ quyền không thực hiện được thao tác;
- audit không bị update/delete;
- API route và response contract không thay đổi;
- frontend không truy cập SQL Server trực tiếp.

## Baseline trước ngày 2026-11-29

Baseline trước đợt dọn tài liệu/backend: backend discovery được gọi nhưng môi trường chưa có database/schema sẵn sàng; log có cảnh báo bỏ qua dev password sync và lỗi authentication procedure. Vì vậy chưa ghi PASS cho backend integration, SQL Server verification, backup/restore hoặc frontend build khi chưa chạy lại lệnh trong môi trường đầy đủ.

## Báo cáo ngày 2026-11-29

Đã chạy lại với SQL Server Developer cô lập: backend 63/63 không skipped,
collector 7/7, 4 verifier SQL và 19 migration chạy hai lần đều PASS. Frontend 6/6
security tests, TypeScript và production build PASS. Luồng collector/BFF/Flask/SQL,
ticket/audit qua HTTP, restore Full/Diff/Log với CHECKDB và benchmark 50k/1M cũng
đã chạy thành công. Tiến độ tóm tắt ở [STATUS.md](STATUS.md); lệnh, số liệu và giới hạn được ghi bên dưới.

Hai chế độ chạy độc lập, chỉ dùng container tạm do công cụ tự tạo:

```powershell
.\.venv\Scripts\python.exe scripts\verify-isolated.py
.\.venv\Scripts\python.exe scripts\verify-isolated.py --phase operations
```

Chế độ `operations` cần frontend đã build. Tool không sửa `.env`, không reset
container/database hiện có, không dùng SQL Server Express thay Developer và không
ghi password tạm vào báo cáo. Log nằm trong `.verification/` (Git ignore). Chạy
HTTP không thay thế nghiệm thu giao diện bằng trình duyệt hoặc máy thứ hai.

## Phát hiện và cách xử lý

1. `.venv` thiếu PyJWT/cryptography/requests/psutil: cài theo requirements backend và collector; `pip check` không phát hiện xung đột.
2. Dependencies frontend chưa khớp lockfile: chạy `npm.cmd ci --no-audit --no-fund`.
3. `.next/dev/types` còn route từ nhánh khác: chuyển cache sang thư mục con của `node_modules/.cache`, rồi build lại. Không sửa source/typecheck để che lỗi cache.
4. Commit chuyển cấu trúc SQL trước đó đã xóa script cũ nhưng `.gitignore` bỏ qua thư mục mới. Khôi phục từ `1946525`, kiểm tra nội dung byte-for-byte; phân loại 19 canonical và 8 verification. Bản archive trùng lặp đã được dọn theo yêu cầu; lịch sử nằm trong Git. Không chỉnh nội dung T-SQL.
5. Hướng dẫn đang trỏ `migrations/` nhưng runner và test hiện có dùng `canonical/verification`. Thống nhất theo runner/test, không tạo chuỗi migration thứ hai.
6. Docker Desktop ban đầu chưa chạy. Sau khi khởi động, Compose DB ở `localhost:1434` từ chối password sa hiện có ngay cả với healthcheck trong container. Không đặt lại password hoặc xóa volume; dùng container Developer tạm với password chỉ tồn tại trong tiến trình.
7. Review chỉ ra cleanup failure chưa làm verifier thất bại. Hai regression test đã tái hiện mã thoát 0 sai; sửa để trả 1 khi Docker cleanup lỗi/timeout. Sau sửa: bốn test cleanup PASS, toàn bộ `scripts/tests` sau cùng 10/10 PASS. Không chạy lại CSDL chỉ để kiểm tra nhánh lỗi giả lập này.
8. Review PR phát hiện direct Flask entrypoint đã đổi binding mặc định và installer đưa SQLCMD password vào process arguments. Entrypoint nay mặc định loopback nhưng vẫn đọc `FLASK_HOST`/`PORT`; installer dùng `SQLCMDPASSWORD` tạm thời. Regression tests kiểm tra binding mặc định/override, không truyền password bằng `-P`, và fail-fast cho cả hai provider.

## Môi trường và lệnh

Windows, Python 3.14 trong `.venv`, Next.js 16.4.6; SQL Server 2022 Developer trong container riêng (plan build 16.0.4305.5), cap 4 GiB/container và MSSQL memory limit 2048 MB. Cổng chỉ bind loopback, password và JWT secret sinh ngẫu nhiên, không sửa `.env`. Frontend dùng production build và proxy tới Flask trên cổng riêng.

```powershell
.\.venv\Scripts\python.exe scripts\verify-isolated.py
.\.venv\Scripts\python.exe scripts\verify-isolated.py --phase operations
.\.venv\Scripts\python.exe -m unittest discover -s scripts/tests -v
cd web
npm.cmd test
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

`operations` cần frontend đã build. Docker và image `mcr.microsoft.com/mssql/server:2022-latest` phải có sẵn. Hai chế độ chạy độc lập, chỉ tạo/dọn container do chính tiến trình tạo. Lượt xác minh mới nhất chạy cả integration và operations sau các review fix.

## Bằng chứng

| Khu vực | Kết quả |
|---|---|
| Cài mới SQL | 19/19 migration PASS |
| Chạy lại SQL | 19/19 migration PASS lần hai |
| SQL tests | 06, 07, 11, 18 PASS; kiểm tra heartbeat SQL Agent thực tế |
| Backend | 63/63 PASS, không skipped, dùng database thật trong lượt cô lập mới nhất |
| Collector | 7/7 PASS |
| Cấu trúc/backend | 3/3 PASS, nằm trong bộ 63 test backend tích hợp |
| Scripts | 11/11 PASS: inventory, cleanup và installer/provider giả lập gồm cả nhánh fail-fast |
| Frontend | 6/6 security tests; TypeScript và production build PASS |
| HTTP | Next BFF → Flask → SQL; login ba role, 401/403, collector thật, alert, ticket và audit PASS |
| Restore | Full → Diff → Log, DB ONLINE, CHECKDB không lỗi, số bảng khớp, đủ ba row đánh dấu từng giai đoạn |
| Benchmark | 50 nghìn và 1 triệu dòng; IO/time và actual execution plans đã lưu; transaction rollback |
| Cleanup | Cả hai lượt container thật đều dọn thành công |

Log chỉ giữ cục bộ, Git ignore:

- `.verification/20261129T140654Z-fabf972c76/`: migrations, rerun, verifier SQL, backend và collector.
- `.verification/20261129T140933Z-75841d7f84/`: HTTP production, backup/restore và benchmark.
- Mỗi thư mục có `results.json`, mã thoát/thời gian từng lệnh và log chi tiết. Không commit backup hoặc secrets.

## Benchmark một lượt trên dữ liệu thử

Script 24 thêm 1.000.000 dòng trước đo, rollback sau đo. Có bật actual execution plan và STATISTICS IO/TIME; đây là một lượt đo có instrumentation, không phải phân bố p50/p95 hoặc cam kết tải sản xuất.

| Truy vấn | CPU (ms) | Elapsed (ms) | Ghi chú IO |
|---|---:|---:|---|
| Legacy ROW_NUMBER snapshot | 2147 | 479 | telemetry_metrics: 5120 logical reads |
| Snapshot node_latest_metrics | 0 theo độ phân giải SQL | 0 theo độ phân giải SQL | snapshot: 2 reads; metric_types: 32 reads |
| Rowstore aggregation | 331 | 89 | telemetry_metrics: 5120 reads |
| Columnstore aggregation | 142 | 160 | telemetry_metrics: 4728 reads, thêm 14 LOB reads |
| Một tháng 2026-10 | 36 | 34 | telemetry_metrics: 1183 reads |

Không diễn giải số làm tròn 0 ms là truy vấn không tốn thời gian. Trong lượt này Columnstore giảm CPU nhưng elapsed cao hơn rowstore; không kết luận mọi truy vấn đều nhanh hơn. Plan và số liệu thô nằm trong `benchmark-24.log` (khoảng 195 KB).

## Phần còn lại

Cần khớp lại credential của volume SQL Server cục bộ bằng quy trình quản trị phù hợp trước khi dùng demo hiện hữu; kết quả container cô lập không tự sửa cấu hình này. Chưa thực hiện đặt lại tài khoản hoặc reset DB. Chưa xác nhận UI tương tác bằng trình duyệt/mobile, quét camera/QR, máy thứ hai, Jira, video và báo cáo cuối kỳ. Build còn cảnh báo React 18 sẽ hết hỗ trợ trong Next.js 17; không đổi major dependencies trong đợt kiểm chứng.

## Kiểm tra entrypoint cài đặt

Bổ sung ba test PowerShell với provider giả lập. Đã tái hiện và sửa hai lỗi:
script tạo database phải kết nối `master` trước, và nhánh `Invoke-Sqlcmd` phải
thực sự gọi module với `-InputFile`/`-AbortOnError`, thay vì gửi nguyên file có
`GO`/`:setvar` cho `ExecuteNonQuery`. Bộ kiểm tra cũng xác nhận dừng ngay sau
migration đầu tiên lỗi. Sau sửa, `scripts/tests` đạt 10/10. Đường module được
kiểm tra điều phối bằng mock; không tuyên bố đã chạy module SqlServer thật trong
môi trường hiện tại. Nội dung 27 script T-SQL không thay đổi.

## Kiểm tra sau dọn file trùng lặp

Đã xóa 27 bản SQL trùng trong `database/legacy/` và 9 bản backend/test cũ.
Giữ nguyên 27 script đang sử dụng, các module `backend/api`, `core`, `db`,
`tools`, bộ test `backend/tests` và entrypoint `backend/app.py`.

Lệnh đã chạy sau khi dọn:

```powershell
.\.venv\Scripts\python.exe -m unittest backend.tests.test_config backend.tests.test_db_gateway backend.tests.test_security_regressions backend.tests.test_structure -v
```

Kết quả tại thời điểm dọn: **30/30 PASS**, không kết nối SQL Server thật. Test cấu trúc đã tái hiện
file trùng trước khi xóa, sau đó xác nhận chỉ còn một bản cho mỗi script SQL và
không còn module/test kiểu cũ. Sau đó đã chạy lại SQL Server cô lập với bộ 63/63
backend và 11/11 script test PASS; log mới nhất nằm tại `.verification/` như ghi
trong [STATUS.md](STATUS.md).
