"""Unified demo data used by `manage.py seed_demo`, tests, and the eval suite.

Dates are relative to "now" so all policy scenarios stay valid regardless of when you run them.
Includes users from both original projects (admin, staff, asha, ravi) plus demo tickets & docs.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Order, OrderItem, Product

CUSTOMER_PASSWORD = "demo1234"
ADMIN_PASSWORD = "admin1234"

PRODUCTS = [
    ("EAR-100", "Wireless Earbuds Pro", "electronics", "2499.00", True),
    ("SHO-200", "Trail Running Shoes", "footwear", "3999.00", True),
    ("TSH-300", "Cotton T-Shirt (Navy)", "apparel", "799.00", True),
    ("INN-400", "Innerwear Pack (3)", "apparel", "599.00", False),
    ("WAT-500", "Smart Fitness Watch", "electronics", "4999.00", True),
    ("BOT-600", "Insulated Steel Bottle", "home", "699.00", True),
    ("KBD-700", "Mechanical Keyboard", "electronics", "3299.00", True),
    ("BAG-800", "Laptop Backpack", "accessories", "1899.00", True),
]

# order_number, customer, status, placed_days_ago, delivered_days_ago, shipping_fee, items[(sku, qty)]
ORDERS = [
    # --- asha ---
    ("1023", "asha", "DELIVERED", 6, 3, "49.00", [("EAR-100", 1)]),                     # fresh delivery -> eligible
    ("1024", "asha", "DELIVERED", 24, 20, "0.00", [("SHO-200", 1)]),                    # past 14d, inside 30d fault window
    ("1025", "asha", "SHIPPED", 4, None, "0.00", [("WAT-500", 1)]),                     # in transit
    ("1026", "asha", "DELIVERED", 9, 5, "49.00", [("TSH-300", 2), ("INN-400", 1)]),     # returnable + final-sale mix
    ("1027", "asha", "DELIVERED", 50, 45, "0.00", [("KBD-700", 1)]),                    # outside every window
    ("1028", "asha", "PROCESSING", 1, None, "0.00", [("BAG-800", 1)]),                  # can still be cancelled
    # --- ravi (proves strict customer data isolation) ---
    ("2001", "ravi", "DELIVERED", 4, 2, "0.00", [("BOT-600", 2)]),
    ("2002", "ravi", "SHIPPED", 3, None, "49.00", [("BAG-800", 1)]),
]

DEMO_CUSTOMERS = [
    ("asha", "Asha", "asha@resolveiq.demo"),
    ("ravi", "Ravi", "ravi@resolveiq.demo"),
]


@transaction.atomic
def seed_demo_data(reset=False):
    """Create demo users, products, orders, sample tickets, and dynamic KB docs. Safe to re-run."""
    User = get_user_model()

    admin, created = User.objects.get_or_create(
        username="admin",
        defaults={"email": "admin@resolveiq.demo", "is_staff": True, "is_superuser": True, "first_name": "Admin"},
    )
    if created:
        admin.set_password(ADMIN_PASSWORD)
        admin.save()

    staff, created = User.objects.get_or_create(
        username="staff",
        defaults={"email": "staff@resolveiq.demo", "is_staff": True, "is_superuser": False, "first_name": "Priya"},
    )
    if created:
        staff.set_password(ADMIN_PASSWORD)
        staff.save()

    customers = {}
    for username, first_name, email in DEMO_CUSTOMERS:
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": email, "first_name": first_name},
        )
        if created:
            user.set_password(CUSTOMER_PASSWORD)
            user.save()
        customers[username] = user

    if reset:
        from support.models import Approval, Conversation, RefundRequest, Ticket

        demo_users = list(customers.values())
        Approval.objects.filter(requested_by__in=demo_users).delete()
        RefundRequest.objects.filter(user__in=demo_users).delete()
        Ticket.objects.filter(user__in=demo_users).delete()
        Conversation.objects.filter(user__in=demo_users).delete()
        Order.objects.filter(customer__in=demo_users).delete()

    products = {}
    for sku, name, category, price, returnable in PRODUCTS:
        product, _ = Product.objects.update_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": category,
                "price": Decimal(price),
                "is_returnable": returnable,
            },
        )
        products[sku] = product

    now = timezone.now()
    created_orders = 0
    for number, username, status, placed_ago, delivered_ago, shipping, items in ORDERS:
        if Order.objects.filter(order_number=number).exists():
            continue
        order = Order(
            order_number=number,
            customer=customers[username],
            status=status,
            placed_at=now - timedelta(days=placed_ago),
            shipping_fee=Decimal(shipping),
        )
        if status == "DELIVERED":
            order.delivered_at = now - timedelta(days=delivered_ago)
            order.shipped_at = order.placed_at + timedelta(days=1)
            order.carrier = "BlueDart"
            order.tracking_number = f"BD{number}0001IN"
        elif status == "SHIPPED":
            order.shipped_at = now - timedelta(days=2)
            order.estimated_delivery = (now + timedelta(days=2)).date()
            order.carrier = "BlueDart"
            order.tracking_number = f"BD{number}0001IN"
        order.save()
        OrderItem.objects.bulk_create(
            [
                OrderItem(order=order, product=products[sku], quantity=qty, unit_price=products[sku].price)
                for sku, qty in items
            ]
        )
        created_orders += 1

    # Seed representative ResolveIQ tickets (only if none exist for demo user yet)
    from support.models import KnowledgeDocument, Ticket

    order_1025 = Order.objects.filter(order_number="1025").first()
    Ticket.objects.get_or_create(
        user=customers["asha"],
        subject="Payment deducted but subscription inactive",
        defaults={
            "description": (
                "My payment was deducted this morning for the ResolveIQ Plus membership "
                "but my account still shows inactive. Please help urgently."
            ),
            "category": "billing",
            "priority": Ticket.Priority.HIGH,
            "sentiment": "negative",
            "status": Ticket.Status.OPEN,
        },
    )
    Ticket.objects.get_or_create(
        user=customers["asha"],
        subject="Tracking not updating for order 1025",
        defaults={
            "description": "My Smart Fitness Watch order #1025 shows shipped via BlueDart, when will it arrive?",
            "order": order_1025,
            "category": "shipping",
            "priority": Ticket.Priority.NORMAL,
            "sentiment": "neutral",
            "status": Ticket.Status.OPEN,
        },
    )

    # Seed one UI-managed KnowledgeDocument demonstrating live KB ingestion alongside markdown policies
    KnowledgeDocument.objects.get_or_create(
        title="Plus Membership FAQ",
        defaults={
            "category": "billing",
            "content": (
                "## Membership benefits\n"
                "ResolveIQ Plus members receive free express shipping on all orders, priority ticket routing, "
                "and extended 21-day change-of-mind returns.\n\n"
                "## Billing cycle\n"
                "Subscriptions renew monthly on the original purchase date. Members can pause or cancel renewal "
                "any time from account settings with no cancellation fee."
            ),
            "uploaded_by": staff,
        },
    )

    return {
        "customers": list(customers),
        "staff": ["admin", "staff"],
        "orders_created": created_orders,
        "products": len(products),
    }
