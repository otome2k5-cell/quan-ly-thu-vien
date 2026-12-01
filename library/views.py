from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AccountCreateForm, AccountEditForm, BookForm, CopyForm, DateRangeForm,
    IssueLoanForm, PolicyForm, ReaderForm, StudentRegistrationForm,
)
from .models import Account, Book, BorrowingPolicy, Copy, Loan, LoanItem, LoanRequest, Reader, ReaderType
from .services import issue_loan, return_item


def role_required(*roles):
    def decorate(view):
        @login_required
        @wraps(view)
        def guarded(request, *args, **kwargs):
            if request.user.library_role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return guarded
    return decorate


def register(request):
    if request.user.is_authenticated:
        return redirect("catalog")
    form = StudentRegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                account = form.save(commit=False)
                account.role = Account.Role.READER
                account.save()
                Reader.objects.create(
                    account=account, code=form.cleaned_data["student_code"],
                    full_name=form.cleaned_data["full_name"], kind=ReaderType.STUDENT,
                )
        except IntegrityError:
            form.add_error(None, "Không thể tạo tài khoản. Hãy kiểm tra lại tên đăng nhập và mã sinh viên.")
        else:
            messages.success(request, "Đăng ký thành công. Bạn có thể đăng nhập để sử dụng thư viện.")
            return redirect("login")
    return render(request, "registration/register.html", {"form": form})


def catalog(request):
    query = request.GET.get("q", "").strip()[:200]
    subject = request.GET.get("chu-de", "").strip()[:100]
    books = Book.objects.annotate(
        available_count=Count(
            "copies",
            distinct=True,
            filter=Q(copies__condition=Copy.Condition.READY),
        ),
    )
    # Count unavailable circulating copies independently of older loan history.
    unavailable = Q(copies__condition=Copy.Condition.READY, copies__loan_items__returned_on__isnull=True)
    unavailable &= Q(copies__loan_items__isnull=False)
    books = books.annotate(on_loan_count=Count("copies", filter=unavailable, distinct=True))
    if query:
        books = books.filter(Q(title__icontains=query) | Q(author__icontains=query) | Q(subject__icontains=query))
    if subject:
        books = books.filter(subject=subject)
    subjects = Book.objects.order_by("subject").values_list("subject", flat=True).distinct()
    page = Paginator(books.order_by("title", "pk"), 12).get_page(request.GET.get("trang"))
    for book in page:
        book.available_count -= book.on_loan_count
    return render(request, "library/catalog.html", {"page": page, "query": query, "subject": subject, "subjects": subjects})


def book_detail(request, pk):
    book = get_object_or_404(Book, pk=pk)
    available = available_copies(book)
    shelves = list(available.exclude(shelf="").order_by("shelf").values_list("shelf", flat=True).distinct())
    return render(request, "library/book_detail.html", {"book": book, "available_count": available.count(), "shelves": shelves})


def available_copies(book):
    return circulating_copies().filter(book=book)


def circulating_copies():
    active = LoanItem.objects.filter(returned_on__isnull=True).values("copy_id")
    return Copy.objects.filter(condition=Copy.Condition.READY).exclude(pk__in=active)


@role_required(Account.Role.READER)
@require_POST
def loan_request_create(request, pk):
    book = get_object_or_404(Book, pk=pk)
    reader = Reader.objects.filter(account=request.user, active=True).first()
    if reader is None:
        messages.error(request, "Bạn cần hồ sơ bạn đọc đang hoạt động để gửi yêu cầu.")
        return redirect("book_detail", pk=pk)
    if not available_copies(book).exists():
        messages.error(request, "Hiện chưa có bản sách có thể mượn.")
        return redirect("book_detail", pk=pk)
    _, created = LoanRequest.objects.get_or_create(
        reader=reader, book=book, status__in=[LoanRequest.Status.PENDING, LoanRequest.Status.READY],
        defaults={"status": LoanRequest.Status.PENDING},
    )
    if created:
        messages.success(request, "Đã gửi yêu cầu mượn sách cho thủ thư.")
    else:
        messages.info(request, "Bạn đã có yêu cầu đang chờ duyệt hoặc chờ nhận cho đầu sách này.")
    return redirect("loan_requests")


@role_required(Account.Role.READER, Account.Role.LIBRARIAN)
def loan_requests(request):
    is_librarian = request.user.library_role == Account.Role.LIBRARIAN
    records = LoanRequest.objects.select_related("book", "reader", "loan")
    if is_librarian:
        records = records.filter(status__in=[LoanRequest.Status.PENDING, LoanRequest.Status.READY])
        records = records.prefetch_related(
            Prefetch("book__copies", queryset=circulating_copies(), to_attr="available_for_handover"),
        )
    else:
        records = records.filter(reader__account=request.user)
    page = Paginator(records, 25).get_page(request.GET.get("trang"))
    return render(request, "library/loan_requests.html", {"page": page, "is_librarian": is_librarian})


@role_required(Account.Role.LIBRARIAN)
@require_POST
@transaction.atomic
def loan_request_review(request, pk):
    action = request.POST.get("action")
    if action not in {"approve", "reject", "handover"}:
        raise Http404
    record = get_object_or_404(LoanRequest.objects.select_for_update(), pk=pk)
    allowed_statuses = {
        "approve": {LoanRequest.Status.PENDING},
        "reject": {LoanRequest.Status.PENDING, LoanRequest.Status.READY},
        "handover": {LoanRequest.Status.READY},
    }
    if record.status not in allowed_statuses[action]:
        messages.info(request, "Thao tác không phù hợp với trạng thái hiện tại của yêu cầu.")
        return redirect("loan_requests")
    if action == "approve":
        record.status = LoanRequest.Status.READY
        record.save(update_fields=["status"])
        messages.success(request, "Đã duyệt yêu cầu. Hãy xác nhận khi giao sách cho bạn đọc.")
        return redirect("loan_requests")
    if action == "reject":
        record.status = LoanRequest.Status.REJECTED
        record.save(update_fields=["status"])
        messages.success(request, "Đã từ chối yêu cầu mượn.")
        return redirect("loan_requests")

    copy_code = request.POST.get("copy_code", "").strip()
    copy_id = available_copies(record.book).filter(code__iexact=copy_code).values_list("pk", flat=True).first()
    if copy_id is None:
        messages.error(request, "Mã bản sách không thuộc đầu sách này hoặc bản sách hiện không thể giao.")
        return redirect("loan_requests")
    try:
        loan = issue_loan(reader_id=record.reader_id, copy_ids=[copy_id], actor=request.user)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("loan_requests")
    record.status = LoanRequest.Status.HANDED_OVER
    record.loan = loan
    record.save(update_fields=["status", "loan"])
    messages.success(request, f"Đã giao sách và lập phiếu {loan.code}. Hạn trả tính từ hôm nay.")
    return redirect("loan_detail", pk=loan.pk)


def loan_queryset():
    return Loan.objects.select_related("reader", "issued_by").prefetch_related(
        Prefetch("items", LoanItem.objects.select_related("copy__book", "returned_by")),
    )


@role_required(Account.Role.READER)
def history(request):
    loans = loan_queryset().filter(reader__account=request.user)
    page = Paginator(loans, 15).get_page(request.GET.get("trang"))
    return render(request, "library/loans.html", {"loans": page, "today": timezone.localdate(), "is_history": True})


@role_required(Account.Role.LIBRARIAN)
def loans(request):
    query = request.GET.get("q", "").strip()[:100]
    records = Loan.objects.select_related("reader", "issued_by").annotate(
        item_count=Count("items"), outstanding=Count("items", filter=Q(items__returned_on__isnull=True)),
    ).order_by("-issued_on", "-pk")
    if query:
        match = Q(reader__code__icontains=query) | Q(reader__full_name__icontains=query)
        loan_number = query.upper().removeprefix("PM-")
        if loan_number.isascii() and loan_number.isdecimal() and len(loan_number) < 19:
            match |= Q(pk=int(loan_number))
        records = records.filter(match)
    return render(request, "library/loans.html", {"loans": Paginator(records, 30).get_page(request.GET.get("trang")), "query": query})


@role_required(Account.Role.LIBRARIAN)
def loan_create(request):
    form = IssueLoanForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            loan = issue_loan(
                reader_id=form.cleaned_data["reader"].pk,
                copy_ids=[copy.pk for copy in form.cleaned_data["copies"]],
                actor=request.user,
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f"Đã lập phiếu {loan.code}.")
            return redirect("loan_detail", pk=loan.pk)
    return render(request, "library/form.html", {"form": form, "title": "Lập phiếu mượn", "back_url": "loans", "submit": "Lập phiếu"})


@role_required(Account.Role.LIBRARIAN)
def loan_detail(request, pk):
    loan = get_object_or_404(loan_queryset(), pk=pk)
    return render(request, "library/loan_detail.html", {"loan": loan, "today": timezone.localdate()})


@role_required(Account.Role.LIBRARIAN)
@require_POST
def loan_return(request, pk, item_id):
    get_object_or_404(LoanItem, pk=item_id, loan_id=pk)
    if return_item(loan_id=pk, item_id=item_id, actor=request.user):
        messages.success(request, "Đã ghi nhận trả bản sách.")
    else:
        messages.info(request, "Bản sách đã được trả trước đó.")
    return redirect("loan_detail", pk=pk)


@role_required(Account.Role.LIBRARIAN)
def overdue(request):
    today = timezone.localdate()
    items = LoanItem.objects.filter(returned_on__isnull=True, due_on__lt=today).select_related(
        "copy__book", "loan__reader",
    ).order_by("due_on", "pk")
    return render(request, "library/overdue.html", {"items": Paginator(items, 30).get_page(request.GET.get("trang"))})


@role_required(Account.Role.LIBRARIAN)
def stats(request):
    form = DateRangeForm(request.GET)
    records = Loan.objects.all()
    if form.is_valid():
        if form.cleaned_data["start"]:
            records = records.filter(issued_on__gte=form.cleaned_data["start"])
        if form.cleaned_data["end"]:
            records = records.filter(issued_on__lte=form.cleaned_data["end"])
    else:
        records = records.none()
    items = LoanItem.objects.filter(loan__in=records)
    counts = items.aggregate(
        copies=Count("pk"),
        returned=Count("pk", filter=Q(returned_on__isnull=False)),
        overdue=Count("pk", filter=Q(returned_on__isnull=True, due_on__lt=timezone.localdate())),
    )
    per_day = records.order_by("issued_on").values("issued_on").annotate(
        loan_count=Count("pk", distinct=True), copy_count=Count("items"),
    ).order_by("-issued_on")
    return render(request, "library/stats.html", {"form": form, "counts": counts, "loan_count": records.count(), "per_day": per_day})


MANAGEMENT = {
    "dau-sach": (Book, BookForm, "Đầu sách", Account.Role.LIBRARIAN, ("Mã", "Nhan đề", "Tác giả", "Chủ đề"), ("code", "title", "author", "subject"), ("code", "title", "author")),
    "ban-sach": (Copy, CopyForm, "Bản sách", Account.Role.LIBRARIAN, ("Mã", "Nhan đề", "Tình trạng", "Kệ"), ("code", "book.title", "get_condition_display", "shelf"), ("code", "book__title")),
    "ban-doc": (Reader, ReaderForm, "Hồ sơ bạn đọc", Account.Role.LIBRARIAN, ("Mã", "Họ tên", "Đối tượng", "Được mượn"), ("code", "full_name", "get_kind_display", "active"), ("code", "full_name")),
    "tai-khoan": (Account, AccountCreateForm, "Tài khoản", Account.Role.ADMIN, ("Tên đăng nhập", "Email", "Vai trò", "Hoạt động"), ("username", "email", "library_role_label", "is_active"), ("username", "email")),
    "quy-dinh": (BorrowingPolicy, PolicyForm, "Quy định mượn", Account.Role.ADMIN, ("Đối tượng", "Số bản tối đa", "Số ngày"), ("get_kind_display", "max_books", "loan_days"), ()),
}


def management_for(user, section):
    try:
        settings = MANAGEMENT[section]
    except KeyError as error:
        raise Http404 from error
    if user.library_role != settings[3]:
        raise PermissionDenied
    return settings


def display_value(record, attribute):
    value = record
    for part in attribute.split("."):
        value = getattr(value, part)
    if callable(value):
        value = value()
    if isinstance(value, bool):
        return "Có" if value else "Không"
    return value or "—"


@login_required
def management_list(request, section):
    model, _, title, _, headers, attrs, filters = management_for(request.user, section)
    records = model.objects.all()
    if model is Copy:
        records = records.select_related("book")
    if model is Account:
        records = records.order_by("username")
    query = request.GET.get("q", "").strip()[:100]
    if query and filters:
        match = Q()
        for field in filters:
            match |= Q(**{f"{field}__icontains": query})
        records = records.filter(match)
    page = Paginator(records, 30).get_page(request.GET.get("trang"))
    rows = [(obj.pk, [display_value(obj, attr) for attr in attrs]) for obj in page]
    return render(request, "library/management.html", {
        "section": section, "title": title, "headers": headers, "rows": rows,
        "page": page, "query": query, "searchable": bool(filters),
        "can_add": model is not BorrowingPolicy or records.count() < 2,
    })


@login_required
def management_form(request, section, pk=None):
    model, form_class, title, _, _, _, _ = management_for(request.user, section)
    with transaction.atomic():
        queryset = model.objects.select_for_update() if request.method == "POST" else model.objects.all()
        record = get_object_or_404(queryset, pk=pk) if pk else None
        if model is Account and record:
            if record.is_superuser and not request.user.is_superuser:
                raise PermissionDenied
            form_class = AccountEditForm
        form = form_class(request.POST if request.method == "POST" else None, instance=record)
        if model is Account and record and (record.pk == request.user.pk or record.is_superuser):
            form.fields["role"].disabled = True
            form.fields["is_active"].disabled = True
        if request.method == "POST" and form.is_valid():
            form.save()
            messages.success(request, f"Đã lưu {title.lower()}.")
            return redirect("management_list", section=section)
    return render(request, "library/form.html", {
        "form": form, "title": f"{'Chỉnh sửa' if pk else 'Thêm'} {title.lower()}",
        "section": section, "submit": "Lưu thay đổi",
    })
