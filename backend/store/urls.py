from django.urls import path

from .views import MyOrderList

urlpatterns = [
    path("orders/", MyOrderList.as_view(), name="orders"),
]
