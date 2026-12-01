from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from library.models import Account, Book, BorrowingPolicy, Copy, Loan, Reader, ReaderType
from library.services import issue_loan


BOOKS = [
    ("CNTT01", "Cơ sở dữ liệu", "Nguyễn Anh Minh", "Công nghệ thông tin", "A1"),
    ("CNTT02", "Nhập môn lập trình Python", "Trần Bảo Ngọc", "Công nghệ thông tin", "A2"),
    ("CNTT03", "Mạng máy tính căn bản", "Lê Đức Anh", "Công nghệ thông tin", "A2"),
    ("KT01", "Kinh tế vi mô", "Phạm Thảo Linh", "Kinh tế", "B1"),
    ("KT02", "Nguyên lý kế toán", "Bùi Thanh Hằng", "Kinh tế", "B2"),
    ("GD01", "Phương pháp nghiên cứu khoa học", "Hoàng Việt Dũng", "Giáo dục", "C1"),
    ("GD02", "Tâm lý học giáo dục", "Vũ Ngọc Mai", "Giáo dục", "C1"),
    ("VH01", "Văn hóa vùng duyên hải Bắc Bộ", "Đặng Hải Yến", "Văn hóa", "D1"),
    ("VH02", "Địa lý Hải Phòng", "Ngô Phương Thảo", "Văn hóa", "D2"),
]

CATALOG_GROUPS = [
    ("CN", "Công nghệ thông tin", "A3", "Đỗ Minh Quân", [
        "Thiết kế ứng dụng web", "Cấu trúc dữ liệu và giải thuật",
        "Khai phá dữ liệu thực hành", "Thiết kế trải nghiệm người dùng",
        "Kiểm thử phần mềm", "Nhập môn trí tuệ nhân tạo",
    ]),
    ("KQ", "Kinh tế và quản trị", "B3", "Nguyễn Thùy An", [
        "Quản trị doanh nghiệp", "Marketing số căn bản",
        "Kinh tế phát triển", "Tài chính cá nhân cho sinh viên",
        "Kế toán quản trị", "Khởi nghiệp và mô hình kinh doanh",
    ]),
    ("SP", "Giáo dục", "C2", "Phan Ngọc Thủy", [
        "Thiết kế bài giảng tương tác", "Đánh giá kết quả học tập",
        "Giáo dục hòa nhập", "Phát triển chương trình dạy học",
        "Tâm lý lứa tuổi học đường", "Công nghệ trong lớp học",
    ]),
    ("NV", "Văn học", "D3", "Lê Khánh Vy", [
        "Mùa gió ngoài cửa biển", "Thư gửi từ bến cảng",
        "Phố nhỏ sau cơn mưa", "Những trang viết về quê nhà",
        "Đọc và phân tích truyện ngắn", "Thi pháp thơ Việt Nam",
    ]),
    ("LS", "Lịch sử và địa lý", "E1", "Trần Quốc Bình", [
        "Hải Phòng qua các thời kỳ", "Địa lý kinh tế Việt Nam",
        "Làng nghề vùng đồng bằng Bắc Bộ", "Lịch sử hàng hải Việt Nam",
        "Đọc hiểu bản đồ địa hình", "Di sản đô thị ven biển",
    ]),
    ("TO", "Toán học và thống kê", "E2", "Bùi Hoàng Nam", [
        "Đại số tuyến tính ứng dụng", "Xác suất trong đời sống",
        "Giải tích cho sinh viên kỹ thuật", "Phân tích dữ liệu khảo sát",
        "Toán rời rạc", "Tối ưu hóa căn bản",
    ]),
    ("MT", "Môi trường và sinh học", "E3", "Đặng Hải Yến", [
        "Sinh thái học vùng cửa sông", "Bảo tồn đa dạng sinh học",
        "Biến đổi khí hậu ở đô thị ven biển", "Phân loại rác tại nguồn",
        "Thực vật học đại cương", "Quản lý tài nguyên nước",
    ]),
    ("NN", "Ngoại ngữ", "F1", "Đinh Thanh Hà", [
        "Tiếng Anh giao tiếp tại nơi làm việc", "Đọc hiểu tiếng Anh học thuật",
        "Tiếng Nhật nhập môn", "Tiếng Hàn cho người mới học",
        "Tiếng Trung giao tiếp trong du lịch", "Viết thư tín thương mại bằng tiếng Anh",
    ]),
    ("DL", "Du lịch và dịch vụ", "F2", "Võ Gia Hân", [
        "Tổ chức tour du lịch nội địa", "Nghiệp vụ lễ tân khách sạn",
        "Du lịch cộng đồng ven biển", "Văn hóa ẩm thực Hải Phòng",
        "Thuyết minh tuyến điểm du lịch", "Quản lý sự kiện căn bản",
    ]),
    ("KTU", "Kỹ thuật", "G1", "Mai Đức Khang", [
        "Vẽ kỹ thuật cơ khí", "Điện tử căn bản",
        "Vật liệu xây dựng", "Đo lường trong kỹ thuật",
        "Tự động hóa công nghiệp", "Sử dụng năng lượng hiệu quả",
    ]),
    ("PL", "Pháp luật và xã hội", "G2", "Hồ Mai Phương", [
        "Nhập môn xã hội học", "Pháp luật đại cương",
        "Quyền tác giả trong học thuật", "Hòa giải trong cộng đồng",
        "Đạo đức nghề nghiệp", "Truyền thông và dư luận xã hội",
    ]),
    ("KN", "Kỹ năng học tập", "G3", "Vũ Minh Anh", [
        "Kỹ năng thuyết trình", "Viết báo cáo học thuật",
        "Quản lý thời gian khi học đại học", "Đọc và ghi chú hiệu quả",
        "Làm việc nhóm trong dự án", "Chuẩn bị hồ sơ thực tập",
    ]),
]


class Command(BaseCommand):
    help = "Thêm dữ liệu hư cấu và ba tài khoản cho bản trình diễn cục bộ."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Dữ liệu mẫu chỉ dùng khi DJANGO_DEBUG=1.")

        account_specs = [
            ("sinhvien", "Nguyễn Hải", Account.Role.READER),
            ("thuthu", "Lê Mai", Account.Role.LIBRARIAN),
            ("quantri", "Phạm Linh", Account.Role.ADMIN),
        ]
        accounts = {}
        for username, name, role in account_specs:
            account, created = Account.objects.get_or_create(
                username=username, defaults={"first_name": name, "role": role},
            )
            if created:
                account.set_password("123456")
                account.save(update_fields=["password"])
            elif account.role != role or account.is_superuser:
                raise CommandError(f"Tên tài khoản {username} đang được dùng với vai trò khác.")
            accounts[username] = account

        reader, _ = Reader.objects.get_or_create(
            code="DEMO-SV001", defaults={
                "full_name": "Nguyễn Hải", "kind": ReaderType.STUDENT, "account": accounts["sinhvien"],
            },
        )
        Reader.objects.get_or_create(
            code="DEMO-GV001", defaults={"full_name": "Vũ Minh Anh", "kind": ReaderType.LECTURER},
        )
        for kind, max_books, loan_days in [(ReaderType.STUDENT, 3, 14), (ReaderType.LECTURER, 5, 30)]:
            BorrowingPolicy.objects.get_or_create(kind=kind, defaults={"max_books": max_books, "loan_days": loan_days})

        demo_copies = []
        for code, title, author, subject, shelf in BOOKS:
            book, _ = Book.objects.get_or_create(
                code=f"DEMO-{code}", defaults={
                    "title": title, "author": author, "subject": subject, "description": "Tài liệu hư cấu dùng trong bản trình diễn.",
                },
            )
            copy, _ = Copy.objects.get_or_create(code=f"DEMO-{code}-01", defaults={"book": book, "shelf": shelf})
            Copy.objects.get_or_create(code=f"DEMO-{code}-02", defaults={"book": book, "shelf": shelf})
            demo_copies.append(copy.pk)

        books_created = copies_created = 0
        for prefix, subject, shelf, author, titles in CATALOG_GROUPS:
            for number, title in enumerate(titles, start=1):
                code = f"DEMO-KHO-{prefix}{number:02d}"
                book, created = Book.objects.get_or_create(
                    code=code, defaults={
                        "title": title, "author": author, "subject": subject,
                        "publisher": "Nhà xuất bản Minh Hải (hư cấu)",
                        "description": f"Tài liệu mẫu thuộc chủ đề {subject.lower()}. Thông tin xuất bản là hư cấu.",
                    },
                )
                books_created += created
                for index in range(1, number % 4 + 3):
                    condition = Copy.Condition.READY
                    if index == 2 and number == 4:
                        condition = Copy.Condition.REPAIR
                    _, created = Copy.objects.get_or_create(
                        code=f"{code}-{index:02d}",
                        defaults={"book": book, "shelf": shelf, "condition": condition},
                    )
                    copies_created += created

        if not Loan.objects.filter(reader=reader).exists():
            today = timezone.localdate()
            days = BorrowingPolicy.objects.get(kind=reader.kind).loan_days
            issue_loan(reader_id=reader.pk, copy_ids=[demo_copies[0]], actor=accounts["thuthu"], issued_on=today - timedelta(days=days + 3))

        self.stdout.write(self.style.SUCCESS(f"Đã thêm {books_created} đầu sách và {copies_created} bản sách vào kho mẫu."))
        self.stdout.write(self.style.SUCCESS("Đã có dữ liệu mẫu. Dùng sinhvien, thuthu hoặc quantri với mật khẩu 123456 cho tài khoản mới."))
