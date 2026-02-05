import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import (
    Account,
    Budget,
    Category,
    Debt,
    Goal,
    Investment,
    NetWorthSnapshot,
    Profile,
    RecurringBill,
    Transaction,
    ChatThread,
    ChatMessage,
    Tag,
    Watchlist,
)


def _seed_user(user):
    expense_categories = [
        "Food",
        "Transport",
        "Rent",
        "Utilities",
        "Subscriptions",
        "Shopping",
        "Health",
        "Travel",
        "Education",
        "Entertainment",
    ]
    income_categories = ["Salary", "Freelance", "Interest", "Bonus"]
    tag_names = ["Essentials", "Lifestyle", "Fuel", "Dining Out", "Health", "Education"]

    existing_names = set(Category.objects.filter(user=user).values_list("name", flat=True))
    categories = []
    for name in expense_categories:
        if name not in existing_names:
            categories.append(Category(user=user, name=name, category_type=Category.EXPENSE))
    for name in income_categories:
        if name not in existing_names:
            categories.append(Category(user=user, name=name, category_type=Category.INCOME))
    if categories:
        Category.objects.bulk_create(categories)

    expense_objs = list(Category.objects.filter(user=user, category_type=Category.EXPENSE))
    income_objs = list(Category.objects.filter(user=user, category_type=Category.INCOME))

    existing_tags = set(Tag.objects.filter(user=user).values_list("name", flat=True))
    tags = []
    for name in tag_names:
        if name not in existing_tags:
            tags.append(Tag(user=user, name=name))
    if tags:
        Tag.objects.bulk_create(tags)
    tag_objs = list(Tag.objects.filter(user=user))

    account_names = set(Account.objects.filter(user=user).values_list("name", flat=True))
    accounts = []
    if "Axis Checking" not in account_names:
        accounts.append(
            Account(
                user=user,
                name="Axis Checking",
                account_type=Account.CHECKING,
                opening_balance=25000,
            )
        )
    if "HDFC Savings" not in account_names:
        accounts.append(
            Account(
                user=user,
                name="HDFC Savings",
                account_type=Account.SAVINGS,
                opening_balance=80000,
            )
        )
    if "Cash Wallet" not in account_names:
        accounts.append(
            Account(
                user=user,
                name="Cash Wallet",
                account_type=Account.CASH,
                opening_balance=5000,
            )
        )
    if "ICICI Credit" not in account_names:
        accounts.append(
            Account(
                user=user,
                name="ICICI Credit",
                account_type=Account.CREDIT,
                opening_balance=0,
            )
        )
    if accounts:
        Account.objects.bulk_create(accounts)
    account_objs = list(Account.objects.filter(user=user))

    merchants = [
        "Swiggy",
        "Zomato",
        "Uber",
        "Amazon",
        "Flipkart",
        "DMart",
        "Apollo",
        "Netflix",
        "Electricity Board",
        "Airtel",
        "IRCTC",
        "BookMyShow",
        "Croma",
        "Decathlon",
        "Cafe Coffee Day",
    ]

    today = timezone.localdate()
    existing_txn = Transaction.objects.filter(user=user).count()
    target_txn = 100
    to_create = max(target_txn - existing_txn, 0)
    transactions = []
    for i in range(to_create):
        is_income = i % 5 == 0
        txn_type = Transaction.INCOME if is_income else Transaction.EXPENSE
        category = random.choice(income_objs if is_income else expense_objs) if income_objs or expense_objs else None
        account = random.choice(account_objs) if account_objs else None
        amount = Decimal(random.randint(1500, 7000)) if is_income else Decimal(random.randint(120, 4500))
        txn_date = today - timedelta(days=random.randint(0, 120))
        merchant = random.choice(merchants)
        if category and account:
            transactions.append(
                Transaction(
                    user=user,
                    account=account,
                    category=category,
                    transaction_type=txn_type,
                    amount=amount,
                    date=txn_date,
                    description=f"{merchant} {category.name}",
                    merchant=merchant,
                    is_recurring=(i % 12 == 0),
                )
            )
    if transactions:
        Transaction.objects.bulk_create(transactions)
        if tag_objs:
            created_tx = list(
                Transaction.objects.filter(user=user).order_by("-created_at")[: len(transactions)]
            )
            for tx in created_tx:
                if random.random() < 0.6:
                    tx.tags.add(random.choice(tag_objs))

    # Ensure budget categories show activity in the current month for demo
    start_month = today.replace(day=1)
    if expense_objs and account_objs:
        for cat in expense_objs[:5]:
            existing_count = Transaction.objects.filter(
                user=user,
                category=cat,
                transaction_type=Transaction.EXPENSE,
                date__gte=start_month,
            ).count()
            needed = max(3 - existing_count, 0)
            if needed:
                month_transactions = []
                for _ in range(needed):
                    merchant = random.choice(merchants)
                    month_transactions.append(
                        Transaction(
                            user=user,
                            account=random.choice(account_objs),
                            category=cat,
                            transaction_type=Transaction.EXPENSE,
                            amount=Decimal(random.randint(200, 1500)),
                            date=today - timedelta(days=random.randint(0, 10)),
                            description=f"{merchant} {cat.name}",
                            merchant=merchant,
                            is_recurring=False,
                        )
                    )
                Transaction.objects.bulk_create(month_transactions)

    if not Budget.objects.filter(user=user).exists():
        for cat in expense_objs[:5]:
            Budget.objects.create(user=user, category=cat, month=start_month, amount=Decimal(8000))

    if not RecurringBill.objects.filter(user=user).exists() and expense_objs and account_objs:
        RecurringBill.objects.bulk_create(
            [
                RecurringBill(
                    user=user,
                    name="Home Rent",
                    amount=Decimal(18000),
                    due_day=5,
                    frequency=RecurringBill.MONTHLY,
                    category=next((c for c in expense_objs if c.name == "Rent"), expense_objs[0]),
                    account=account_objs[1],
                ),
                RecurringBill(
                    user=user,
                    name="Internet",
                    amount=Decimal(1200),
                    due_day=12,
                    frequency=RecurringBill.MONTHLY,
                    category=next((c for c in expense_objs if c.name == "Utilities"), expense_objs[1]),
                    account=account_objs[0],
                ),
                RecurringBill(
                    user=user,
                    name="Streaming",
                    amount=Decimal(799),
                    due_day=18,
                    frequency=RecurringBill.MONTHLY,
                    category=next((c for c in expense_objs if c.name == "Subscriptions"), expense_objs[2]),
                    account=account_objs[0],
                ),
            ]
        )

    if not Goal.objects.filter(user=user).exists():
        Goal.objects.bulk_create(
            [
                Goal(
                    user=user,
                    name="Emergency Fund",
                    target_amount=Decimal(150000),
                    current_amount=Decimal(45000),
                    due_date=today + timedelta(days=240),
                    priority=1,
                ),
                Goal(
                    user=user,
                    name="Goa Trip",
                    target_amount=Decimal(50000),
                    current_amount=Decimal(12000),
                    due_date=today + timedelta(days=120),
                    priority=2,
                ),
            ]
        )

    if not Debt.objects.filter(user=user).exists():
        Debt.objects.bulk_create(
            [
                Debt(
                    user=user,
                    name="Car Loan",
                    principal=Decimal(350000),
                    balance=Decimal(220000),
                    interest_rate=Decimal("9.5"),
                    min_payment=Decimal(9000),
                    due_day=7,
                ),
                Debt(
                    user=user,
                    name="Credit Card",
                    principal=Decimal(40000),
                    balance=Decimal(28000),
                    interest_rate=Decimal("24.0"),
                    min_payment=Decimal(3000),
                    due_day=15,
                ),
            ]
        )

    if not Investment.objects.filter(user=user).exists():
        Investment.objects.bulk_create(
            [
                Investment(
                    user=user,
                    name="Index Fund",
                    investment_type=Investment.FUND,
                    invested_amount=Decimal(120000),
                    current_value=Decimal(138000),
                    units=Decimal("120.5"),
                ),
                Investment(
                    user=user,
                    name="Bluechip Stocks",
                    investment_type=Investment.STOCK,
                    invested_amount=Decimal(80000),
                    current_value=Decimal(95000),
                    units=Decimal("35.2"),
                ),
                Investment(
                    user=user,
                    name="Digital Gold",
                    investment_type=Investment.GOLD,
                    invested_amount=Decimal(35000),
                    current_value=Decimal(37000),
                    units=Decimal("15.7"),
                ),
            ]
        )

    if not NetWorthSnapshot.objects.filter(user=user).exists():
        total_assets = sum([acc.balance for acc in account_objs], Decimal("0")) + sum(
            [inv.current_value for inv in Investment.objects.filter(user=user)], Decimal("0")
        )
        total_liabilities = sum([debt.balance for debt in Debt.objects.filter(user=user)], Decimal("0"))
        for i in range(6):
            drift = Decimal(random.uniform(-0.03, 0.04))
            NetWorthSnapshot.objects.create(
                user=user,
                date=today - timedelta(days=30 * (5 - i)),
                total_assets=total_assets * (1 + drift),
                total_liabilities=total_liabilities,
            )

    if not ChatThread.objects.filter(user=user).exists():
        thread = ChatThread.objects.create(user=user, title="Spending Overview")
        ChatMessage.objects.bulk_create(
            [
                ChatMessage(thread=thread, role=ChatMessage.USER, content="How is my spending this month?"),
                ChatMessage(
                    thread=thread,
                    role=ChatMessage.ASSISTANT,
                    content="Your spending is concentrated in Food and Transport. Safe-to-spend is positive but tight.",
                ),
            ]
        )
        thread_two = ChatThread.objects.create(user=user, title="Budget Coaching")
        ChatMessage.objects.bulk_create(
            [
                ChatMessage(thread=thread_two, role=ChatMessage.USER, content="Which category needs a budget cap?"),
                ChatMessage(
                    thread=thread_two,
                    role=ChatMessage.ASSISTANT,
                    content="Subscriptions and Shopping are trending higher. Set a cap and review weekly drift.",
                ),
            ]
        )

    if not Watchlist.objects.filter(user=user).exists() and expense_objs:
        groceries = next((c for c in expense_objs if c.name == "Food"), expense_objs[0])
        transport = next((c for c in expense_objs if c.name == "Transport"), expense_objs[1])
        wl1 = Watchlist.objects.create(user=user, name="Essentials Watch", target_amount=Decimal(12000))
        wl1.categories.add(groceries, transport)
        if tag_objs:
            wl2 = Watchlist.objects.create(user=user, name="Lifestyle Cap", target_amount=Decimal(8000))
            wl2.tags.add(tag_objs[1])

    Profile.objects.filter(user=user).update(currency="INR", monthly_income=Decimal(90000))


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)
        first_user = sender.objects.order_by("id").first()
        if first_user and first_user.id == instance.id:
            _seed_user(instance)
