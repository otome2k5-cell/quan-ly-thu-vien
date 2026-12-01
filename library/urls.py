from django.urls import path

from . import views

urlpatterns = [
    path("dang-ky/", views.register, name="register"),
    path("", views.catalog, name="catalog"),
    path("tai-lieu/<int:pk>/", views.book_detail, name="book_detail"),
    path("tai-lieu/<int:pk>/yeu-cau-muon/", views.loan_request_create, name="loan_request_create"),
    path("yeu-cau-muon/", views.loan_requests, name="loan_requests"),
    path("yeu-cau-muon/<int:pk>/xu-ly/", views.loan_request_review, name="loan_request_review"),
    path("lich-su/", views.history, name="history"),
    path("muon-tra/", views.loans, name="loans"),
    path("muon-tra/lap-phieu/", views.loan_create, name="loan_create"),
    path("muon-tra/<int:pk>/", views.loan_detail, name="loan_detail"),
    path("muon-tra/<int:pk>/tra/<int:item_id>/", views.loan_return, name="loan_return"),
    path("qua-han/", views.overdue, name="overdue"),
    path("thong-ke/", views.stats, name="stats"),
    path("quan-ly/<slug:section>/", views.management_list, name="management_list"),
    path("quan-ly/<slug:section>/them/", views.management_form, name="management_add"),
    path("quan-ly/<slug:section>/<int:pk>/", views.management_form, name="management_edit"),
]
