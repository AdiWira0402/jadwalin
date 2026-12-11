from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.beranda, name="beranda"),
    path("offline/", views.offline, name="offline"),
    path("sehat/", views.sehat, name="sehat"),
    path("unduh/", views.unduh, name="unduh"),
]
