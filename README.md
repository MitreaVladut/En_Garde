# En Garde Gear — Fencing Equipment Online Store

**E-Commerce Semester Project · Academic Year 2026–2027**  
**Team Members & Roles:**
- **Stan Oana Adriana** — *Catalog & UI Lead* (`A1`, `A2`, `A8`, `A9`, `A11`, Seed Data, `B1`, `B7`)
- **Mitrea Vladut-Cristian** — *Backend Lead* (`A3`, `A4`, `A5`, `A6`, `A7`, `A10`, `A12`, Docker/PostgreSQL, `B2`, `B5`, `B6`)

> **Disclaimer:** This is a university semester project built for educational demonstration purposes. No real stock is held, no real shipments occur, and only Stripe **test keys** (`sk_test_...`) and Mailtrap sandbox emails are used.

---

## 1. Technology Stack
- **Backend:** Python 3.12 + Django 5 (ORM-only queries, CSRF middleware, Argon2 password hashing)
- **Frontend:** Django HTML5 Server-Rendered Templates + Bootstrap 5.3 (responsive down to 360 px)
- **Database:** PostgreSQL 16 (row-level `SELECT ... FOR UPDATE` locking) with SQLite3 fallback for quick local runs
- **Payments:** Stripe Checkout (test mode) + signature-verified webhook (`/webhooks/stripe/`)
- **Transactional Email:** Mailtrap SMTP Sandbox (`B6`)
- **Testing & Packaging:** `pytest` + `pytest-django` (18 automated tests), Docker Compose

---

## 2. Quick Start (≤ 5 Commands)

### Option A — Docker Compose (Recommended)
```bash
cp .env.example .env
docker compose up --build
```
The entrypoint automatically runs `python manage.py migrate`, seeds the database (`python manage.py seed_data` with 33 products and ~170 variants), and starts the server at **http://127.0.0.1:8000**.

### Option B — Local Python Virtual Environment
```bash
cp .env.example .env
uv venv --python 3.12 .venv && .venv\Scripts\activate
uv pip install -r requirements.txt
python manage.py migrate && python manage.py seed_data
python manage.py runserver
```

---

## 3. Running Automated Tests (`A12`)
Run all **18 automated tests** (cart, totals, discount codes, Stripe webhook signature & idempotency, expired payment reservation release, last-unit concurrency race condition, security 403, order isolation, and B6 transactional email) with a single command:

```bash
# Inside Docker
docker compose exec web pytest

# Or locally
pytest
```

---

## 4. Stripe Sandbox & Local Webhook Setup (`A6`, `A7`)
1. Add your Stripe **test mode** keys to `.env` (startup automatically rejects any `sk_live_` / `pk_live_` key):
   ```env
   STRIPE_PUBLIC_KEY=pk_test_...
   STRIPE_SECRET_KEY=sk_test_...
   STRIPE_WEBHOOK_SECRET=whsec_...
   ```
2. Forward Stripe webhook events locally using the **Stripe CLI**:
   ```bash
   stripe login
   stripe listen --forward-to http://127.0.0.1:8000/webhooks/stripe/
   ```
3. Copy the signing secret (`whsec_...`) printed by `stripe listen` into `.env` as `STRIPE_WEBHOOK_SECRET`.
4. **Stripe Test Cards for Demo:**
   - **Approved payment:** `4242 4242 4242 4242` (any future expiry, any 3-digit CVC) → triggers `checkout.session.completed`, marks order `Paid`, decreases stock, sends confirmation email.
   - **Declined payment:** `4000 0000 0000 0002` (any future expiry, any CVC) → payment fails, order remains `New` (unpaid), reservation is released on expiry/cancel.

---

## 5. Mailtrap Sandbox Setup (`B6`)
To inspect transactional order confirmation emails in Mailtrap:
1. Create a free inbox at [mailtrap.io](https://mailtrap.io) and select **SMTP Settings → Django**.
2. Add your credentials to `.env`:
   ```env
   EMAIL_HOST=sandbox.smtp.mailtrap.io
   EMAIL_PORT=2525
   EMAIL_HOST_USER=your_mailtrap_user
   EMAIL_HOST_PASSWORD=your_mailtrap_pass
   EMAIL_USE_TLS=True
   ```
   *(If `EMAIL_HOST_USER` is left empty, Django automatically falls back to `console.EmailBackend` so emails print cleanly to stdout.)*

---

## 6. Demo Accounts & Sample Data
| Role | Email | Password | Notes |
| :--- | :--- | :--- | :--- |
| **Customer** | `fencer@engarde.com` | `fencer1234` | Has saved shipping addresses and sample orders (`EG-1040`, `EG-1041`, `EG-1042`) |
| **Administrator** | `admin@engarde.com` | `admin1234` | `is_staff=True`, full access to `/manage/` |

- **Special Demo Stock Cases:**
  - Last-unit demo (`stock = 1`): available on competition foil / low-stock variants for demonstrating `A7` reservation locking.
  - Out-of-stock demo (`stock = 0`): Training Scoring Box (`A1` out-of-stock badge & disabled Add to Cart).
- **Demo Discount Codes (`B5`):** `WELCOME10` (10% off) and `FENCER15` (€15 fixed discount).

---

## 7. Implemented Requirements & Bonus Features

### Mandatory Requirements (`A1`–`A12`)
| Code | Requirement | Owner | Implementation Summary |
| :--- | :--- | :--- | :--- |
| **A1** | Product catalog | Oana | Paginated `ListView` (24/page), category slug pages, product detail with variant selector, images & live availability (`stock - active reservations`). |
| **A2** | Basic search | Oana | Case-insensitive `name__icontains` search with *"No products found for '…'"* message and catalog link. |
| **A3** | Shopping cart | Vladut | DB-backed `Cart` & `CartItem` per variant, server-computed totals, stock-limit enforcement, guest-to-user cart merge on login. |
| **A4** | User accounts | Vladut | Custom `User` model, Argon2 password hashing, register/login/logout, multiple saved `Address` entries with default flag. |
| **A5** | Checkout | Vladut | 4-step flow: Address → Delivery Method (Standard €5 / Express €12) → Summary → Stripe Payment + confirmation page with order number. |
| **A6** | Sandbox payment | Vladut | Real Stripe Checkout Session in test mode; order becomes `Paid` **only** on signature-verified `checkout.session.completed` webhook (idempotent via unique `stripe_event_id`). |
| **A7** | Stock management | Vladut | 30-minute `StockReservation` inside `transaction.atomic()` with `SELECT ... FOR UPDATE`; stock decreases on `Paid`, restores on `Cancelled`. |
| **A8** | Order history | Oana | Customer `/orders/` and `/orders/<number>/` views strictly filtered by `request.user` (404 for other users' orders). |
| **A9** | Administration panel | Oana | Custom `/manage/` dashboard (not Django Admin) with product/variant/category CRUD + Pillow image upload, status-filterable order list, and enforced transitions (`New → Paid [webhook] → Shipped → Delivered`, or `Cancelled`). |
| **A10** | Basic security | Vladut | Django forms validation, CSRF middleware, ORM-only queries, `@staff_required` decorator returning HTTP 403 for non-staff on all `/manage/` routes, Stripe signature verification. |
| **A11** | Responsive design | Oana | Bootstrap 5 grid + custom media queries verified at 360 px viewport width with zero horizontal overflow. |
| **A12** | Automated tests | Vladut | 18 `pytest` tests runnable with a single command (`pytest` or `docker compose exec web pytest`). |

### Bonus Features (`B1`, `B2`, `B5`, `B6`, `B7` — 19 pts)
| Code | Bonus | Points | Implementation Summary |
| :--- | :--- | :---: | :--- |
| **B1** | Filtered search | 5 | Combinable filters (category, weapon type, certification, price range, in-stock) + sorting by price/date; all filters preserved in URL query parameters across pagination. |
| **B2** | Recommendations | 4 | "Compatible with" and "Similar" items computed from past order co-purchase counts (`OrderItem`), `weapon_type` attributes, and shared categories. |
| **B3** | Reviews & ratings | 4 | Verified-purchase-only product reviews (1–5 stars + comment), average rating displayed on catalog & product pages, and staff moderation (`/manage/reviews/`) to hide/unhide or delete reviews. |
| **B5** | Discount codes | 3 | Percentage (`WELCOME10`) and fixed (`FENCER15`) server-validated codes with expiry date and max-use tracking. |
| **B6** | Transactional email | 5 | HTML + plain-text order confirmation email sent via Mailtrap SMTP when Stripe webhook confirms payment (`Paid`). |
| **B7** | Wishlist | 2 | Authenticated favourites list (`/wishlist/`) with toggle and one-click "Move to Cart". |

---

## 8. Project Structure
- `apps/catalog/` — Categories, 33 products, ~170 variants, attributes, `seed_data` command, B1 filters, B2 recommendations, B7 wishlist, beginner starter-kit guide.
- `apps/accounts/` — Custom `User`, Argon2 auth, saved `Address` CRUD.
- `apps/cart/` — Persistent `Cart`/`CartItem`, guest session merging, server-side stock checks.
- `apps/orders/` — 4-step checkout, `DeliveryMethod`, `DiscountCode`, `Order`, `OrderItem`, `StockReservation`, customer order history.
- `apps/payments/` — `Payment` model, Stripe webhook handler, B6 Mailtrap email sender.
- `apps/manage/` — Custom staff portal (`/manage/`), `@staff_required` 403 decorator, CRUD & order lifecycle views.
- `tests/` — Automated `pytest` suite (18 tests).

---

## 9. Image Sources & AI Tools Declaration

### Product Descriptions & Images
- All product descriptions were written specifically for this project (no copyrighted store text copied).
- All 33 product photos stored in `static/images/products/` (automatically loaded into media by `python manage.py seed_data`) are either **AI-generated studio product photos** or **freely licensed Wikimedia Commons photographs**:
  - **AI-Generated Studio Photos (12 items):** `club-electric-foil.jpg`, `fie-maraging-electric-foil.jpg`, `standard-electric-epee.jpg`, `fie-bf-white-electric-epee.jpg`, `standard-electric-sabre.jpg`, `fie-maraging-electric-sabre.jpg`, `non-electric-practice-foil-beginners.jpg`, `apex-350n-fencing-jacket-mens.jpg`, `apex-350n-fencing-jacket-womens.jpg`, `pro-800n-fie-fencing-jacket-unisex.jpg`, `pro-800n-fie-fencing-breeches.jpg`, `800n-fie-underarm-plastron.jpg`.
  - **Wikimedia Commons (21 items — Creative Commons Licensed):**
    - `apex-350n-fencing-breeches.jpg`: [File:Fencing knickers.jpg](https://commons.wikimedia.org/wiki/File:Fencing_knickers.jpg) (CC BY 2.5)
    - `350n-fencing-mask-foil-epee.jpg`: [File:Fencingmask.jpg](https://commons.wikimedia.org/wiki/File:Fencingmask.jpg) (CC BY-SA 2.5)
    - `800n-fie-contour-sabre-mask.jpg`: [File:Mask French Fencing Championship 2013 n02.jpg](https://commons.wikimedia.org/wiki/File:Mask_French_Fencing_Championship_2013_n02.jpg) (CC BY 2.5)
    - `padded-fencing-glove-anti-slip-grip.jpg`: [File:Fencing glove.jpg](https://commons.wikimedia.org/wiki/File:Fencing_glove.jpg) (CC BY 2.5)
    - `transparent-foil-sabre-2-prong-body-cord.jpg`: [File:Body cord French Fencing Championship 2013 n01.jpg](https://commons.wikimedia.org/wiki/File:Body_cord_French_Fencing_Championship_2013_n01.jpg) (CC BY 2.5)
    - `epee-3-pin-clear-shell-body-cord.jpg`: [File:Body cord French Fencing Championship 2013 n02.jpg](https://commons.wikimedia.org/wiki/File:Body_cord_French_Fencing_Championship_2013_n02.jpg) (CC BY 2.5)
    - `ultra-flex-mask-to-lame-wire-cord.jpg`: [File:Sabre Body Cord.png](https://commons.wikimedia.org/wiki/File:Sabre_Body_Cord.png) (CC BY-SA 4.0)
    - `inox-foil-electric-lame-vest.jpg`: [File:Lame.jpg](https://commons.wikimedia.org/wiki/File:Lame.jpg) (CC BY-SA 4.0)
    - `inox-sabre-electric-lame-jacket.jpg`: [File:Final 2013 Fencing WCH SFS-EQ t210638.jpg](https://commons.wikimedia.org/wiki/File:Final_2013_Fencing_WCH_SFS-EQ_t210638.jpg) (CC BY 3.0)
    - `digital-3-weapon-tabletop-scoring-apparatus.jpg`: [File:Fencing tester Challenge RFF team t111102.jpg](https://commons.wikimedia.org/wiki/File:Fencing_tester_Challenge_RFF_team_t111102.jpg) (CC BY 2.5)
    - `complete-foil-barrel-spring-point-assembly.jpg`: [File:Foil-IMG 1088-a-white.jpg](https://commons.wikimedia.org/wiki/File:Foil-IMG_1088-a-white.jpg) (CC BY-SA 3.0 fr)
    - `complete-german-epee-point-assembly.jpg`: [File:Epee-IMG 1088-c-white.jpg](https://commons.wikimedia.org/wiki/File:Epee-IMG_1088-c-white.jpg) (CC BY-SA 3.0 fr)
    - `german-epee-point-screws-pack-10.jpg`: [File:Equipment checking challenge RFF 2013 t104609.jpg](https://commons.wikimedia.org/wiki/File:Equipment_checking_challenge_RFF_2013_t104609.jpg) (CC BY 2.5)
    - `heavy-duty-stainless-steel-epee-bell-guard.jpg`: [File:Epee-IMG 1101-white.jpg](https://commons.wikimedia.org/wiki/File:Epee-IMG_1101-white.jpg) (CC BY-SA 3.0 fr)
    - `insulated-foil-bell-guard.jpg`: [File:Foil bellguards.jpg](https://commons.wikimedia.org/wiki/File:Foil_bellguards.jpg) (CC BY 2.0)
    - `visconti-ergonomic-pistol-grip-handle.jpg`: [File:Ergonomic fencing handle-IMG 1091-white.jpg](https://commons.wikimedia.org/wiki/File:Ergonomic_fencing_handle-IMG_1091-white.jpg) (CC BY-SA 3.0 fr)
    - `high-adhesion-fencing-blade-tip-tape.jpg`: [File:Foil-IMG 1088-b-white.jpg](https://commons.wikimedia.org/wiki/File:Foil-IMG_1088-b-white.jpg) (CC BY-SA 3.0 fr)
    - `compact-single-weapon-sword-sleeve-bag.jpg`: [File:Foil fencer equipment French Fencing Championship 2013.jpg](https://commons.wikimedia.org/wiki/File:Foil_fencer_equipment_French_Fencing_Championship_2013.jpg) (CC BY 2.5)
    - `club-double-pocket-weapon-mask-carrier-bag.jpg`: [File:Fencing equipment.jpg](https://commons.wikimedia.org/wiki/File:Fencing_equipment.jpg) (CC BY-SA 3.0)
    - `pro-wheeled-tournament-strip-bag.jpg`: [File:Degen-masker-handschoen.jpg](https://commons.wikimedia.org/wiki/File:Degen-masker-handschoen.jpg) (CC BY-SA 3.0)
    - `armourer-tool-cord-organizer-roll.jpg`: [File:Equipment repair Challenge RFF team t105811.jpg](https://commons.wikimedia.org/wiki/File:Equipment_repair_Challenge_RFF_team_t105811.jpg) (CC BY 2.5)

### AI Tools Used
In accordance with the course guidelines, we declare the use of AI coding assistants during development:
- **Tools used:** Gemini / Antigravity AI coding assistant.
- **Purpose:** Assisting with Django boilerplate scaffolding, Bootstrap 5 template layout refinements, writing `pytest` test cases, drafting seed data structures, and reviewing Stripe webhook / concurrency locking logic.
- Both team members reviewed, tested, and understand every part of the codebase and can explain any module during the P3 code review.
