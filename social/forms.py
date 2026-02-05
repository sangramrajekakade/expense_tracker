from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import (
    Account,
    Budget,
    Category,
    Debt,
    Goal,
    Investment,
    RecurringBill,
    Tag,
    Transaction,
    Watchlist,
)


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        currency_fields = {
            "amount",
            "opening_balance",
            "monthly_income",
            "target_amount",
            "current_amount",
            "principal",
            "balance",
            "min_payment",
            "invested_amount",
            "current_value",
        }
        for name, field in self.fields.items():
            widget = field.widget
            classes = widget.attrs.get("class", "")
            if isinstance(
                widget,
                (
                    forms.TextInput,
                    forms.NumberInput,
                    forms.EmailInput,
                    forms.PasswordInput,
                    forms.DateInput,
                    forms.Select,
                    forms.SelectMultiple,
                    forms.Textarea,
                ),
            ):
                widget.attrs["class"] = f"{classes} input".strip()
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = f"{classes} toggle".strip()
            if not widget.attrs.get("placeholder") and isinstance(
                widget, (forms.TextInput, forms.EmailInput, forms.NumberInput)
            ):
                widget.attrs["placeholder"] = field.label
            if name in {"description", "merchant", "institution"}:
                widget.attrs["data_full"] = "1"
            if name in currency_fields:
                widget.attrs["data_prefix"] = "₹"
            if name in {"interest_rate"}:
                widget.attrs["data_suffix"] = "%"
            if name in {"due_day"}:
                widget.attrs["data_suffix"] = "day"


class SignUpForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")


class AccountForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Account
        fields = ("name", "account_type", "institution", "opening_balance", "color")


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "category_type", "icon", "color")


class TransactionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Transaction
        fields = (
            "account",
            "category",
            "transaction_type",
            "amount",
            "date",
            "description",
            "merchant",
            "is_recurring",
            "tags",
        )

        widgets = {"date": forms.DateInput(attrs={"type": "date"})}


class BudgetForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Budget
        fields = ("category", "month", "amount")
        widgets = {"month": forms.DateInput(attrs={"type": "date"})}


class RecurringBillForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = RecurringBill
        fields = ("name", "amount", "due_day", "frequency", "category", "account", "active")
        help_texts = {"due_day": "Use 1-28 to avoid month-end edge cases."}


class GoalForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Goal
        fields = ("name", "target_amount", "current_amount", "due_date", "priority")
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"})}


class DebtForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Debt
        fields = ("name", "principal", "balance", "interest_rate", "min_payment", "due_day")
        help_texts = {"interest_rate": "Annual interest rate (%)", "due_day": "Payment due day each month."}


class InvestmentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Investment
        fields = ("name", "investment_type", "invested_amount", "current_value", "units")


class TagForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Tag
        fields = ("name", "color")


class WatchlistForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Watchlist
        fields = ("name", "target_amount", "categories", "tags")
