from django.urls import path
from . import views

urlpatterns = [
   path("rss", views.eluniverso_rss_batch),
   path("", views.index, name="index"),
]