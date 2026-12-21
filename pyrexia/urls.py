from django.contrib.auth import views as auth_views
from django.urls import path

from pyrexia.core import views
from pyrexia.core.api import api_urls

urlpatterns = [
    path("", views.home, name="home"),
    path("persons/<int:pk>/", views.person, name="person"),
    path("persons/<int:pk>/curve/", views.fever_curve, name="curve"),
    path("persons/<int:pk>/statistics/", views.person_statistics, name="person_statistics"),
    path("statistics/", views.household_statistics, name="statistics"),
    path("persons/<int:person_pk>/<str:kind>/new/", views.new_entry, name="new_entry"),
    path("entries/<str:kind>/<int:pk>/", views.edit_entry, name="edit_entry"),
    path("entries/<str:kind>/<int:pk>/delete/", views.delete_entry, name="delete_entry"),
    path("settings/", views.household_settings, name="settings"),
    path("settings/tokens/new/", views.new_token, name="new_token"),
    path("settings/tokens/<int:pk>/delete/", views.delete_token, name="delete_token"),
    path("settings/<str:kind>/new/", views.new_item, name="new_item"),
    path("settings/<str:kind>/<int:pk>/", views.edit_item, name="edit_item"),
    path("settings/<str:kind>/<int:pk>/delete/", views.delete_item, name="delete_item"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("api/", api_urls()),
    path("healthz", views.healthz, name="healthz"),
]
