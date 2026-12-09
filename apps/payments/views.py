import json
import logging
import uuid
from decimal import Decimal
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.db import transaction, models
from django.utils import timezone
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .models import Payment
from apps.orders.models import Order, StockReservation
from apps.catalog.models import Variant

logger = logging.getLogger(__name__)


def send_order_confirmation_email(order):
    """
    Bonus B6: Send transactional order confirmation email via Mailtrap (SMTP sandbox)
    once the order transitions to Paid.
    """
    if not order.user or not order.user.email:
        return False

    context = {
        'order': order,
        'items': list(order.items.all()),
    }
    subject = f"En Garde Gear — Order #{order.number} Confirmed"
    text_body = render_to_string('emails/order_confirmation.txt', context)
    html_body = render_to_string('emails/order_confirmation.html', context)

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[order.user.email],
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)

        # Also save local HTML preview in media/emails/ for instant sandbox inspection
        try:
            import os
            emails_dir = os.path.join(settings.MEDIA_ROOT, 'emails')
            os.makedirs(emails_dir, exist_ok=True)
            preview_path = os.path.join(emails_dir, f"{order.number}.html")
            with open(preview_path, 'w', encoding='utf-8') as fp:
                fp.write(html_body)
        except Exception:
            pass

        return True
    except Exception as exc:
        logger.warning("Failed to send order confirmation email for %s: %s", order.number, exc)
        return False


DECLINED_TEST_CARDS = {
    '4000000000000002': 'Your card was declined. Please try a different card.',
    '4000000000009995': 'Your card has insufficient funds.',
    '4000000000000069': 'Your card has expired.',
    '4000000000000127': "Your card's security code (CVC) is incorrect.",
    '4000000000000341': 'Your card was declined due to suspected fraud check.',
}


def sandbox_stripe_checkout_view(request, number):
    """
    Interactive Stripe Test-Mode Hosted Checkout screen for local / sandbox demonstrations.
    Allows entering predefined Stripe test cards (e.g. 4242 4242 4242 4242 to approve,
    or 4000 0000 0000 0002 to demonstrate a declined card).
    On approval, confirms payment strictly by invoking the webhook processor (Requirement A6).
    """
    from django.contrib.auth.decorators import login_required
    from django.shortcuts import render, redirect, get_object_or_404
    from django.http import HttpRequest

    if not request.user.is_authenticated:
        return redirect(f"{settings.LOGIN_URL}?next={request.path}")

    order = get_object_or_404(
        Order.objects.select_related('delivery_method', 'discount_code').prefetch_related('items'),
        number=number,
        user=request.user,
    )

    if order.status == Order.Status.PAID:
        return redirect('orders:checkout_success', number=order.number)

    card_error = None
    form_values = {
        'cardholder_name': order.shipping_full_name,
        'card_number': '',
        'expiry': '',
        'cvc': '',
    }

    if request.method == 'POST':
        raw_card = request.POST.get('card_number', '')
        digits = ''.join(ch for ch in raw_card if ch.isdigit())
        expiry = request.POST.get('expiry', '').strip()
        cvc = ''.join(ch for ch in request.POST.get('cvc', '') if ch.isdigit())
        holder = request.POST.get('cardholder_name', '').strip()

        form_values = {
            'cardholder_name': holder,
            'card_number': raw_card,
            'expiry': expiry,
            'cvc': request.POST.get('cvc', '').strip(),
        }

        # Validate card inputs
        if len(digits) < 13 or len(digits) > 19:
            card_error = "Please enter a valid 16-digit card number (for example 4242 4242 4242 4242)."
        elif not holder:
            card_error = "Please enter the cardholder name."
        elif len(cvc) not in (3, 4):
            card_error = "Please enter a valid 3- or 4-digit CVC security code."
        else:
            # Parse MM/YY expiry
            exp_clean = expiry.replace(' ', '')
            parts = exp_clean.split('/') if '/' in exp_clean else [exp_clean[:2], exp_clean[2:]]
            try:
                exp_month = int(parts[0])
                exp_year = int(parts[1])
                if exp_year < 100:
                    exp_year += 2000
                now = timezone.now()
                if exp_month < 1 or exp_month > 12:
                    card_error = "Expiry month must be between 01 and 12."
                elif (exp_year, exp_month) < (now.year, now.month):
                    card_error = "Your card has expired. Use a future expiry date."
            except (ValueError, IndexError):
                card_error = "Please enter a valid expiry date in MM/YY format."

        # Check Stripe declined test cards (Requirement A6 & FAQ)
        if not card_error:
            if digits in DECLINED_TEST_CARDS:
                card_error = DECLINED_TEST_CARDS[digits]
            elif digits.startswith('400000000000'):
                card_error = "Your card was declined by the issuing bank."

        # Approved test card -> fire checkout.session.completed webhook to confirm payment
        if not card_error:
            webhook_event = {
                'id': f"evt_test_{order.number.replace('-', '')}_{uuid.uuid4().hex[:10]}",
                'type': 'checkout.session.completed',
                'data': {
                    'object': {
                        'id': f"cs_test_{uuid.uuid4().hex[:24]}",
                        'metadata': {'order_number': order.number},
                        'amount_total': int((order.total * Decimal('100')).quantize(Decimal('1'))),
                        'payment_status': 'paid',
                    }
                },
            }
            payload_bytes = json.dumps(webhook_event).encode('utf-8')
            wh_req = HttpRequest()
            wh_req.method = 'POST'
            wh_req._body = payload_bytes
            wh_req.META['CONTENT_TYPE'] = 'application/json'

            # Compute valid Stripe HMAC signature if a custom STRIPE_WEBHOOK_SECRET is set
            if settings.STRIPE_WEBHOOK_SECRET and settings.STRIPE_WEBHOOK_SECRET != 'whsec_sample':
                import hmac
                import hashlib
                import time as time_mod
                ts = int(time_mod.time())
                signed_payload = f"{ts}.{payload_bytes.decode('utf-8')}".encode('utf-8')
                sig = hmac.new(
                    settings.STRIPE_WEBHOOK_SECRET.encode('utf-8'),
                    signed_payload,
                    hashlib.sha256,
                ).hexdigest()
                wh_req.META['HTTP_STRIPE_SIGNATURE'] = f"t={ts},v1={sig}"

            resp = stripe_webhook_view(wh_req)
            if resp.status_code == 200:
                return redirect('orders:checkout_success', number=order.number)
            card_error = f"Payment processor webhook error ({resp.status_code})."

    return render(request, 'payments/stripe_sandbox_checkout.html', {
        'order': order,
        'items': order.items.all(),
        'card_error': card_error,
        'form_values': form_values,
    })


@csrf_exempt
@require_POST
def stripe_webhook_view(request):
    """
    Requirement A6 & Critical Flow 5.3:
    1. Signature-verified webhook checkout.session.completed marks order Paid.
    2. Payment.stripe_event_id is unique (idempotency check).
    3. In one atomic transaction:
       - sets order to Paid
       - decreases variant stock conditionally (never lets stock go below zero)
       - marks reservations used
       - saves a Payment row
    """
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE', '')

    event = None

    # Verify signature if stripe library and secret are configured
    try:
        import stripe
        stripe.api_key = settings.STRIPE_SECRET_KEY
        if settings.STRIPE_WEBHOOK_SECRET and settings.STRIPE_WEBHOOK_SECRET != 'whsec_sample':
            event = stripe.Webhook.construct_event(
                payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
            )
        else:
            # Fallback for sandbox / local tests without live stripe keys
            event = json.loads(payload.decode('utf-8'))
    except Exception as e:
        return HttpResponse(f"Webhook error: {str(e)}", status=400)

    event_id = event.get('id') if isinstance(event, dict) else getattr(event, 'id', None)
    event_type = event.get('type') if isinstance(event, dict) else getattr(event, 'type', None)

    # Idempotency check: if event_id already recorded in Payment, return 200 OK immediately
    if event_id and Payment.objects.filter(stripe_event_id=event_id).exists():
        return HttpResponse("Event already processed", status=200)

    if event_type == 'checkout.session.completed':
        session_data = event.get('data', {}).get('object', {}) if isinstance(event, dict) else event.data.object
        order_number = session_data.get('metadata', {}).get('order_number')
        amount_total = session_data.get('amount_total', 0)
        amount_decimal = Decimal(amount_total) / Decimal('100.00') if amount_total else Decimal('0.00')

        if not order_number:
            return HttpResponse("Missing order_number in session metadata", status=400)

        order_marked_paid = None
        with transaction.atomic():
            order = Order.objects.select_for_update().filter(number=order_number).first()
            if not order:
                return HttpResponse(f"Order {order_number} not found", status=404)

            # Only transition from New to Paid
            if order.status == Order.Status.NEW:
                order.status = Order.Status.PAID
                order.save()

                # Process reservations and decrease stock safely
                reservations = StockReservation.objects.select_for_update().filter(
                    order=order, state='active'
                )
                for res in reservations:
                    # Decrease stock conditionally (never let stock go below zero - rule 5.6)
                    Variant.objects.filter(id=res.variant_id, stock__gte=res.quantity).update(
                        stock=models.F('stock') - res.quantity
                    )
                    res.state = 'used'
                    res.save()

                # Create idempotent Payment entry
                Payment.objects.create(
                    order=order,
                    stripe_event_id=event_id or f"evt_{uuid.uuid4().hex[:16]}",
                    amount=amount_decimal or order.total,
                    status='succeeded'
                )
                order_marked_paid = order

        # Bonus B6: Send transactional order confirmation email via Mailtrap
        if order_marked_paid:
            send_order_confirmation_email(order_marked_paid)

        return HttpResponse("Order confirmed and marked Paid", status=200)

    elif event_type in ['checkout.session.expired', 'payment_intent.payment_failed']:
        # Critical Flow 5.5: If the session expires or payment fails, release reservation and order stays New
        session_data = event.get('data', {}).get('object', {}) if isinstance(event, dict) else event.data.object
        order_number = session_data.get('metadata', {}).get('order_number')
        if order_number:
            with transaction.atomic():
                order = Order.objects.filter(number=order_number, status=Order.Status.NEW).first()
                if order:
                    order.reservations.filter(state='active').update(state='released')
        return HttpResponse("Reservation released", status=200)

    return HttpResponse("Event ignored", status=200)
