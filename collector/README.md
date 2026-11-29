# AR-IMMS Collector

Collector thu thập CPU / RAM / disk và nhiệt độ, rồi gửi theo chu kỳ 5 giây mặc
định. CLI bật batch tới `POST /telemetry/batch`; nếu endpoint trả 404/405 thì gửi
từng metric tới `POST /telemetry`. Với `USE_BATCH=0`, dùng đường gửi đơn ngay.

Nhiệt độ ưu tiên cảm biến; nếu không có và `COLLECTOR_SIMULATE_TEMP=1` (mặc định),
collector sinh giá trị mô phỏng từ CPU. Đặt `COLLECTOR_SIMULATE_TEMP=0` để bỏ qua
metric nhiệt độ khi không có cảm biến; không gọi giá trị mô phỏng là số đo thật.

Mỗi lần gửi kèm header `X-API-Key`; Flask dùng key này để tra
`data_collector_agents` và tự gán `node_id`, nên collector không cần đăng nhập.

## Cài đặt

```powershell
# Chỉ tạo .venv nếu chưa có môi trường dùng chung của dự án.
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r collector/requirements.txt
Copy-Item collector/.env.example collector/.env
```

Sửa `collector/.env` cho đúng môi trường. File này đã được `.gitignore`.
`API_KEY` không commit.

| Biến | Ý nghĩa | Mặc định |
| --- | --- | --- |
| `API_URL` | Endpoint nhận telemetry | `http://localhost:5000/telemetry` |
| `API_KEY` | API key của agent | — |
| `NODE_ID` | Node tương ứng với key | Bắt buộc số dương; file mẫu là `1` |
| `INTERVAL_SECONDS` | Chu kỳ gửi, giây | `5` |
| `QUEUE_FILE` | File queue offline | `telemetry-queue-node<N>.jsonl` |
| `QUEUE_MAX_ITEMS` | Số mẫu tối đa khi offline | `1000` |
| `USE_BATCH` | Gửi batch; fallback 404/405 sang gửi đơn | `1` khi chạy CLI |
| `BATCH_API_URL` | Endpoint batch tùy chỉnh | `<API_URL>/batch` |
| `SYNC_CONTAINERS` | Thu thập/gửi trạng thái container | `1` khi chạy CLI |
| `CONTAINERS_API_URL` | Endpoint container tùy chỉnh | `<API_URL>/containers` |
| `SYNC_HOST_SPECS` | Gửi thông số host/NIC theo chu kỳ | `1` khi chạy CLI |
| `HOST_API_URL` | Endpoint thông số host tùy chỉnh | `<API_URL>/host` |
| `COLLECTOR_SIMULATE_TEMP` | Nhiệt độ mô phỏng nếu thiếu cảm biến | `1` |

`API_KEY` phải khớp hash SHA-256 trong `data_collector_agents` (xem
`database/canonical/08_dev_node_api_key.sql`). Key sai bị Flask trả `401`.

`NODE_ID` không cấu hình sẽ thành `0` và CLI từ chối chạy. Đường dẫn queue tương
đối tính từ thư mục làm việc: CLI mặc định `telemetry-queue-node<N>.jsonl`, còn
file `.env.example` đặt `telemetry-queue.jsonl`. Chỉ sao chép file mẫu khi chưa có
`collector/.env`; biến môi trường đã đặt trong tiến trình được ưu tiên.

## Chạy

```powershell
.\.venv\Scripts\python.exe collector/agent.py
```

Nhấn `Ctrl+C` để dừng.

## Offline queue

Collector phân biệt ba kết quả khi gửi:

| Kết quả | Xử lý |
| --- | --- |
| `2xx` | Bỏ khỏi queue, coi như đã ghi |
| Mất mạng / timeout / `5xx` | Tối đa 4 lần thử/request, timeout 5 giây; nghỉ 0.5s, 1s, 2s giữa các lần; còn lỗi thì giữ metric trong queue |
| `4xx` | Không retry mẫu bị từ chối; riêng batch 404/405 chuyển sang endpoint đơn |

Queue lưu dạng JSONL, nạp lại khi khởi động nên mẫu chưa gửi được vẫn còn sau
khi restart. Giới hạn `QUEUE_MAX_ITEMS` (mặc định 1000), mẫu cũ nhất bị loại khi
vượt ngưỡng.

Queue áp dụng cho metric telemetry, không phải mọi request đồng bộ host/container.
Chưa có idempotency key: nếu server đã ghi nhưng phản hồi bị mất, retry có thể
ghi lặp. Không coi buffer là bảo đảm không mất dữ liệu hoặc exactly-once.

## Test

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s collector/tests -v
```

Test dùng HTTP server nội bộ, không gọi SQL Server thật.

