from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('payments/checkout/<str:number>/', views.sandbox_stripe_checkout_view, name='sandbox_checkout'),
    path('webhooks/stripe/', views.stripe_webhook_view, name='stripe_webhook'),
]
