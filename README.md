# IT Career Lens

Ví dụ Flask render HTML ở server và dùng fetch() để lọc số tin tuyển dụng theo thành phố. File SQLite đi kèm có bốn tin mẫu và schema tối giản cho trang thống kê.

## Chạy trên Windows

Giải nén, mở terminal tại thư mục chứa run.py và kích hoạt môi trường ảo của dự án, sau đó chạy:

```powershell
py -m pip install -r requirements.txt
py run.py
```

Mở http://127.0.0.1:8000/demand. Có thể đổi port trong config.py. Nếu file hosts của Windows đã ánh xạ it-career-lens.test tới 127.0.0.1, mở http://it-career-lens.test:8000/demand.

## Luồng xử lý

- run.py gọi create_app() trong app/__init__.py.
- create_app() nạp config.py và đăng ký hai Blueprint.
- GET /demand gọi service thống kê rồi render bảng bằng Jinja.
- Khi bấm Lọc, JavaScript gọi GET /api/stats/demand với tham số city rồi cập nhật bảng.
- Cả hai route dùng chung app/services/analytics.py để đọc SQLite.

## Các thư mục tích hợp tiếp theo

- `crawlers/` chứa hướng dẫn tổ chức code thu thập và chuẩn hóa tin.
- `ml/` chứa hướng dẫn tổ chức code chuẩn bị dữ liệu và huấn luyện.
- Flask chạy ngay với SQLite demo. Hai thư mục trên đã có khung để nhóm bổ sung code.
