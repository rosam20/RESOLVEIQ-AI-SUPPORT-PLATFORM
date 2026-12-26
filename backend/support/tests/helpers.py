from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from agent import rag
from store.demo_data import seed_demo_data


def load_demo():
    seed_demo_data()
    rag.ingest()
    User = get_user_model()
    return (
        User.objects.get(username="asha"),
        User.objects.get(username="ravi"),
        User.objects.get(username="admin"),
        User.objects.get(username="staff"),
    )


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client
