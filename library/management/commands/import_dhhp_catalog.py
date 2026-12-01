from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from library.models import Book, Copy


SOURCES = {
    1: "https://lib.dhhp.edu.vn/ContentBrowser.aspx?catid=3100&contentid=4379",
    2: "https://lib.dhhp.edu.vn/ContentBrowser.aspx?catid=3100&contentid=4383",
}
POLITICAL_AUTHOR = "Bộ Giáo dục và Đào tạo"
POLITICAL_PUBLISHER = "Chính trị quốc gia"
POLITICAL_EDITION = " (Dành cho bậc đại học hệ chuyên lý luận chính trị)"

# Mã giữ theo số thứ tự trong danh mục bổ sung năm 2023 (đợt 1).
BOOKS = (
    (1, "Hướng dẫn thiết kế công trình thể thao", "Nguyễn Quang Tuấn", "Kỹ thuật", "Xây dựng", 2018),
    (2, "Giáo trình Khởi sự kinh doanh", "Đỗ Minh Thụy, Nguyễn Thị Thanh Nhàn", "Kinh tế", "Xây dựng", 2017),
    (3, "Giáo trình Văn hóa ẩm thực Việt Nam", "Võ Thị Thu Hà, Bùi Thị Hồng Thoa, Hoàng Thị Mỹ",
     "Du lịch và dịch vụ", "Đại học Quốc gia Hà Nội", 2022),
    (4, "Giáo trình Lịch sử tôn giáo", "Vũ Thị Hồng Chuyên, Võ Thị Thu Hà", "Lịch sử",
     "Khoa học xã hội", 2022),
    (5, "Lịch sử quan hệ quốc tế", "Trần Thị Vinh, Lê Văn Anh", "Lịch sử", "Đại học Sư phạm", 2016),
    (6, "Giao tiếp sư phạm", "Trần Quốc Thành", "Giáo dục", "Đại học Sư phạm", 2018),
    (7, "Rèn luyện nghiệp vụ sư phạm tiểu học", "Dương Dáng Thiên Hương", "Giáo dục", "Đại học Sư phạm", 2017),
    (8, "Công tác xã hội với trường học", "Nguyễn Hiệp Thương", "Giáo dục", "Giáo dục", 2020),
    (9, "Kế toán thuế", "Vũ Thị Kim Anh, Hà Thị Thúy Vân, Trần Mạnh Dũng", "Kinh tế", "Tài chính", 2021),
    (10, "Hiến pháp Việt Nam", "", "Pháp luật và xã hội", "Lao động", 2022),
    (11, "Giáo trình Triết học Mác - Lênin" + POLITICAL_EDITION,
     POLITICAL_AUTHOR, "Lý luận chính trị", POLITICAL_PUBLISHER, 2021),
    (12, "Giáo trình Kinh tế chính trị Mác - Lênin" + POLITICAL_EDITION,
     POLITICAL_AUTHOR, "Lý luận chính trị", POLITICAL_PUBLISHER, 2021),
    (13, "Giáo trình Chủ nghĩa xã hội khoa học" + POLITICAL_EDITION,
     POLITICAL_AUTHOR, "Lý luận chính trị", POLITICAL_PUBLISHER, 2021),
    (14, "Giáo trình Lịch sử Đảng Cộng sản Việt Nam" + POLITICAL_EDITION,
     POLITICAL_AUTHOR, "Lý luận chính trị", POLITICAL_PUBLISHER, 2021),
    (15, "Giáo trình Tư tưởng Hồ Chí Minh" + POLITICAL_EDITION,
     POLITICAL_AUTHOR, "Lý luận chính trị", POLITICAL_PUBLISHER, 2021),
    (16, "Hoa cúc vàng", "Nguyễn Đức Thuận", "Văn học", "Hội Nhà văn", 2023),
)

# Danh mục đợt 2 không ghi tác giả cho các đầu sách này.
SECOND_BATCH_BOOKS = (
    (1, "An ninh nguồn nước ở Việt Nam", "", "Môi trường và sinh học", "Khoa học và Kỹ thuật", 2022),
    (7, "Các nguyên lý sản xuất sạch hơn và áp dụng trong thực tiễn", "",
     "Môi trường và sinh học", "Khoa học và Kỹ thuật", 2022),
    (10, "Chi tiêu công và tăng trưởng kinh tế", "", "Kinh tế", "Đại học Quốc gia", 2022),
    (39, "Kiến trúc nhà ở nông thôn vùng duyên hải Bắc Bộ thích ứng với biến đổi khí hậu", "",
     "Kỹ thuật", "Xây dựng", 2022),
    (54, "Phát triển du lịch nội địa ở Việt Nam", "", "Du lịch và dịch vụ", "Thể thao và Du lịch", 2022),
    (65, "Thu gom, xử lý và sử dụng nước mưa cho cộng đồng", "", "Kỹ thuật", "Xây dựng", 2022),
)


class Command(BaseCommand):
    help = "Nhập đầu sách từ danh mục bổ sung của Thư viện Trường Đại học Hải Phòng."

    def add_arguments(self, parser):
        parser.add_argument(
            "--demo-copies",
            action="store_true",
            help="Thêm hai bản sách mẫu cho mỗi đầu sách nhập, dùng để thử mượn trả.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        demo_copies = options["demo_copies"]
        if demo_copies and not settings.DEBUG:
            raise CommandError("Bản sách mẫu chỉ dùng khi DJANGO_DEBUG=1.")

        added = 0
        copies_added = 0
        for batch, books in enumerate((BOOKS, SECOND_BATCH_BOOKS), start=1):
            for number, title, author, subject, publisher, year in books:
                book, created = Book.objects.get_or_create(
                    code=f"DHHP-2023-{batch}-{number:02d}",
                    defaults={
                        "title": title,
                        "author": author,
                        "subject": subject,
                        "publisher": publisher,
                        "description": (
                            f"Năm xuất bản: {year}.\n"
                            f"Nguồn: Thư viện Trường Đại học Hải Phòng — Danh mục sách mới năm 2023 (đợt {batch}).\n"
                            f"{SOURCES[batch]}"
                        ),
                    },
                )
                added += created
                if demo_copies:
                    for index in (1, 2):
                        copy, created = Copy.objects.get_or_create(
                            code=f"DEMO-{book.code}-{index:02d}",
                            defaults={"book": book, "shelf": "Kho mẫu DHHP"},
                        )
                        if copy.book_id != book.pk:
                            raise CommandError(f"Mã bản sách {copy.code} đã gắn với đầu sách khác.")
                        copies_added += created
        total = len(BOOKS) + len(SECOND_BATCH_BOOKS)
        self.stdout.write(self.style.SUCCESS(f"Đã thêm {added}/{total} đầu sách."))
        if demo_copies:
            self.stdout.write(self.style.SUCCESS(f"Đã thêm {copies_added} bản sách mẫu."))
