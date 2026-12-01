from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .models import Account, Book, BorrowingPolicy, Copy, Loan, LoanItem, LoanRequest, Reader, ReaderType
from .services import issue_loan


class StudentRegistrationTests(TestCase):
    def test_student_code_is_required_unique_and_linked_to_reader_account(self):
        url = reverse("register")
        password = "VietNam!2026-TraCuu"
        data = {
            "student_code": " sv001 ",
            "full_name": "Nguyễn Hải An",
            "username": "haian",
            "password1": password,
            "password2": password,
            "role": Account.Role.ADMIN,
        }
        self.assertContains(self.client.get(url), "Mã sinh viên")
        self.assertEqual(self.client.post(url, {**data, "student_code": ""}).status_code, 200)
        self.assertFalse(Account.objects.filter(username="haian").exists())
        self.assertRedirects(self.client.post(url, data), reverse("login"))
        reader = Reader.objects.get(code="SV001")
        self.assertEqual(reader.full_name, data["full_name"])
        self.assertEqual(reader.kind, ReaderType.STUDENT)
        self.assertEqual(reader.account.library_role, Account.Role.READER)
        self.assertContains(self.client.post(url, {**data, "username": "second"}), "Mã sinh viên đã có hồ sơ")
        self.assertFalse(Account.objects.filter(username="second").exists())
        self.assertTrue(self.client.login(username="haian", password=password))
        self.assertEqual(self.client.get(reverse("loan_requests")).status_code, 200)


class LoanWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.librarian = Account.objects.create_user(username="desk", role=Account.Role.LIBRARIAN)
        cls.admin = Account.objects.create_user(username="admin", role=Account.Role.ADMIN)
        cls.reader_account = Account.objects.create_user(username="reader")
        cls.reader = Reader.objects.create(
            code="R01", full_name="Bạn đọc thứ nhất", kind=ReaderType.STUDENT, account=cls.reader_account,
        )
        cls.other_reader = Reader.objects.create(code="R02", full_name="Bạn đọc thứ hai", kind=ReaderType.STUDENT)
        cls.policy = BorrowingPolicy.objects.create(kind=ReaderType.STUDENT, max_books=2, loan_days=7)
        book = Book.objects.create(code="B01", title="Cơ sở dữ liệu", author="Nguyễn An", subject="Tin học")
        cls.copies = [Copy.objects.create(book=book, code=f"CP{number:02}") for number in range(3)]

    def test_checkout_partial_return_and_public_stock(self):
        self.client.force_login(self.librarian)
        response = self.client.post(reverse("loan_create"), {
            "reader": self.reader.pk, "copies": [copy.pk for copy in self.copies[:2]],
        })
        loan = Loan.objects.get()
        self.assertRedirects(response, reverse("loan_detail", args=[loan.pk]))
        self.assertContains(self.client.get(reverse("catalog"), {"q": "Nguyễn An"}), "Còn 1 bản")
        item = loan.items.get(copy=self.copies[0])
        return_route = reverse("loan_return", args=[loan.pk, item.pk])
        self.assertEqual(self.client.get(return_route).status_code, 405)
        self.assertRedirects(self.client.post(return_route), reverse("loan_detail", args=[loan.pk]))
        item.refresh_from_db()
        self.assertEqual(item.returned_on, timezone.localdate())
        self.assertEqual(loan.items.filter(returned_on__isnull=True).count(), 1)
        self.assertContains(self.client.get(reverse("catalog")), "Còn 2 bản")

    def test_reader_request_and_librarian_review(self):
        book = self.copies[0].book
        detail = reverse("book_detail", args=[book.pk])
        submit = reverse("loan_request_create", args=[book.pk])
        queue = reverse("loan_requests")
        self.assertEqual(self.client.post(submit).status_code, 302)
        self.client.force_login(self.reader_account)
        self.assertContains(self.client.get(detail), "Yêu cầu mượn sách")
        self.assertEqual(self.client.get(submit).status_code, 405)
        for _ in range(2):
            self.assertRedirects(self.client.post(submit), queue)
        record = LoanRequest.objects.get(reader=self.reader)
        self.assertEqual(Loan.objects.count(), 0)
        review = reverse("loan_request_review", args=[record.pk])
        self.assertEqual(self.client.post(review, {"action": "approve"}).status_code, 403)
        another_account = Account.objects.create_user(username="another-reader")
        self.client.force_login(another_account)
        self.assertNotContains(self.client.get(queue), book.title)
        self.client.force_login(self.librarian)
        self.assertContains(self.client.get(queue), book.title)
        handover = {"action": "handover", "copy_code": self.copies[0].code}
        self.assertRedirects(self.client.post(review, handover), queue)
        self.assertRedirects(self.client.post(review, {"action": "approve"}), queue)
        record.refresh_from_db()
        self.assertEqual(record.status, LoanRequest.Status.READY)
        self.assertEqual(Loan.objects.count(), 0)
        self.copies[1].condition = Copy.Condition.REPAIR
        self.copies[1].save(update_fields=["condition"])
        response = self.client.get(queue)
        self.assertContains(response, f'value="{self.copies[0].code}"')
        self.assertNotContains(response, f'value="{self.copies[1].code}"')
        self.assertRedirects(self.client.post(review, {**handover, "copy_code": "SAI"}), queue)
        self.assertEqual(Loan.objects.count(), 0)
        self.assertEqual(self.client.post(review, handover).status_code, 302)
        self.assertRedirects(self.client.post(review, handover), queue)
        record.refresh_from_db()
        self.assertEqual(record.status, LoanRequest.Status.HANDED_OVER)
        self.assertEqual(record.loan.reader, self.reader)
        self.assertEqual(record.loan.issued_on, timezone.localdate())
        item = record.loan.items.get()
        self.assertEqual(item.copy, self.copies[0])
        self.assertEqual(item.due_on, record.loan.issued_on + timedelta(days=self.policy.loan_days))
        self.assertEqual(Loan.objects.count(), 1)
        self.client.force_login(self.reader_account)
        self.assertContains(self.client.get(queue), record.loan.code)
        self.assertContains(self.client.get(reverse("history")), record.loan.code)

    def test_checkout_rejects_duplicate_and_over_limit_without_partial_loan(self):
        issue_loan(reader_id=self.reader.pk, copy_ids=[self.copies[0].pk], actor=self.librarian)
        with self.assertRaises(ValidationError):
            issue_loan(
                reader_id=self.other_reader.pk, copy_ids=[self.copies[0].pk, self.copies[1].pk], actor=self.librarian,
            )
        with self.assertRaises(ValidationError):
            issue_loan(reader_id=self.reader.pk, copy_ids=[copy.pk for copy in self.copies[1:]], actor=self.librarian)
        self.assertEqual(Loan.objects.count(), 1)
        self.assertEqual(LoanItem.objects.count(), 1)

    def test_old_due_dates_and_reader_privacy(self):
        old = issue_loan(
            reader_id=self.reader.pk, copy_ids=[self.copies[0].pk], actor=self.librarian,
            issued_on=timezone.localdate() - timedelta(days=8),
        )
        self.client.force_login(self.admin)
        policy_url = reverse("management_edit", args=["quy-dinh", self.policy.pk])
        self.assertRedirects(
            self.client.post(policy_url, {"max_books": 2, "loan_days": 21}),
            reverse("management_list", args=["quy-dinh"]),
        )
        new = issue_loan(reader_id=self.other_reader.pk, copy_ids=[self.copies[1].pk], actor=self.librarian)
        self.assertEqual(old.items.get().due_on, old.issued_on + timedelta(days=7))
        self.assertEqual(new.items.get().due_on, new.issued_on + timedelta(days=21))
        self.assertEqual(self.client.get(reverse("overdue")).status_code, 403)
        self.client.force_login(self.librarian)
        self.assertContains(self.client.get(reverse("overdue")), old.code)
        self.assertContains(self.client.get(reverse("stats"), {"start": new.issued_on, "end": new.issued_on}), "1")
        self.assertEqual(self.client.get(policy_url).status_code, 403)
        self.client.force_login(self.reader_account)
        history = self.client.get(reverse("history"))
        self.assertContains(history, old.code)
        self.assertNotContains(history, new.code)
        self.assertEqual(self.client.get(reverse("loan_detail", args=[new.pk])).status_code, 403)


@skipUnless(connection.features.has_select_for_update, "Cần cơ sở dữ liệu hỗ trợ khóa hàng.")
class ConcurrentCheckoutTests(TransactionTestCase):
    def test_only_one_librarian_can_checkout_the_same_copy(self):
        policy = BorrowingPolicy.objects.create(kind=ReaderType.STUDENT, max_books=2, loan_days=7)
        book = Book.objects.create(code="B01", title="Dữ liệu", author="Nguyễn An", subject="Tin học")
        copy = Copy.objects.create(book=book, code="CP01")
        pairs = [
            (
                Reader.objects.create(code=f"R{index}", full_name=f"Bạn đọc {index}", kind=policy.kind),
                Account.objects.create_user(username=f"desk{index}", role=Account.Role.LIBRARIAN),
            )
            for index in range(2)
        ]
        start = Barrier(2, timeout=10)

        def checkout(pair):
            reader, actor = pair
            try:
                start.wait()
                issue_loan(reader_id=reader.pk, copy_ids=[copy.pk], actor=actor)
                return True
            except ValidationError:
                return False
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(checkout, pairs))
        self.assertCountEqual(outcomes, [True, False])
        self.assertEqual(LoanItem.objects.filter(copy=copy, returned_on__isnull=True).count(), 1)
