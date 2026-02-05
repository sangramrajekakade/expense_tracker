from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Profile(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    currency = models.CharField(max_length=8, default="INR")
    monthly_income = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    preferred_theme = models.CharField(max_length=32, default="aurora")

    def __str__(self):
        return f"{self.user.username} Profile"


class Account(TimeStampedModel):
    CHECKING = "checking"
    SAVINGS = "savings"
    CASH = "cash"
    CREDIT = "credit"
    INVESTMENT = "investment"
    TYPE_CHOICES = [
        (CHECKING, "Checking"),
        (SAVINGS, "Savings"),
        (CASH, "Cash"),
        (CREDIT, "Credit Card"),
        (INVESTMENT, "Investment"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    account_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=CHECKING)
    institution = models.CharField(max_length=80, blank=True)
    opening_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    color = models.CharField(max_length=16, default="#2f6fed")

    def __str__(self):
        return self.name

    @property
    def balance(self):
        income = (
            self.transactions.filter(transaction_type=Transaction.INCOME)
            .aggregate(total=models.Sum("amount"))
            .get("total")
            or Decimal("0")
        )
        expense = (
            self.transactions.filter(transaction_type=Transaction.EXPENSE)
            .aggregate(total=models.Sum("amount"))
            .get("total")
            or Decimal("0")
        )
        return self.opening_balance + income - expense


class Category(TimeStampedModel):
    EXPENSE = "expense"
    INCOME = "income"
    TYPE_CHOICES = [(EXPENSE, "Expense"), (INCOME, "Income")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    category_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=EXPENSE)
    icon = models.CharField(max_length=24, blank=True)
    color = models.CharField(max_length=16, default="#ff8a3d")

    def __str__(self):
        return self.name


class Tag(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=40)
    color = models.CharField(max_length=16, default="#2563eb")

    def __str__(self):
        return self.name


class Transaction(TimeStampedModel):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"
    TYPE_CHOICES = [
        (EXPENSE, "Expense"),
        (INCOME, "Income"),
        (TRANSFER, "Transfer"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    account = models.ForeignKey(Account, related_name="transactions", on_delete=models.CASCADE)
    category = models.ForeignKey(
        Category, related_name="transactions", on_delete=models.SET_NULL, null=True, blank=True
    )
    tags = models.ManyToManyField("Tag", related_name="transactions", blank=True)
    transaction_type = models.CharField(max_length=12, choices=TYPE_CHOICES, default=EXPENSE)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(default=timezone.now)
    description = models.CharField(max_length=140, blank=True)
    merchant = models.CharField(max_length=80, blank=True)
    is_recurring = models.BooleanField(default=False)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.account.name} {self.amount}"


class Watchlist(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    categories = models.ManyToManyField(Category, blank=True)
    tags = models.ManyToManyField(Tag, blank=True)

    def __str__(self):
        return self.name


class Budget(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    month = models.DateField(help_text="Use the first day of the month.")
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        unique_together = ("user", "category", "month")

    def __str__(self):
        return f"{self.category.name} {self.month}"


class RecurringBill(TimeStampedModel):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"
    FREQ_CHOICES = [
        (WEEKLY, "Weekly"),
        (MONTHLY, "Monthly"),
        (YEARLY, "Yearly"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    due_day = models.PositiveIntegerField(default=1, help_text="Day of month for monthly bills.")
    frequency = models.CharField(max_length=10, choices=FREQ_CHOICES, default=MONTHLY)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    account = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Goal(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2)
    current_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    due_date = models.DateField(null=True, blank=True)
    priority = models.PositiveIntegerField(default=3)

    def __str__(self):
        return self.name

    @property
    def progress(self):
        if self.target_amount == 0:
            return 0
        return float((self.current_amount / self.target_amount) * Decimal("100"))


class Debt(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    principal = models.DecimalField(max_digits=12, decimal_places=2)
    balance = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    min_payment = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    due_day = models.PositiveIntegerField(default=1)

    def __str__(self):
        return self.name


class Investment(TimeStampedModel):
    STOCK = "stock"
    FUND = "fund"
    CRYPTO = "crypto"
    GOLD = "gold"
    TYPE_CHOICES = [
        (STOCK, "Stock"),
        (FUND, "Fund"),
        (CRYPTO, "Crypto"),
        (GOLD, "Gold"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    investment_type = models.CharField(max_length=12, choices=TYPE_CHOICES, default=FUND)
    invested_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    current_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    units = models.DecimalField(max_digits=12, decimal_places=4, default=0)

    def __str__(self):
        return self.name

    @property
    def return_pct(self):
        if self.invested_amount == 0:
            return 0
        return float(((self.current_value - self.invested_amount) / self.invested_amount) * Decimal("100"))


class NetWorthSnapshot(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField(default=timezone.now)
    total_assets = models.DecimalField(max_digits=14, decimal_places=2)
    total_liabilities = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["-date"]

    @property
    def net_worth(self):
        return self.total_assets - self.total_liabilities


class ChatThread(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=120, blank=True)

    def __str__(self):
        return self.title or f"Chat {self.id}"


class ChatMessage(TimeStampedModel):
    USER = "user"
    ASSISTANT = "assistant"
    ROLE_CHOICES = [
        (USER, "User"),
        (ASSISTANT, "Assistant"),
    ]

    thread = models.ForeignKey(ChatThread, related_name="messages", on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:40]}"
