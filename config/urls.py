from django.contrib.auth import views as auth
from django.urls import include, path

urlpatterns = [
    path("dang-nhap/", auth.LoginView.as_view(), name="login"),
    path("dang-xuat/", auth.LogoutView.as_view(), name="logout"),
    path("", include("library.urls")),
]
