from django import forms
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import Account, Book, BorrowingPolicy, Copy, LoanItem, Reader


class StudentRegistrationForm(UserCreationForm):
    student_code = forms.CharField(label="Mã sinh viên", max_length=Reader._meta.get_field("code").max_length)
    full_name = forms.CharField(label="Họ và tên", max_length=Reader._meta.get_field("full_name").max_length)

    field_order = ("student_code", "full_name", "username", "email", "password1", "password2")

    class Meta(UserCreationForm.Meta):
        model = Account
        fields = ("username", "email")

    def clean_student_code(self):
        code = self.cleaned_data["student_code"].upper()
        if len(code) > self.fields["student_code"].max_length:
            raise forms.ValidationError("Mã sinh viên quá dài.")
        if Reader.objects.filter(code__iexact=code).exists():
            raise forms.ValidationError("Mã sinh viên đã có hồ sơ. Hãy liên hệ thủ thư để được hỗ trợ.")
        return code


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ("code", "title", "author", "subject", "publisher", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class CopyForm(forms.ModelForm):
    class Meta:
        model = Copy
        fields = ("code", "book", "condition", "shelf")

    def clean_book(self):
        book = self.cleaned_data["book"]
        if self.instance.pk and book.pk != self.instance.book_id:
            if self.instance.loan_items.exists():
                raise forms.ValidationError("Bản sách đã có lịch sử mượn, không thể đổi đầu sách.")
        return book


class ReaderForm(forms.ModelForm):
    class Meta:
        model = Reader
        fields = ("code", "full_name", "kind", "account", "active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        account = self.fields["account"]
        account.queryset = account.queryset.filter(is_superuser=False)

    def clean_account(self):
        account = self.cleaned_data["account"]
        if account is None:
            return None
        account = Account.objects.select_for_update().get(pk=account.pk)
        if account.library_role != Account.Role.READER:
            raise forms.ValidationError("Chỉ liên kết được tài khoản có vai trò bạn đọc.")
        return account


class PolicyForm(forms.ModelForm):
    class Meta:
        model = BorrowingPolicy
        fields = ("kind", "max_books", "loan_days")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["kind"].disabled = True


class AccountCreateForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Account
        fields = ("username", "email", "role", "is_active")


class AccountEditForm(UserChangeForm):
    password = None

    class Meta:
        model = Account
        fields = ("username", "email", "role", "is_active")

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role != Account.Role.READER and hasattr(self.instance, "reader"):
            raise forms.ValidationError("Hãy bỏ liên kết hồ sơ bạn đọc trước khi đổi vai trò.")
        return role


class IssueLoanForm(forms.Form):
    reader = forms.ModelChoiceField(label="Bạn đọc", queryset=Reader.objects.filter(active=True))
    copies = forms.ModelMultipleChoiceField(
        label="Bản sách",
        queryset=Copy.objects.none(),
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        copies = Copy.objects.select_related("book")
        if not self.is_bound:
            active = LoanItem.objects.filter(returned_on__isnull=True).values("copy_id")
            copies = copies.filter(condition=Copy.Condition.READY).exclude(pk__in=active)
        self.fields["copies"].queryset = copies


class DateRangeForm(forms.Form):
    start = forms.DateField(label="Từ ngày", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    end = forms.DateField(label="Đến ngày", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError("Ngày kết thúc phải từ ngày bắt đầu trở đi.")
        return data
