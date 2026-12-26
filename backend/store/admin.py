from django.contrib import admin

from .models import Order, OrderItem, Product


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("sku", "name", "category", "price", "is_returnable")
    search_fields = ("sku", "name", "category")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer", "status", "placed_at", "delivered_at", "shipping_fee")
    list_filter = ("status",)
    search_fields = ("order_number", "customer__username")
    inlines = [OrderItemInline]
