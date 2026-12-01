from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class Account(AbstractUser):
    class Role(models.TextChoices):
        READER = "reader", "Bạn đọc"
        LIBRARIAN = "librarian", "Thủ thư"
        ADMIN = "admin", "Quản trị viên"

    role = models.CharField("vai trò", max_length=12, choices=Role.choices, default=Role.READER)

    @property
    def library_role(self):
        return self.Role.ADMIN if self.is_superuser else self.role

    @property
    def library_role_label(self):
        return self.Role(self.library_role).label


class ReaderType(models.TextChoices):
    STUDENT = "student", "Sinh viên"
    LECTURER = "lecturer", "Giảng viên"


class Reader(models.Model):
    account = models.OneToOneField(
        Account, verbose_name="tài khoản", on_delete=models.PROTECT, related_name="reader",
        limit_choices_to={"role": Account.Role.READER}, blank=True, null=True,
    )
    code = models.CharField("mã bạn đọc", max_length=32, unique=True)
    full_name = models.CharField("họ và tên", max_length=160)
    kind = models.CharField("đối tượng", max_length=12, choices=ReaderType.choices)
    active = models.BooleanField("được phép mượn", default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} · {self.full_name}"


class BorrowingPolicy(models.Model):
    kind = models.CharField("đối tượng", max_length=12, choices=ReaderType.choices, unique=True)
    max_books = models.PositiveSmallIntegerField("số bản tối đa")
    loan_days = models.PositiveSmallIntegerField("số ngày mượn")

    class Meta:
        ordering = ["kind"]
        constraints = [
            models.CheckConstraint(condition=Q(max_books__gte=1), name="policy_positive_book_limit"),
            models.CheckConstraint(condition=Q(loan_days__gte=1), name="policy_positive_loan_days"),
        ]

    def __str__(self):
        return self.get_kind_display()


class Book(models.Model):
    COVER_CODES = frozenset(f"DHHP-2023-1-{number:02d}" for number in (1, 2, 3, 6, 9, 11, 12, 13, 14, 15))

    code = models.CharField("mã đầu sách", max_length=32, unique=True)
    title = models.CharField("nhan đề", max_length=240)
    author = models.CharField("tác giả", max_length=160)
    subject = models.CharField("chủ đề", max_length=100)
    publisher = models.CharField("nhà xuất bản", max_length=160, blank=True)
    description = models.TextField("mô tả", blank=True)

    class Meta:
        ordering = ["title", "id"]

    def __str__(self):
        return f"{self.code} · {self.title}"

    @property
    def cover_path(self):
        if self.code in self.COVER_CODES:
            return f"library/book-covers/{self.code}.jpg"
        return ""


class Copy(models.Model):
    class Condition(models.TextChoices):
        READY = "ready", "Lưu hành"
        REPAIR = "repair", "Bảo trì"
        LOST = "lost", "Thất lạc"

    book = models.ForeignKey(Book, verbose_name="đầu sách", on_delete=models.PROTECT, related_name="copies")
    code = models.CharField("mã bản sách", max_length=32, unique=True)
    condition = models.CharField("tình trạng", max_length=12, choices=Condition.choices, default=Condition.READY)
    shelf = models.CharField("vị trí kệ", max_length=48, blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} · {self.book.title}"


class Loan(models.Model):
    reader = models.ForeignKey(Reader, on_delete=models.PROTECT, related_name="loans")
    issued_by = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="issued_loans")
    issued_on = models.DateField("ngày mượn", db_index=True)

    class Meta:
        ordering = ["-issued_on", "-id"]

    @property
    def code(self):
        return f"PM-{self.pk:05d}"


class LoanItem(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="items")
    copy = models.ForeignKey(Copy, on_delete=models.PROTECT, related_name="loan_items")
    due_on = models.DateField("hạn trả", db_index=True)
    returned_on = models.DateField("ngày trả", blank=True, null=True)
    returned_by = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="returned_items", blank=True, null=True,
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["copy"], condition=Q(returned_on__isnull=True), name="one_active_loan_per_copy",
            ),
        ]


class LoanRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Chờ duyệt"
        READY = "ready", "Đã duyệt, chờ nhận sách"
        APPROVED = "approved", "Đã lập phiếu"
        HANDED_OVER = "handed_over", "Đã giao sách"
        REJECTED = "rejected", "Đã từ chối"

    reader = models.ForeignKey(Reader, on_delete=models.PROTECT)
    book = models.ForeignKey(Book, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["reader", "book"], condition=Q(status__in=["pending", "ready"]), name="unique_open_loan_request",
            ),
        ]
