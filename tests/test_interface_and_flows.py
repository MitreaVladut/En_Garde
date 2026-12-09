import json
import pytest
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.urls import reverse
from django.test import Client

from apps.accounts.models import User, Address
from apps.catalog.models import Category, Product, Variant, ProductAttribute, WishlistItem
from apps.cart.models import Cart, CartItem
from apps.orders.models import DeliveryMethod, DiscountCode, Order, OrderItem, StockReservation
from apps.payments.models import Payment


@pytest.fixture
def test_data(db):
    # Category & Product
    cat = Category.objects.create(name='Weapons', slug='weapons')
    product = Product.objects.create(
        category=cat,
        name='Test Electric Foil',
        slug='test-electric-foil',
        description='A test foil description'
    )
    v1 = Variant.objects.create(
        product=product,
        sku='TEST-FOIL-1',
        size='5',
        handedness='Right',
        price=Decimal('65.00'),
        stock=5
    )
    v2 = Variant.objects.create(
        product=product,
        sku='TEST-FOIL-LOW',
        size='5',
        handedness='Left',
        price=Decimal('65.00'),
        stock=1
    )

    # Users
    customer = User.objects.create_user(
        email='customer@test.com',
        password='password123',
        name='Test Customer'
    )
    staff = User.objects.create_user(
        email='staff@test.com',
        password='password123',
        name='Staff Member',
        is_staff=True
    )

    # Delivery & Discount
    delivery = DeliveryMethod.objects.create(name='Standard Delivery', cost=Decimal('5.00'), estimated_days='3-5 days')
    discount = DiscountCode.objects.create(
        code='TEST10',
        type='percentage',
        value=Decimal('10.00'),
        expires_at=timezone.now() + timedelta(days=30),
        max_uses=100
    )

    return {
        'cat': cat,
        'product': product,
        'v1': v1,
        'v2': v2,
        'customer': customer,
        'staff': staff,
        'delivery': delivery,
        'discount': discount,
    }


@pytest.mark.django_db
def test_01_catalog_list_view(client, test_data):
    """Test A1: Product catalog list view returns 200 and renders products."""
    resp = client.get(reverse('catalog:product_list'))
    assert resp.status_code == 200
    assert 'Test Electric Foil' in resp.content.decode()


@pytest.mark.django_db
def test_02_category_filter_view(client, test_data):
    """Test A1: Category page by slug."""
    resp = client.get(reverse('catalog:category_detail', kwargs={'slug': 'weapons'}))
    assert resp.status_code == 200
    assert 'Test Electric Foil' in resp.content.decode()


@pytest.mark.django_db
def test_03_product_detail_view(client, test_data):
    """Test A1: Product detail shows availability and variants."""
    resp = client.get(reverse('catalog:product_detail', kwargs={'slug': 'test-electric-foil'}))
    assert resp.status_code == 200
    assert 'TEST-FOIL-1' in resp.content.decode()


@pytest.mark.django_db
def test_04_search_success_and_empty(client, test_data):
    """Test A2: Case-insensitive search on product name and 'No products found' message."""
    # Match
    resp = client.get(reverse('catalog:search') + '?q=electric')
    assert resp.status_code == 200
    assert 'Test Electric Foil' in resp.content.decode()

    # No match
    resp_empty = client.get(reverse('catalog:search') + '?q=nonexistent')
    assert resp_empty.status_code == 200
    assert 'No products found for' in resp_empty.content.decode()


@pytest.mark.django_db
def test_05_argon2_user_registration(client):
    """Test A4: Registration with Argon2 hashing."""
    resp = client.post(reverse('accounts:register'), {
        'name': 'New Fencer',
        'email': 'newfencer@test.com',
        'password': 'strongpassword123',
        'password_confirm': 'strongpassword123',
    })
    assert resp.status_code == 302
    user = User.objects.get(email='newfencer@test.com')
    assert user.password.startswith('argon2')


@pytest.mark.django_db
def test_06_cart_rejection_when_above_stock(client, test_data):
    """Test A3: Quantities above available stock are rejected."""
    variant = test_data['v2']  # stock is 1
    resp = client.post(reverse('cart:cart_add'), {
        'variant_id': variant.id,
        'quantity': 5  # Requested > stock
    }, follow=True)

    cart = Cart.objects.filter(session_key=client.session.session_key).first()
    assert cart is None or cart.items.count() == 0


@pytest.mark.django_db
def test_07_cart_guest_item_addition(client, test_data):
    """Test A3: CartItem row per variant stored in database."""
    variant = test_data['v1']
    client.post(reverse('cart:cart_add'), {
        'variant_id': variant.id,
        'quantity': 2
    })
    cart = Cart.objects.get(session_key=client.session.session_key)
    assert cart.total_items == 2
    assert cart.subtotal == Decimal('130.00')


@pytest.mark.django_db
def test_08_guest_cart_merged_at_login(client, test_data):
    """Test A3: Guest session cart is merged into user cart at login."""
    # 1. Add item as guest
    client.post(reverse('cart:cart_add'), {
        'variant_id': test_data['v1'].id,
        'quantity': 2
    })
    # Verify guest cart exists
    guest_cart = Cart.objects.filter(session_key=client.session.session_key).first()
    assert guest_cart is not None
    assert guest_cart.total_items == 2

    # 2. Log in via login form POST
    client.post(reverse('accounts:login'), {
        'email': 'customer@test.com',
        'password': 'password123'
    })

    # 3. Verify user cart now has the items
    user_cart = Cart.objects.get(user=test_data['customer'])
    assert user_cart.total_items == 2


@pytest.mark.django_db
def test_09_discount_code_application(client, test_data):
    """Test B5: Discount code validation on server."""
    client.post(reverse('cart:cart_add'), {
        'variant_id': test_data['v1'].id,
        'quantity': 1
    })
    client.post(reverse('cart:cart_discount'), {'code': 'TEST10'})
    assert client.session.get('discount_code') == 'TEST10'


@pytest.mark.django_db
def test_10_security_non_staff_403(client, test_data):
    """Test A10: Decorator returning 403 for non-staff on every /manage/ route."""
    client.login(email='customer@test.com', password='password123')
    resp = client.get(reverse('manage:dashboard'))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_11_staff_access_manage(client, test_data):
    """Test A9: Custom views under /manage/ accessible by is_staff."""
    client.login(email='staff@test.com', password='password123')
    resp = client.get(reverse('manage:dashboard'))
    assert resp.status_code == 200
    assert 'Staff Dashboard' in resp.content.decode()


@pytest.mark.django_db
def test_12_order_history_isolation(client, test_data):
    """Test A8: Order history query is filtered by logged-in user and returns 404 for others."""
    order = Order.objects.create(
        number='EG-9999',
        user=test_data['staff'],  # owned by staff
        status=Order.Status.NEW,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('50.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('55.00'),
        shipping_full_name='Staff User',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101'
    )

    # Customer tries to access staff's order -> 404
    client.login(email='customer@test.com', password='password123')
    resp = client.get(reverse('orders:order_detail', kwargs={'number': 'EG-9999'}))
    assert resp.status_code == 404


@pytest.mark.django_db
def test_13_allowed_order_transitions(client, test_data):
    """Test A9: Order transitions New -> Paid (webhook only); Paid -> Shipped -> Delivered."""
    order = Order.objects.create(
        number='EG-9998',
        user=test_data['customer'],
        status=Order.Status.PAID,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('50.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('55.00'),
        shipping_full_name='Customer',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101'
    )

    client.login(email='staff@test.com', password='password123')

    # Paid -> Shipped (allowed)
    client.post(reverse('manage:order_status_update', kwargs={'number': 'EG-9998'}), {'status': 'Shipped'})
    order.refresh_from_db()
    assert order.status == Order.Status.SHIPPED

    # Shipped -> Delivered (allowed)
    client.post(reverse('manage:order_status_update', kwargs={'number': 'EG-9998'}), {'status': 'Delivered'})
    order.refresh_from_db()
    assert order.status == Order.Status.DELIVERED


@pytest.mark.django_db
def test_14_webhook_idempotency_and_stock_decrease(client, test_data):
    """Test A6 & A7: Signature-verified webhook sets order Paid, decreases stock, and is idempotent."""
    variant = test_data['v1']
    initial_stock = variant.stock

    order = Order.objects.create(
        number='EG-8888',
        user=test_data['customer'],
        status=Order.Status.NEW,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('65.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('70.00'),
        shipping_full_name='Customer',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101'
    )

    res = StockReservation.objects.create(
        order=order,
        variant=variant,
        quantity=1,
        expires_at=timezone.now() + timedelta(minutes=30),
        state='active'
    )

    webhook_payload = {
        'id': 'evt_test_12345',
        'type': 'checkout.session.completed',
        'data': {
            'object': {
                'metadata': {'order_number': 'EG-8888'},
                'amount_total': 7000
            }
        }
    }

    # 1. First event call
    resp1 = client.post(
        reverse('payments:stripe_webhook'),
        data=json.dumps(webhook_payload),
        content_type='application/json'
    )
    assert resp1.status_code == 200

    order.refresh_from_db()
    variant.refresh_from_db()
    res.refresh_from_db()

    assert order.status == Order.Status.PAID
    assert variant.stock == initial_stock - 1
    assert res.state == 'used'
    assert Payment.objects.filter(stripe_event_id='evt_test_12345').exists()

    # 2. Second event call with same id (Idempotent test)
    resp2 = client.post(
        reverse('payments:stripe_webhook'),
        data=json.dumps(webhook_payload),
        content_type='application/json'
    )
    assert resp2.status_code == 200
    variant.refresh_from_db()
    # Stock must NOT decrease a second time!
    assert variant.stock == initial_stock - 1


@pytest.mark.django_db
def test_15_invalid_webhook_signature_rejected(client, settings, test_data):
    """Test A6 & A10: Webhook with invalid Stripe signature is rejected with HTTP 400."""
    settings.STRIPE_WEBHOOK_SECRET = 'whsec_test_real_secret_verification'

    webhook_payload = {
        'id': 'evt_forged_999',
        'type': 'checkout.session.completed',
        'data': {'object': {'metadata': {'order_number': 'EG-NONEXISTENT'}, 'amount_total': 5000}}
    }
    resp = client.post(
        reverse('payments:stripe_webhook'),
        data=json.dumps(webhook_payload),
        content_type='application/json',
        HTTP_STRIPE_SIGNATURE='t=12345,v1=invalid_forged_signature'
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_16_failed_or_expired_payment_releases_reservation(client, test_data):
    """Test A6 & A7: Failed or expired payment leaves order New and releases reservation."""
    variant = test_data['v1']
    order = Order.objects.create(
        number='EG-8890',
        user=test_data['customer'],
        status=Order.Status.NEW,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('65.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('70.00'),
        shipping_full_name='Customer',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101'
    )
    res = StockReservation.objects.create(
        order=order,
        variant=variant,
        quantity=1,
        expires_at=timezone.now() + timedelta(minutes=30),
        state='active'
    )

    webhook_payload = {
        'id': 'evt_expired_8890',
        'type': 'checkout.session.expired',
        'data': {'object': {'metadata': {'order_number': 'EG-8890'}}}
    }
    resp = client.post(
        reverse('payments:stripe_webhook'),
        data=json.dumps(webhook_payload),
        content_type='application/json'
    )
    assert resp.status_code == 200
    order.refresh_from_db()
    res.refresh_from_db()
    assert order.status == Order.Status.NEW
    assert res.state == 'released'


@pytest.mark.django_db
def test_17_two_buyers_last_unit_only_one_succeeds(test_data):
    """Test A7: Two buyers competing for the last unit (stock=1) — only the first succeeds."""
    from django.test import Client
    from apps.accounts.models import Address
    from apps.cart.models import Cart, CartItem

    last_unit_variant = test_data['v2']  # stock == 1
    assert last_unit_variant.stock == 1

    buyer1 = test_data['customer']
    buyer2 = User.objects.create_user(email='buyer2@engarde.com', password='password123', name='Buyer Two')

    addr1 = Address.objects.create(
        user=buyer1, full_name='Buyer One', street='St 1', city='Bucharest', postal_code='010101', country='Romania'
    )
    addr2 = Address.objects.create(
        user=buyer2, full_name='Buyer Two', street='St 2', city='Cluj', postal_code='400001', country='Romania'
    )

    cart1 = Cart.objects.create(user=buyer1)
    CartItem.objects.create(cart=cart1, variant=last_unit_variant, quantity=1)

    cart2 = Cart.objects.create(user=buyer2)
    CartItem.objects.create(cart=cart2, variant=last_unit_variant, quantity=1)

    c1 = Client()
    c1.force_login(buyer1)
    s1 = c1.session
    s1['checkout_address_id'] = addr1.id
    s1['checkout_delivery_id'] = test_data['delivery'].id
    s1.save()

    c2 = Client()
    c2.force_login(buyer2)
    s2 = c2.session
    s2['checkout_address_id'] = addr2.id
    s2['checkout_delivery_id'] = test_data['delivery'].id
    s2.save()

    # Buyer 1 checks out first -> succeeds and reserves the last unit
    resp1 = c1.post(reverse('orders:checkout_pay'))
    assert resp1.status_code == 302
    assert '/payments/checkout/' in resp1.url or '/checkout/success/' in resp1.url
    assert Order.objects.filter(user=buyer1).count() == 1
    assert last_unit_variant.get_available_stock() == 0

    # Buyer 2 attempts checkout for the same last unit -> refused!
    resp2 = c2.post(reverse('orders:checkout_pay'))
    assert resp2.status_code == 302
    assert resp2.url == reverse('cart:cart_detail')
    assert Order.objects.filter(user=buyer2).count() == 0


@pytest.mark.django_db
def test_18_transactional_email_sent_on_paid_webhook(client, mailoutbox, test_data):
    """Test B6: Order confirmation email is sent when webhook marks order Paid."""
    variant = test_data['v1']
    order = Order.objects.create(
        number='EG-8899',
        user=test_data['customer'],
        status=Order.Status.NEW,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('65.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('70.00'),
        shipping_full_name='Customer Test',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101'
    )
    StockReservation.objects.create(
        order=order,
        variant=variant,
        quantity=1,
        expires_at=timezone.now() + timedelta(minutes=30),
        state='active'
    )

    webhook_payload = {
        'id': 'evt_email_8899',
        'type': 'checkout.session.completed',
        'data': {'object': {'metadata': {'order_number': 'EG-8899'}, 'amount_total': 7000}}
    }
    resp = client.post(
        reverse('payments:stripe_webhook'),
        data=json.dumps(webhook_payload),
        content_type='application/json'
    )
    assert resp.status_code == 200
    assert len(mailoutbox) == 1
    assert 'EG-8899' in mailoutbox[0].subject
    assert test_data['customer'].email in mailoutbox[0].to


@pytest.mark.django_db
def test_19_sandbox_card_checkout_approved_and_declined(client, mailoutbox, test_data):
    """Test A6, A7 & B6: Interactive card checkout declines 4000...0002 and approves 4242...4242 via webhook."""
    variant = test_data['v1']
    initial_stock = variant.stock
    customer = test_data['customer']
    client.force_login(customer)

    order = Order.objects.create(
        number='EG-8910',
        user=customer,
        status=Order.Status.NEW,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('65.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('70.00'),
        shipping_full_name='Customer Test',
        shipping_street='Test St',
        shipping_city='Bucharest',
        shipping_postal_code='010101',
    )
    StockReservation.objects.create(
        order=order,
        variant=variant,
        quantity=1,
        expires_at=timezone.now() + timedelta(minutes=30),
        state='active',
    )

    pay_url = reverse('payments:sandbox_checkout', kwargs={'number': order.number})

    # 1. Declined card leaves order New (Unpaid) and does not decrement stock
    resp_declined = client.post(pay_url, {
        'cardholder_name': 'Customer Test',
        'card_number': '4000 0000 0000 0002',
        'expiry': '12/29',
        'cvc': '123',
    })
    assert resp_declined.status_code == 200
    assert b'declined' in resp_declined.content.lower()
    order.refresh_from_db()
    variant.refresh_from_db()
    assert order.status == Order.Status.NEW
    assert variant.stock == initial_stock
    assert len(mailoutbox) == 0

    # 2. Approved test card 4242 4242 4242 4242 triggers webhook -> Paid, stock -1, email sent
    resp_ok = client.post(pay_url, {
        'cardholder_name': 'Customer Test',
        'card_number': '4242 4242 4242 4242',
        'expiry': '12/29',
        'cvc': '424',
    })
    assert resp_ok.status_code == 302
    assert reverse('orders:checkout_success', kwargs={'number': order.number}) in resp_ok.url
    order.refresh_from_db()
    variant.refresh_from_db()
    assert order.status == Order.Status.PAID
    assert variant.stock == initial_stock - 1
    assert len(mailoutbox) == 1


@pytest.mark.django_db
def test_20_checkout_saved_address_with_discount_code(client, test_data):
    """Test A5 & B5: Selecting an existing saved address after applying a discount code proceeds smoothly."""
    from apps.accounts.models import Address

    customer = test_data['customer']
    saved_addr = Address.objects.create(
        user=customer,
        full_name='Customer Saved',
        street='Saved Street 10',
        city='Bucharest',
        postal_code='010101',
        country='Romania',
        is_default=True,
    )
    client.force_login(customer)

    # Add item and apply WELCOME10 discount
    client.post(reverse('cart:cart_add'), {'variant_id': test_data['v1'].id, 'quantity': 1})
    client.post(reverse('cart:cart_discount'), {'code': 'WELCOME10'})

    # Step 1: Submit existing saved address without filling new-address inputs
    resp_addr = client.post(reverse('orders:checkout_address'), {'address_id': str(saved_addr.id)})
    assert resp_addr.status_code == 302
    assert resp_addr.url == reverse('orders:checkout_delivery')

    # Step 2: Delivery
    resp_deliv = client.post(reverse('orders:checkout_delivery'), {'delivery_method_id': test_data['delivery'].id})
    assert resp_deliv.status_code == 302
    assert resp_deliv.url == reverse('orders:checkout_summary')

    # Step 3: Summary shows discount applied
    resp_sum = client.get(reverse('orders:checkout_summary'))
    assert resp_sum.status_code == 200
    assert b'WELCOME10' in resp_sum.content

    # Step 4: Proceed to payment page
    resp_pay = client.post(reverse('orders:checkout_pay'))
    assert resp_pay.status_code == 302
    assert '/payments/checkout/' in resp_pay.url


@pytest.mark.django_db
def test_21_reviews_verified_buyer_only_and_admin_moderation(client, test_data):
    """Test B3: Only verified buyers can review a product; staff can hide/unhide and delete reviews."""
    from apps.catalog.models import Review
    from apps.orders.models import OrderItem

    variant = test_data['v1']
    product = variant.product
    customer = test_data['customer']
    staff = test_data['staff']
    review_url = reverse('catalog:product_review_submit', kwargs={'slug': product.slug})

    # 1. Customer has NOT purchased product yet -> 403 Forbidden
    client.force_login(customer)
    resp_blocked = client.post(review_url, {'rating': 5, 'title': 'Unverified', 'comment': 'Should be blocked'})
    assert resp_blocked.status_code == 403
    assert Review.objects.filter(product=product).count() == 0

    # 2. Customer completes a Paid order for this product -> allowed to review
    paid_order = Order.objects.create(
        number='EG-8950',
        user=customer,
        status=Order.Status.PAID,
        delivery_method=test_data['delivery'],
        subtotal=Decimal('65.00'),
        shipping_cost=Decimal('5.00'),
        total=Decimal('70.00'),
        shipping_full_name='Customer',
        shipping_street='St 1',
        shipping_city='Bucharest',
        shipping_postal_code='010101',
    )
    OrderItem.objects.create(
        order=paid_order,
        variant=variant,
        product_name=product.name,
        variant_label=variant.label,
        unit_price=variant.price,
        quantity=1,
    )

    resp_allowed = client.post(review_url, {
        'rating': 5,
        'title': 'Tournament ready!',
        'comment': 'Great balance and crisp tip response.',
    })
    assert resp_allowed.status_code == 302
    rev = Review.objects.get(product=product, user=customer)
    assert product.average_rating == 5.0

    # 3. Admin hides review -> average_rating hides it; admin deletes review -> removed from DB
    client.force_login(staff)
    resp_hide = client.post(reverse('manage:review_toggle_visibility', kwargs={'id': rev.id}))
    assert resp_hide.status_code == 302
    rev.refresh_from_db()
    assert rev.is_hidden is True
    assert product.average_rating is None

    resp_del = client.post(reverse('manage:review_delete', kwargs={'id': rev.id}))
    assert resp_del.status_code == 302
    assert not Review.objects.filter(id=rev.id).exists()
