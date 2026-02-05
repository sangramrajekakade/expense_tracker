from datetime import date, timedelta
import json
from decimal import Decimal

from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import models
from django.db.models import Sum
from django.http import JsonResponse, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .ai import LLMError, chat_completion, parse_json_response
from .forms import (
    AccountForm,
    BudgetForm,
    CategoryForm,
    DebtForm,
    GoalForm,
    InvestmentForm,
    RecurringBillForm,
    SignUpForm,
    TagForm,
    TransactionForm,
    WatchlistForm,
)
from .models import (
    Account,
    Budget,
    Category,
    Debt,
    Goal,
    Investment,
    NetWorthSnapshot,
    RecurringBill,
    Transaction,
    ChatThread,
    ChatMessage,
    Tag,
    Watchlist,
)


def _sum(queryset):
    return queryset.aggregate(total=Sum("amount")).get("total") or Decimal("0")


def _sum_field(queryset, field):
    return queryset.aggregate(total=Sum(field)).get("total") or Decimal("0")


def signup(request):
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("dashboard")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})


def _finance_summary(user):
    today = timezone.localdate()
    start_month = today.replace(day=1)
    if start_month.month == 12:
        next_month = date(start_month.year + 1, 1, 1)
    else:
        next_month = date(start_month.year, start_month.month + 1, 1)

    transactions = Transaction.objects.filter(user=user)
    expenses = transactions.filter(transaction_type=Transaction.EXPENSE)
    incomes = transactions.filter(transaction_type=Transaction.INCOME)

    month_expense = _sum(expenses.filter(date__gte=start_month))
    month_income = _sum(incomes.filter(date__gte=start_month))
    recurring = RecurringBill.objects.filter(user=user, active=True)
    recurring_total = _sum_field(recurring, "amount")

    top_categories = (
        expenses.filter(date__gte=start_month)
        .values("category__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")[:6]
    )

    budgets = Budget.objects.filter(user=user, month=start_month)
    budget_status = []
    for budget in budgets:
        spent = _sum(
            expenses.filter(category=budget.category, date__gte=start_month, date__lt=next_month)
        )
        percent = (spent / budget.amount * Decimal("100")) if budget.amount else Decimal("0")
        budget_status.append(
            {
                "category": budget.category.name,
                "budget": float(budget.amount),
                "spent": float(spent),
                "percent": float(percent),
            }
        )

    accounts = Account.objects.filter(user=user)
    total_assets = sum([acc.balance for acc in accounts], Decimal("0"))
    investment_value = _sum_field(Investment.objects.filter(user=user), "current_value")
    total_assets += investment_value
    total_liabilities = _sum_field(Debt.objects.filter(user=user), "balance")
    net_worth = total_assets - total_liabilities

    return {
        "month_income": float(month_income),
        "month_expense": float(month_expense),
        "recurring_total": float(recurring_total),
        "safe_to_spend": float(month_income - month_expense - recurring_total),
        "burn_rate": float((month_expense / month_income * Decimal("100")) if month_income else Decimal("0")),
        "top_categories": [
            {"name": item["category__name"] or "Uncategorized", "total": float(item["total"])}
            for item in top_categories
        ],
        "budget_status": budget_status,
        "debts": [
            {"name": d.name, "balance": float(d.balance), "rate": float(d.interest_rate)}
            for d in Debt.objects.filter(user=user)
        ],
        "goals": [
            {"name": g.name, "target": float(g.target_amount), "current": float(g.current_amount)}
            for g in Goal.objects.filter(user=user)
        ],
        "investments": [
            {"name": i.name, "current": float(i.current_value), "invested": float(i.invested_amount)}
            for i in Investment.objects.filter(user=user)
        ],
        "net_worth": float(net_worth),
    }


def _assistant_answer(user, question):
    summary = _finance_summary(user)
    recent = list(
        Transaction.objects.filter(user=user)
        .select_related("category", "account")
        .order_by("-date")[:12]
    )
    recent_data = [
        {
            "date": str(txn.date),
            "amount": float(txn.amount),
            "type": txn.transaction_type,
            "category": txn.category.name if txn.category else None,
            "account": txn.account.name,
            "merchant": txn.merchant,
        }
        for txn in recent
    ]
    prompt = (
        "You are a helpful personal finance analyst. Use the data to answer the question. "
        "Be concise and actionable. INR currency."
        f"\n\nSUMMARY:\n{json.dumps(summary)}"
        f"\n\nRECENT_TRANSACTIONS:\n{json.dumps(recent_data)}"
        f"\n\nQUESTION:\n{question}"
    )
    messages = [
        {"role": "system", "content": "You provide friendly, practical finance advice."},
        {"role": "user", "content": prompt},
    ]
    try:
        return chat_completion(messages, temperature=0.2, max_tokens=500)
    except LLMError as exc:
        return f"AI service is unavailable: {exc}"


def _chat_context_payload(user):
    summary = _finance_summary(user)
    recent_transactions = list(
        Transaction.objects.filter(user=user)
        .select_related("category", "account")
        .order_by("-date")[:20]
    )
    budgets = list(Budget.objects.filter(user=user).order_by("-month")[:6])
    recurring = list(RecurringBill.objects.filter(user=user, active=True)[:8])
    debts = list(Debt.objects.filter(user=user)[:6])
    goals = list(Goal.objects.filter(user=user)[:6])
    investments = list(Investment.objects.filter(user=user)[:6])
    accounts = list(Account.objects.filter(user=user))

    return {
        "summary": summary,
        "recent_transactions": [
            {
                "date": str(txn.date),
                "amount": float(txn.amount),
                "type": txn.transaction_type,
                "category": txn.category.name if txn.category else None,
                "account": txn.account.name,
                "merchant": txn.merchant,
                "note": txn.description,
            }
            for txn in recent_transactions
        ],
        "budgets": [
            {"category": b.category.name, "month": str(b.month), "amount": float(b.amount)}
            for b in budgets
        ],
        "recurring_bills": [
            {"name": r.name, "amount": float(r.amount), "frequency": r.frequency, "due_day": r.due_day}
            for r in recurring
        ],
        "debts": [
            {"name": d.name, "balance": float(d.balance), "rate": float(d.interest_rate)}
            for d in debts
        ],
        "goals": [
            {"name": g.name, "target": float(g.target_amount), "current": float(g.current_amount)}
            for g in goals
        ],
        "investments": [
            {"name": i.name, "current": float(i.current_value), "invested": float(i.invested_amount)}
            for i in investments
        ],
        "accounts": [
            {"name": a.name, "type": a.account_type, "balance": float(a.balance)}
            for a in accounts
        ],
    }


def _chat_answer(user, thread, question):
    context_payload = _chat_context_payload(user)
    history = list(thread.messages.order_by("-created_at")[:10])
    history.reverse()
    messages = [
        {
            "role": "system",
            "content": "You are a finance assistant. Use the JSON context to answer. Be concise and practical. INR currency.",
        },
        {
            "role": "system",
            "content": f"CONTEXT_JSON:\n{json.dumps(context_payload)}",
        },
    ]
    for msg in history:
        messages.append({"role": msg.role, "content": msg.content})
    messages.append({"role": "user", "content": question})
    try:
        return chat_completion(messages, temperature=0.2, max_tokens=600)
    except LLMError as exc:
        return f"AI service is unavailable: {exc}"


@login_required
def dashboard(request):
    today = timezone.localdate()
    start_month = today.replace(day=1)
    if start_month.month == 12:
        next_month = date(start_month.year + 1, 1, 1)
    else:
        next_month = date(start_month.year, start_month.month + 1, 1)
    accounts = Account.objects.filter(user=request.user)
    transactions = Transaction.objects.filter(user=request.user)
    expenses = transactions.filter(transaction_type=Transaction.EXPENSE)
    incomes = transactions.filter(transaction_type=Transaction.INCOME)

    month_expense = _sum(expenses.filter(date__gte=start_month))
    month_income = _sum(incomes.filter(date__gte=start_month))
    month_saving = month_income - month_expense

    total_assets = sum([acc.balance for acc in accounts], Decimal("0"))
    investment_value = _sum_field(Investment.objects.filter(user=request.user), "current_value")
    total_assets += investment_value
    total_liabilities = _sum_field(Debt.objects.filter(user=request.user), "balance")
    net_worth = total_assets - total_liabilities

    recurring = RecurringBill.objects.filter(user=request.user, active=True)
    recurring_total = _sum_field(recurring, "amount")

    safe_to_spend = month_income - month_expense - recurring_total
    burn_rate = (month_expense / month_income * Decimal("100")) if month_income else Decimal("0")

    top_categories = (
        expenses.filter(date__gte=start_month)
        .values("category__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")[:6]
    )

    cashflow = []
    for i in range(6):
        window_start = today - timedelta(days=30 * (i + 1))
        window_end = today - timedelta(days=30 * i)
        cashflow.append(
            {
                "label": window_start.strftime("%b %d"),
                "income": _sum(incomes.filter(date__gte=window_start, date__lt=window_end)),
                "expense": _sum(expenses.filter(date__gte=window_start, date__lt=window_end)),
            }
        )
    cashflow.reverse()

    weekday_spend = []
    for i in range(7):
        weekday_spend.append(
            _sum(expenses.filter(date__week_day=(i + 1)))
        )
    weekend_spend = (weekday_spend[0] or Decimal("0")) + (weekday_spend[6] or Decimal("0"))
    total_weekday = sum(weekday_spend, Decimal("0"))
    weekend_ratio = (weekend_spend / total_weekday * Decimal("100")) if total_weekday else Decimal("0")

    goals = Goal.objects.filter(user=request.user).order_by("priority")[:4]
    debts = Debt.objects.filter(user=request.user).order_by("-interest_rate")[:4]
    investments = Investment.objects.filter(user=request.user).order_by("-current_value")[:4]

    budgets = Budget.objects.filter(user=request.user)
    budget_status = []
    for budget in budgets:
        budget_start = budget.month.replace(day=1)
        if budget_start.month == 12:
            budget_end = date(budget_start.year + 1, 1, 1)
        else:
            budget_end = date(budget_start.year, budget_start.month + 1, 1)
        spent = _sum(
            expenses.filter(category=budget.category, date__gte=budget_start, date__lt=budget_end)
        )
        percent = (spent / budget.amount * Decimal("100")) if budget.amount else Decimal("0")
        budget_status.append(
            {
                "name": budget.category.name,
                "budget": budget.amount,
                "spent": spent,
                "percent": float(percent),
            }
        )
    budget_status = sorted(budget_status, key=lambda x: x["percent"], reverse=True)[:4]

    invested_total = _sum_field(Investment.objects.filter(user=request.user), "invested_amount")
    investment_value = _sum_field(Investment.objects.filter(user=request.user), "current_value")
    investment_return = investment_value - invested_total
    investment_return_pct = (
        (investment_return / invested_total * Decimal("100")) if invested_total else Decimal("0")
    )

    alerts = []
    if burn_rate > 80:
        alerts.append("Budget burn rate above 80% this month.")
    if recurring.count() >= 6:
        alerts.append("Subscription creep: 6+ recurring bills detected.")
    if safe_to_spend < 0:
        alerts.append("Safe-to-spend is negative after recurring bills.")

    latest_snapshot = NetWorthSnapshot.objects.filter(user=request.user).first()
    snapshots = list(NetWorthSnapshot.objects.filter(user=request.user).order_by("-date")[:8])
    snapshots.reverse()
    networth_labels = [snap.date.strftime("%b %d") for snap in snapshots]
    networth_values = [float(snap.net_worth) for snap in snapshots]

    watchlists = []
    for wl in Watchlist.objects.filter(user=request.user):
        tx_qs = expenses.filter(date__gte=start_month, date__lt=next_month)
        if wl.categories.exists():
            tx_qs = tx_qs.filter(category__in=wl.categories.all())
        if wl.tags.exists():
            tx_qs = tx_qs.filter(tags__in=wl.tags.all()).distinct()
        spent = _sum(tx_qs)
        percent = (spent / wl.target_amount * Decimal("100")) if wl.target_amount else Decimal("0")
        watchlists.append(
            {
                "name": wl.name,
                "spent": spent,
                "target": wl.target_amount,
                "percent": float(percent),
            }
        )

    spending_plan = {
        "income": month_income,
        "bills": recurring_total,
        "planned": _sum_field(budgets, "amount"),
        "savings": (month_income - month_expense),
        "available": safe_to_spend,
    }

    context = {
        "accounts": accounts,
        "month_expense": month_expense,
        "month_income": month_income,
        "month_saving": month_saving,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "net_worth": net_worth,
        "recurring_total": recurring_total,
        "safe_to_spend": safe_to_spend,
        "burn_rate": burn_rate,
        "top_categories": top_categories,
        "cashflow": json.dumps(cashflow, default=str),
        "weekday_spend": json.dumps(weekday_spend, default=str),
        "goals": goals,
        "debts": debts,
        "investments": investments,
        "budget_status": budget_status,
        "investment_return": investment_return,
        "investment_return_pct": investment_return_pct,
        "alerts": alerts,
        "weekend_ratio": weekend_ratio,
        "latest_snapshot": latest_snapshot,
        "networth_labels": json.dumps(networth_labels),
        "networth_values": json.dumps(networth_values),
        "watchlists": watchlists,
        "spending_plan": spending_plan,
    }
    return render(request, "social/dashboard.html", context)


class UserQuerySetMixin:
    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class AccountList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Account
    template_name = "social/accounts.html"


class AccountCreate(LoginRequiredMixin, CreateView):
    model = Account
    form_class = AccountForm
    template_name = "social/account_form.html"
    success_url = reverse_lazy("accounts")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class AccountUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Account
    form_class = AccountForm
    template_name = "social/account_form.html"
    success_url = reverse_lazy("accounts")


class AccountDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Account
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("accounts")


class CategoryList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Category
    template_name = "social/categories.html"


class CategoryCreate(LoginRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = "social/category_form.html"
    success_url = reverse_lazy("categories")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class CategoryUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = "social/category_form.html"
    success_url = reverse_lazy("categories")


class CategoryDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Category
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("categories")


class TransactionList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Transaction
    template_name = "social/transactions.html"

    def get_queryset(self):
        queryset = super().get_queryset()
        data = self.request.GET
        if data.get("q"):
            queryset = queryset.filter(
                models.Q(description__icontains=data["q"])
                | models.Q(merchant__icontains=data["q"])
            )
        if data.get("type"):
            queryset = queryset.filter(transaction_type=data["type"])
        if data.get("account"):
            queryset = queryset.filter(account_id=data["account"])
        if data.get("category"):
            queryset = queryset.filter(category_id=data["category"])
        if data.get("tag"):
            queryset = queryset.filter(tags__id=data["tag"]).distinct()
        if data.get("date_from"):
            queryset = queryset.filter(date__gte=data["date_from"])
        if data.get("date_to"):
            queryset = queryset.filter(date__lte=data["date_to"])
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["accounts"] = Account.objects.filter(user=self.request.user)
        context["categories"] = Category.objects.filter(user=self.request.user)
        context["tags"] = Tag.objects.filter(user=self.request.user)
        context["filters"] = {
            "q": self.request.GET.get("q", ""),
            "type": self.request.GET.get("type", ""),
            "account": self.request.GET.get("account", ""),
            "category": self.request.GET.get("category", ""),
            "tag": self.request.GET.get("tag", ""),
            "date_from": self.request.GET.get("date_from", ""),
            "date_to": self.request.GET.get("date_to", ""),
        }
        context["income_total"] = _sum(
            self.object_list.filter(transaction_type=Transaction.INCOME)
        )
        context["expense_total"] = _sum(
            self.object_list.filter(transaction_type=Transaction.EXPENSE)
        )
        context["net_total"] = context["income_total"] - context["expense_total"]
        return context


class TransactionCreate(LoginRequiredMixin, CreateView):
    model = Transaction
    form_class = TransactionForm
    template_name = "social/transaction_form.html"
    success_url = reverse_lazy("transactions")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["account"].queryset = Account.objects.filter(user=self.request.user)
        form.fields["category"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["tags"].queryset = Tag.objects.filter(user=self.request.user)
        return form

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["accounts_count"] = Account.objects.filter(user=self.request.user).count()
        context["categories_count"] = Category.objects.filter(user=self.request.user).count()
        return context


class TransactionUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Transaction
    form_class = TransactionForm
    template_name = "social/transaction_form.html"
    success_url = reverse_lazy("transactions")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["account"].queryset = Account.objects.filter(user=self.request.user)
        form.fields["category"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["tags"].queryset = Tag.objects.filter(user=self.request.user)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["accounts_count"] = Account.objects.filter(user=self.request.user).count()
        context["categories_count"] = Category.objects.filter(user=self.request.user).count()
        return context


class TransactionDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Transaction
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("transactions")


class BudgetList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Budget
    template_name = "social/budgets.html"


class BudgetCreate(LoginRequiredMixin, CreateView):
    model = Budget
    form_class = BudgetForm
    template_name = "social/budget_form.html"
    success_url = reverse_lazy("budgets")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["category"].queryset = Category.objects.filter(
            user=self.request.user, category_type=Category.EXPENSE
        )
        return form

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["expense_categories_count"] = Category.objects.filter(
            user=self.request.user, category_type=Category.EXPENSE
        ).count()
        return context


class BudgetUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Budget
    form_class = BudgetForm
    template_name = "social/budget_form.html"
    success_url = reverse_lazy("budgets")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["category"].queryset = Category.objects.filter(
            user=self.request.user, category_type=Category.EXPENSE
        )
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["expense_categories_count"] = Category.objects.filter(
            user=self.request.user, category_type=Category.EXPENSE
        ).count()
        return context


class BudgetDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Budget
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("budgets")


class RecurringList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = RecurringBill
    template_name = "social/recurring_bills.html"


class RecurringCreate(LoginRequiredMixin, CreateView):
    model = RecurringBill
    form_class = RecurringBillForm
    template_name = "social/recurring_bill_form.html"
    success_url = reverse_lazy("recurring")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["category"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["account"].queryset = Account.objects.filter(user=self.request.user)
        return form

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["accounts_count"] = Account.objects.filter(user=self.request.user).count()
        context["categories_count"] = Category.objects.filter(user=self.request.user).count()
        return context


class RecurringUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = RecurringBill
    form_class = RecurringBillForm
    template_name = "social/recurring_bill_form.html"
    success_url = reverse_lazy("recurring")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["category"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["account"].queryset = Account.objects.filter(user=self.request.user)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["accounts_count"] = Account.objects.filter(user=self.request.user).count()
        context["categories_count"] = Category.objects.filter(user=self.request.user).count()
        return context


class RecurringDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = RecurringBill
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("recurring")


class GoalList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Goal
    template_name = "social/goals.html"


class GoalCreate(LoginRequiredMixin, CreateView):
    model = Goal
    form_class = GoalForm
    template_name = "social/goal_form.html"
    success_url = reverse_lazy("goals")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class GoalUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Goal
    form_class = GoalForm
    template_name = "social/goal_form.html"
    success_url = reverse_lazy("goals")


class GoalDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Goal
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("goals")


class DebtList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Debt
    template_name = "social/debts.html"


class DebtCreate(LoginRequiredMixin, CreateView):
    model = Debt
    form_class = DebtForm
    template_name = "social/debt_form.html"
    success_url = reverse_lazy("debts")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class DebtUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Debt
    form_class = DebtForm
    template_name = "social/debt_form.html"
    success_url = reverse_lazy("debts")


class DebtDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Debt
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("debts")


class InvestmentList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Investment
    template_name = "social/investments.html"


class InvestmentCreate(LoginRequiredMixin, CreateView):
    model = Investment
    form_class = InvestmentForm
    template_name = "social/investment_form.html"
    success_url = reverse_lazy("investments")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class InvestmentUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Investment
    form_class = InvestmentForm
    template_name = "social/investment_form.html"
    success_url = reverse_lazy("investments")


class InvestmentDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Investment
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("investments")


class TagList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Tag
    template_name = "social/tags.html"


class TagCreate(LoginRequiredMixin, CreateView):
    model = Tag
    form_class = TagForm
    template_name = "social/tag_form.html"
    success_url = reverse_lazy("tags")

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class TagUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Tag
    form_class = TagForm
    template_name = "social/tag_form.html"
    success_url = reverse_lazy("tags")


class TagDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Tag
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("tags")


class WatchlistList(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Watchlist
    template_name = "social/watchlists.html"


class WatchlistCreate(LoginRequiredMixin, CreateView):
    model = Watchlist
    form_class = WatchlistForm
    template_name = "social/watchlist_form.html"
    success_url = reverse_lazy("watchlists")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["categories"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["tags"].queryset = Tag.objects.filter(user=self.request.user)
        return form

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class WatchlistUpdate(LoginRequiredMixin, UserQuerySetMixin, UpdateView):
    model = Watchlist
    form_class = WatchlistForm
    template_name = "social/watchlist_form.html"
    success_url = reverse_lazy("watchlists")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["categories"].queryset = Category.objects.filter(user=self.request.user)
        form.fields["tags"].queryset = Tag.objects.filter(user=self.request.user)
        return form


class WatchlistDelete(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Watchlist
    template_name = "social/confirm_delete.html"
    success_url = reverse_lazy("watchlists")


@login_required
def snapshot_net_worth(request):
    accounts = Account.objects.filter(user=request.user)
    investments = Investment.objects.filter(user=request.user)
    debts = Debt.objects.filter(user=request.user)
    total_assets = sum([acc.balance for acc in accounts], Decimal("0")) + _sum_field(
        investments, "current_value"
    )
    total_liabilities = _sum_field(debts, "balance")
    NetWorthSnapshot.objects.create(
        user=request.user,
        date=timezone.localdate(),
        total_assets=total_assets,
        total_liabilities=total_liabilities,
    )
    return redirect("dashboard")


@login_required
def ai_insights(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    summary = _finance_summary(request.user)
    prompt = (
        "You are a personal finance coach. Analyze the JSON data and return STRICT JSON only with keys: "
        "summary (string, 1 sentence) and insights (array of 5 objects). "
        "Each insight object must include: title, detail, metric (optional string), impact (low|medium|high). "
        "Keep it friendly, practical, and INR focused."
        f"\n\nDATA:\n{json.dumps(summary)}"
    )
    messages = [
        {"role": "system", "content": "You write crisp, user-friendly finance insights."},
        {"role": "user", "content": prompt},
    ]
    try:
        response = chat_completion(messages, temperature=0.3, max_tokens=400)
        data = parse_json_response(response) or {}
    except LLMError:
        data = {}

    if not data:
        data = {
            "summary": "Your spend is stable but recurring costs are pressuring cashflow.",
            "insights": [
                {
                    "title": "Safe-to-spend is narrowing",
                    "detail": "Recurring bills and variable spend reduce your buffer.",
                    "metric": f"{summary.get('safe_to_spend', 0):.0f} INR",
                    "impact": "high",
                },
                {
                    "title": "Top categories dominate spend",
                    "detail": "Two categories account for the majority of expenses.",
                    "metric": "Top 2 categories",
                    "impact": "medium",
                },
                {
                    "title": "Burn rate trending high",
                    "detail": "Monthly expenses are close to income.",
                    "metric": f"{summary.get('burn_rate', 0):.1f}%",
                    "impact": "high",
                },
                {
                    "title": "Debt interest drag",
                    "detail": "Higher interest accounts slow net worth growth.",
                    "metric": "Debt balances",
                    "impact": "medium",
                },
                {
                    "title": "Investment gap",
                    "detail": "Investment returns can be improved with steady contributions.",
                    "metric": "Monthly SIP",
                    "impact": "low",
                },
            ],
        }
    return JsonResponse(data)


@login_required
def ai_suggest_transaction(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    payload = json.loads(request.body.decode("utf-8"))
    description = payload.get("description", "")
    amount = payload.get("amount", "")
    categories = Category.objects.filter(user=request.user)
    category_list = [
        {"id": c.id, "name": c.name, "type": c.category_type} for c in categories
    ]
    prompt = (
        "Suggest a transaction categorization using the data. "
        "Return JSON only with keys: transaction_type (income|expense|transfer), "
        "category_id (number or null), merchant (string), is_recurring (true/false), reasoning (short)."
        f"\n\nDescription: {description}\nAmount: {amount}\nCategories: {json.dumps(category_list)}"
    )
    messages = [
        {"role": "system", "content": "You are a finance categorization assistant."},
        {"role": "user", "content": prompt},
    ]
    try:
        response = chat_completion(messages, temperature=0.1, max_tokens=200)
        data = parse_json_response(response) or {}
    except LLMError:
        data = {}

    if not data:
        data = {
            "transaction_type": "expense",
            "category_id": None,
            "merchant": description[:40],
            "is_recurring": False,
            "reasoning": "Fallback suggestion. Provide more context for better accuracy.",
        }
    return JsonResponse(data)


@login_required
def ai_assistant(request):
    answer = None
    question = ""
    if request.method == "POST":
        question = request.POST.get("question", "")
        answer = _assistant_answer(request.user, question)
    return render(
        request,
        "social/assistant.html",
        {"answer": answer, "question": question},
    )


@login_required
def ai_assistant_api(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    payload = json.loads(request.body.decode("utf-8"))
    question = payload.get("question", "").strip()
    if not question:
        return JsonResponse({"error": "Please enter a question."}, status=400)
    answer = _assistant_answer(request.user, question)
    return JsonResponse({"answer": answer})


@login_required
def ai_chat(request):
    threads = ChatThread.objects.filter(user=request.user).order_by("-updated_at")
    thread_id = request.GET.get("thread")
    active_thread = None
    messages = []
    if thread_id:
        active_thread = threads.filter(id=thread_id).first()
    if not active_thread:
        active_thread = threads.first()
    if active_thread:
        messages = active_thread.messages.all()
    return render(
        request,
        "social/chat.html",
        {"threads": threads, "active_thread": active_thread, "messages": messages},
    )


@login_required
def ai_chat_send(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    payload = json.loads(request.body.decode("utf-8"))
    question = payload.get("message", "").strip()
    thread_id = payload.get("thread_id")
    if not question:
        return JsonResponse({"error": "Please enter a message."}, status=400)
    thread = None
    if thread_id:
        thread = ChatThread.objects.filter(user=request.user, id=thread_id).first()
    if not thread:
        thread = ChatThread.objects.create(user=request.user, title=question[:50])
    user_msg = ChatMessage.objects.create(thread=thread, role=ChatMessage.USER, content=question)
    answer = _chat_answer(request.user, thread, question)
    ChatMessage.objects.create(thread=thread, role=ChatMessage.ASSISTANT, content=answer)
    if not thread.title:
        thread.title = question[:50]
        thread.save(update_fields=["title"])
    return JsonResponse({"thread_id": thread.id, "answer": answer})


def staff_required(view_func):
    return user_passes_test(lambda user: user.is_staff, login_url="dashboard")(view_func)


@staff_required
def admin_portal(request):
    User = get_user_model()
    user_count = User.objects.count()
    active_users = User.objects.filter(is_active=True).count()
    staff_users = User.objects.filter(is_staff=True).count()

    total_tx = Transaction.objects.count()
    income_total = _sum(Transaction.objects.filter(transaction_type=Transaction.INCOME))
    expense_total = _sum(Transaction.objects.filter(transaction_type=Transaction.EXPENSE))
    net_flow = income_total - expense_total

    recent_users = User.objects.order_by("-date_joined")[:8]
    recent_tx = (
        Transaction.objects.select_related("account", "category", "user")
        .order_by("-date")[:10]
    )

    context = {
        "user_count": user_count,
        "active_users": active_users,
        "staff_users": staff_users,
        "total_tx": total_tx,
        "income_total": income_total,
        "expense_total": expense_total,
        "net_flow": net_flow,
        "recent_users": recent_users,
        "recent_tx": recent_tx,
    }
    return render(request, "social/admin_portal.html", context)


@login_required
def export_transactions(request):
    import csv

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = "attachment; filename=transactions.csv"
    writer = csv.writer(response)
    writer.writerow(
        [
            "date",
            "account",
            "category",
            "type",
            "amount",
            "merchant",
            "description",
            "tags",
        ]
    )
    for txn in (
        Transaction.objects.filter(user=request.user)
        .select_related("account", "category")
        .prefetch_related("tags")
        .order_by("-date")
    ):
        tags = ", ".join([tag.name for tag in txn.tags.all()])
        writer.writerow(
            [
                txn.date,
                txn.account.name,
                txn.category.name if txn.category else "",
                txn.transaction_type,
                txn.amount,
                txn.merchant,
                txn.description,
                tags,
            ]
        )
    return response
