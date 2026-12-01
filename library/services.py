from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import BorrowingPolicy, Copy, Loan, LoanItem, Reader


def issue_loan(*, reader_id, copy_ids, actor, issued_on=None):
    issued_on = issued_on or timezone.localdate()
    copy_ids = sorted(set(copy_ids))
    if not copy_ids:
        raise ValidationError("Chọn ít nhất một bản sách.")

    with transaction.atomic():
        reader = Reader.objects.select_for_update().get(pk=reader_id)
        if not reader.active:
            raise ValidationError("Bạn đọc hiện không được phép mượn.")
        policy = BorrowingPolicy.objects.filter(kind=reader.kind).first()
        if policy is None:
            raise ValidationError("Chưa thiết lập quy định cho đối tượng bạn đọc này.")
        copies = list(Copy.objects.select_for_update().filter(pk__in=copy_ids).order_by("pk"))
        if len(copies) != len(copy_ids):
            raise ValidationError("Có bản sách không còn tồn tại.")
        unavailable = [copy.code for copy in copies if copy.condition != Copy.Condition.READY]
        active_items = LoanItem.objects.filter(returned_on__isnull=True)
        unavailable += list(active_items.filter(copy_id__in=copy_ids).values_list("copy__code", flat=True))
        if unavailable:
            raise ValidationError(f"Bản sách không thể mượn: {', '.join(sorted(set(unavailable)))}.")
        already_borrowed = active_items.filter(loan__reader=reader).count()
        if already_borrowed + len(copies) > policy.max_books:
            raise ValidationError(f"Bạn đọc đang mượn {already_borrowed} bản, giới hạn {policy.max_books} bản.")
        loan = Loan.objects.create(reader=reader, issued_by=actor, issued_on=issued_on)
        try:
            LoanItem.objects.bulk_create([
                LoanItem(loan=loan, copy=copy, due_on=issued_on + timedelta(days=policy.loan_days))
                for copy in copies
            ])
        except IntegrityError as error:
            raise ValidationError("Một bản sách vừa được cho mượn. Hãy cập nhật danh sách và thử lại.") from error
        return loan


def return_item(*, loan_id, item_id, actor):
    updated = LoanItem.objects.filter(pk=item_id, loan_id=loan_id, returned_on__isnull=True).update(
        returned_on=timezone.localdate(), returned_by=actor,
    )
    return bool(updated)
