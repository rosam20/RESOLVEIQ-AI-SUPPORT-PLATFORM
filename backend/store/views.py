from rest_framework import generics

from .models import Order
from .serializers import OrderSerializer


class MyOrderList(generics.ListAPIView):
    """Customer sees own orders; staff can view all orders (optionally filtered by ?status=)."""

    serializer_class = OrderSerializer

    def get_queryset(self):
        qs = (
            Order.objects.select_related("customer")
            .prefetch_related("items__product")
            .order_by("-placed_at")
        )
        if not self.request.user.is_staff:
            qs = qs.filter(customer=self.request.user)
        wanted = self.request.query_params.get("status", "").strip().upper()
        if wanted in Order.Status.values:
            qs = qs.filter(status=wanted)
        return qs[:100]
