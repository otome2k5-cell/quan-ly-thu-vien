# Thư viện Trường Đại học Hải Phòng

Ứng dụng web quản lý tài liệu in, kho sách và mượn trả tại quầy. Xem [kế hoạch](plan.md), [sơ đồ use case](so-do-use-case-thu-vien.drawio) và [sơ đồ lớp](so-do-lop-thu-vien.drawio).

## Chạy bản demo trên Windows

Cần Python 3.10 trở lên. Chạy PowerShell tại thư mục dự án.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

Mở [http://127.0.0.1:8000](http://127.0.0.1:8000). Mật khẩu mặc định của tài khoản demo là `123456`.

Chạy `.\.venv\Scripts\python.exe manage.py import_dhhp_catalog` để nhập 22 đầu sách từ danh mục bổ sung của Thư viện Trường Đại học Hải Phòng ([đợt 1](https://lib.dhhp.edu.vn/ContentBrowser.aspx?catid=3100&contentid=4379) và [đợt 2](https://lib.dhhp.edu.vn/ContentBrowser.aspx?catid=3100&contentid=4383)) vào cơ sở dữ liệu Django đang dùng. Có thể chạy lại lệnh mà không tạo đầu sách trùng. Lệnh chỉ nhập thông tin thư mục, còn thủ thư đăng ký từng bản sách vật lý khi có dữ liệu kiểm kê.

Để thử mượn trả với các đầu sách này, chạy `.\.venv\Scripts\python.exe manage.py import_dhhp_catalog --demo-copies` khi `DJANGO_DEBUG=1`. Lệnh thêm hai bản sách mẫu cho mỗi đầu sách, với mã bắt đầu bằng `DEMO-DHHP-` và vị trí `Kho mẫu DHHP`.

Ảnh bìa trong `library/static/library/book-covers/` dùng mã đầu sách làm tên tệp. Nguồn ảnh theo phần cuối của mã đầu sách:

- `01`, `02`, `03` từ [Hướng dẫn thiết kế công trình thể thao](https://lib.dhhp.edu.vn/ContentBrowser.aspx?contentid=4378), [Giáo trình Khởi sự kinh doanh](https://lib.dhhp.edu.vn/ContentBrowser.aspx?contentid=4385) và [Giáo trình Văn hóa ẩm thực Việt Nam](https://lib.dhhp.edu.vn/ContentBrowser.aspx?contentid=4372) của thư viện trường.
- `06` từ [NXB Đại học Sư phạm](https://nxbdhsp.edu.vn/san-pham/giao-tiep-su-pham.599).
- `09` từ [Fahasa](https://www.fahasa.com/ke-toan-thue-trong-dn-ky-nang-quyet-toan-thue.html).
- `11` đến `15` từ [NXB Chính trị quốc gia Sự thật](https://www.nxbctqg.org.vn/phat-hanh-bo-giao-trinh-ly-luan-chinh-tri-danh-cho-bac-dai-hoc.html).

| Tài khoản | Quyền |
|---|---|
| `sinhvien` | Tra cứu danh mục, xem hạn trả và lịch sử mượn cá nhân. |
| `thuthu` | Quản lý đầu sách, bản sách và hồ sơ bạn đọc. Lập phiếu, trả từng bản, xem quá hạn và thống kê. |
| `quantri` | Tạo, chỉnh sửa hoặc vô hiệu hóa tài khoản, thay đổi vai trò và quy định mượn. |

Tra cứu danh mục mở cho khách. Bạn đọc đã đăng nhập chỉ xem được phiếu gắn với hồ sơ của mình. Để cho bạn đọc mới xem lịch sử, quản trị viên tạo tài khoản vai trò Bạn đọc và thủ thư liên kết tài khoản với hồ sơ.

Bản demo dùng SQLite nếu chưa cấu hình PostgreSQL. Dữ liệu mẫu là hư cấu và chỉ tạo được khi `DJANGO_DEBUG=1`. Dùng mã `DEMO-SV001` để thử giới hạn sinh viên và hồ sơ `DEMO-GV001` để lập phiếu cho giảng viên.

## Kết nối SQL Server Express

Máy phát triển dùng instance `.\SQLEXPRESS`, cơ sở dữ liệu `QuanLyThuVien` và xác thực Windows. Cần Microsoft ODBC Driver 17 for SQL Server. Có thể đặt `MSSQL_DRIVER` thành `ODBC Driver 18 for SQL Server` nếu máy dùng bản 18.

Nếu cài trên máy mới, tạo cơ sở dữ liệu bằng SSMS hoặc `sqlcmd` với tài khoản có quyền tạo database.

```powershell
sqlcmd -S '.\SQLEXPRESS' -E -C -b -Q "IF DB_ID(N'QuanLyThuVien') IS NULL EXEC(N'CREATE DATABASE [QuanLyThuVien]');"
```

Chạy các lệnh dưới đây trong cùng cửa sổ PowerShell để Django dùng SQL Server. Biến `MSSQL_TRUST_CERT` áp dụng cho instance phát triển cục bộ dùng chứng chỉ tự ký.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MSSQL_DB = 'QuanLyThuVien'
$env:MSSQL_TRUST_CERT = '1'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

Có thể đặt `MSSQL_HOST` và `MSSQL_PORT` cho instance khác. Khi dùng tài khoản SQL Server, truyền thông tin đăng nhập qua `MSSQL_USER` và `MSSQL_PASSWORD`. Với máy chủ có chứng chỉ hợp lệ, để trống `MSSQL_TRUST_CERT`. SQL Server sử dụng dữ liệu riêng của cơ sở dữ liệu đã chọn.

## Kết nối PostgreSQL

Tạo cơ sở dữ liệu và cấp quyền cho tài khoản ứng dụng. Đặt các biến môi trường sau trước khi chạy `manage.py migrate`.

```powershell
$env:POSTGRES_DB = 'library'
$env:POSTGRES_USER = 'library_app'
$env:POSTGRES_HOST = 'localhost'
$env:POSTGRES_PORT = '5432'
```

Cung cấp mật khẩu qua biến `POSTGRES_PASSWORD`. Khi triển khai thật, đặt `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` và `DJANGO_ALLOWED_HOSTS`, chạy `collectstatic` và phục vụ ứng dụng qua WSGI với HTTPS. Tạo tài khoản quản trị bằng `manage.py createsuperuser`. Chỉ dùng quy định mượn đã được thư viện xác nhận.

## Triển khai Django lên Vercel

Tạo dự án Vercel với mã nguồn tại thư mục chứa `manage.py`. Kết nối PostgreSQL trực tuyến, chẳng hạn Neon từ mục Storage, rồi đặt các biến cho môi trường Production. Bật **Automatically expose System Environment Variables** trong cài đặt dự án.

| Biến | Giá trị |
|---|---|
| `DATABASE_URL` | Chuỗi kết nối PostgreSQL do nhà cung cấp cấp. |
| `DJANGO_SECRET_KEY` | Khóa ngẫu nhiên riêng cho bản triển khai. |
| `DJANGO_DEBUG` | `0`. |
| `DJANGO_ALLOWED_HOSTS` | Tên miền riêng nếu có, phân tách bằng dấu phẩy. Django đọc thêm các tên miền do Vercel cung cấp. |

Trên máy phát triển, cấu hình `DATABASE_URL` bằng kết nối trực tiếp tới PostgreSQL đích rồi chạy `manage.py migrate` trước khi mở web. Nếu cần chuyển dữ liệu đang dùng trên SQL Server, xuất dữ liệu trong phiên PowerShell đang cấu hình SQL Server, không đặt `DATABASE_URL` trong phiên xuất.

```powershell
.\.venv\Scripts\python.exe -X utf8 manage.py dumpdata --natural-foreign --exclude contenttypes --exclude auth.permission --exclude sessions --output "$env:TEMP\quan-ly-thu-vien.fixture.json"
```

Trong phiên đã cấu hình `DATABASE_URL`, chạy `manage.py loaddata` với đường dẫn tệp vừa xuất. Chỉ nhập vào cơ sở dữ liệu mới đã chạy migrate. Tệp xuất chứa dữ liệu tài khoản và lịch sử mượn, vì vậy lưu tạm ngoài mã nguồn. Đổi mật khẩu tài khoản demo có quyền quản trị hoặc thủ thư trước khi mở bản công khai. Kiểm tra danh mục, ảnh tĩnh, đăng nhập và ghi dữ liệu qua tên miền Vercel sau khi triển khai.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
```

Lập phiếu khóa hồ sơ bạn đọc và các bản sách theo thứ tự cố định trên PostgreSQL. Ràng buộc dữ liệu chỉ cho phép một chi tiết đang mượn trên mỗi bản. Hạn trả được lưu trên từng chi tiết khi lập phiếu, nên thay đổi quy định chỉ áp dụng cho lượt mượn sau này.
