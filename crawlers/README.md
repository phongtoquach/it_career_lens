# Crawlers

Thư mục này dành cho các script thu thập tin tuyển dụng.

- `topcv.py` và `vietnamworks.py` chứa logic thu thập theo từng nguồn.
- `normalize.py` chuẩn hóa dữ liệu từ các nguồn về cùng cấu trúc.
- `run.py` điều phối crawler và lưu tin vào SQLite.

Có thể chuyển logic từ các script xuất CSV hiện có vào đây khi tích hợp.
Đường dẫn SQLite dùng chung lấy từ `config.py`. Schema demo đi kèm chỉ có các cột cần cho trang thống kê.
