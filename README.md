# ✈️ Online cinema API

## 📋 Contents

- [🔧 Features](#-features)
    - 🔐 [**Authentication & Authorization**](#authentication--authorization) — email registration and activation, JWT authentication, password management, refresh tokens, and role-based access control.
    - 👤 [**User Profiles**](#user-profiles) — profile management, avatars, personal information, and user preferences.
    - 🎬 [**Movie Catalog**](#movie-catalog) — movie browsing, search, filtering, sorting, ratings, likes/dislikes, comments, genres, and favorites.
    - 🛠️ [**Content Management**](#content-management) — moderator tools for managing movies, genres, actors, directors, and certifications.
    - 🛒 [**Shopping Cart**](#shopping-cart) — add, remove, and manage movies before purchase with availability and ownership validation.
    - 📦 [**Orders**](#orders) — order creation, history, status tracking, cancellation, price validation, and purchase management.
    - 💳 [**Payments**](#payments) — Stripe integration, payment validation, webhooks, refunds, transaction history, and payment notifications.
    - 🔔 [**Notifications & Email**](#notifications--email) — account activation, password reset, order/payment confirmations, and comment notifications.
    - ⚙️ [**Background Tasks**](#background-tasks) — scheduled cleanup of expired tokens and asynchronous tasks using Celery and Celery Beat.
    - 🔒 [**Business Rules & Validation**](#business-rules--validation) — protection against duplicate purchases, unavailable movies, invalid orders, and unauthorized operations.
    - 🐳 [**Docker & Docker Compose**](#docker--docker-compose) — containerized application with managed services and a simple single-command setup.
    - 🧪 [**Testing**](#testing) — comprehensive unit, integration, and functional test coverage for core application features and business logic.

- [🛠 Technologies](#-technologies)
- [📦 Installation](#-installation)
- [🧪 Testing](#-testing)
- [📌 Examples of Use](#-examples-of-use)

---


## Authentication & Authorization

- User registration with email verification and 24-hour activation links.
- Resend activation links after expiration.
- JWT-based authentication with access and refresh tokens.
- Logout with refresh token revocation.
- Password change and password reset via email.
- Password complexity validation.
- Role-based access control with User, Moderator, and Admin groups.
- Admin management of users, roles, and account activation.
- Automatic cleanup of expired tokens using Celery Beat.

## User Profiles

- Manage personal profile information.
- Upload and manage user avatars.
- Store optional personal information such as name, gender, date of birth, and bio.

## Movie Catalog

- Browse movies with pagination.
- View detailed movie information.
- Search movies by title, description, actor, or director.
- Filter and sort movies by different criteria.
- Browse movies by genre.
- Like and dislike movies.
- Rate movies using a 10-point scale.
- Add and remove movies from favorites.
- Search, filter, and sort movies in the favorites list.
- Write comments and receive notifications about replies and likes.

## Content Management

- CRUD operations for movies, genres, actors, directors, and certifications.
- Prevent deletion of movies that have already been purchased.
- Notify moderators when deleting movies that are present in users' carts.

## Shopping Cart

- Add and remove movies from the cart.
- Prevent duplicate movies in the same cart.
- Prevent users from purchasing movies they already own.
- Clear the entire cart.
- View movie title, price, genre, and release year.
- Purchase all available cart items in a single order.
- Validate movie availability and prices before creating an order.
- Allow moderators to inspect users' carts.

## Orders

- Create orders from shopping cart items.
- Track pending, paid, and canceled orders.
- View complete order history.
- View order date, movies, total amount, and status.
- Revalidate movie availability and total price before payment.
- Cancel orders before payment.
- Support refund-based cancellation for completed purchases.
- Store historical movie prices at the time of ordering.
- Allow moderators to filter orders by user, date, and status.

## Payments

- Stripe payment integration.
- Payment validation and order total verification.
- Stripe webhook processing.
- Support successful, canceled, and refunded payments.
- Automatic order status updates after successful payment.
- Payment history and transaction tracking.
- Store payment details for individual order items.
- Payment confirmation emails.
- Moderator access to payment records and filters.

## Notifications & Email

- Account activation emails.
- Password reset emails.
- Order and payment confirmation emails.
- Notifications for comment replies and likes.
- Asynchronous email processing.

## Background Tasks

- Remove expired activation tokens.
- Remove expired password reset tokens.
- Process asynchronous email notifications.
- Execute scheduled tasks using Celery and Celery Beat.

## Business Rules & Validation

- Email uniqueness validation.
- Password complexity validation.
- Protected resource access control.
- Duplicate cart item prevention.
- Duplicate purchase prevention.
- Movie availability validation.
- Order total validation before payment.
- Pending order conflict prevention.
- Purchased movie deletion protection.
- Stripe payment validation through webhooks.
- Historical price preservation for orders and payments.

## Docker & Docker Compose

- Docker-based project containerization.
- Docker Compose configuration for application and supporting services.
- Custom Docker images and service configuration.
- Simple project setup and launch using Docker Compose.

## Testing

- Testing of API endpoints, validation logic, business rules, and core functionality.
- Unit, integration, and functional tests for authentication, movies, cart, orders, and payments.
- Coverage of successful scenarios, validation errors, and end-to-end user workflows.

---

## 🛠 Technologies

- Python
- SQLite
- PostgresSQL
- Redis
- Celery
- PgAdmin
- MailHog
- MinIO
- Docker, Docker Compose

## ⚙️ Installation

### 1. Clone the project

```bash
git clone https://github.com/apmaz/fastapi-online-cinema.git
cd fastapi-online-cinema
```

### 2. Configure environment variables

Rename `.env.sample` to `.env`:

```bash
mv .env.sample .env
```

Configure the required environment variables:

```env
# PostgreSQL
POSTGRES_DB=cinema_db
POSTGRES_DB_PORT=5432
POSTGRES_USER=admin
POSTGRES_PASSWORD=password
POSTGRES_HOST=db

# Email settings for MailHog
EMAIL_HOST=mailhog
EMAIL_PORT=1025
EMAIL_HOST_USER=user
EMAIL_HOST_PASSWORD=password
EMAIL_USE_TLS=False
MAILHOG_API_PORT=8025

# MailHog
MAILHOG_USER=admin
MAILHOG_PASSWORD=password

# Stripe
BASE_URL=http://127.0.0.1:8000
STRIPE_SECRET_KEY=sk_test
STRIPE_WEBHOOK_SECRET=whsec_test

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1
INTERVAL_DELETE_EXPIRED_ACTIVATION_TOKEN=60

# JWT keys
SECRET_KEY_ACCESS=secret_access_key_test
SECRET_KEY_REFRESH=secret_refresh_key_test
JWT_SIGNING_ALGORITHM=HS256

# MinIO
MINIO_ROOT_USER=admin
MINIO_ROOT_PASSWORD=password
MINIO_HOST=minio
MINIO_PORT=9000
MINIO_STORAGE=minio-cinema-storage

# pgAdmin
PGADMIN_DEFAULT_EMAIL=admin@gmail.com
PGADMIN_DEFAULT_PASSWORD=password
```

### 3. Build and run the project

#### Linux

```bash
docker compose up --build
```

#### Windows

```bash
docker-compose up --build
```

After starting the Docker Compose services:

| Service | URL |
|---|---|
| **API** | [http://localhost:8000/docs/](http://localhost:8000/docs/) |
| **pgAdmin** | [http://localhost:3333](http://localhost:3333) |
| **MailHog UI** | [http://localhost:8025](http://localhost:8025) |
| **MinIO Console** | [http://localhost:9001](http://localhost:9001) |

Use the credentials from `.env` to access pgAdmin, MailHog, and MinIO.

### 4. Test Accounts

The project is pre-seeded with test data.

| Role | Email | Password |
|---|---|---|
| **Admin** | `test_admin@example.com` | `Password123!` |
| **Moderator** | `test_moderator@example.com` | `Password123!` |
| **User** | `test_user@example.com` | `Password123!` |

All test accounts are activated and ready to use.

---

## 🧪 Testing

### Run tests locally

```bash
python -m pytest src/tests
```

### Run tests inside the container

```bash
python -m pytest src/tests
```

### Run Flake8

```bash
flake8
```

---

## 📌 Examples of Use

![Cinema API](docs/01_cinema_api.png)

![Cinema API](docs/02_cinema_api.png)

![Cinema API](docs/03_cinema_api.png)

![Cinema API](docs/04_cinema_api.png)

![Cinema API](docs/05_cinema_api.png)

![Cinema API](docs/06_cinema_api.png)
