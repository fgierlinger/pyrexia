from django.contrib.auth import views as auth_views
from django.urls import path

from pyrexia.core import views

urlpatterns = [
    path("", views.home, name="home"),
    path("settings/", views.household_settings, name="settings"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("healthz", views.healthz, name="healthz"),
]
