from django.contrib import admin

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

admin.site.register(Profile)
admin.site.register(Account)
admin.site.register(Category)
admin.site.register(Transaction)
admin.site.register(Tag)
admin.site.register(Budget)
admin.site.register(RecurringBill)
admin.site.register(Goal)
admin.site.register(Debt)
admin.site.register(Investment)
admin.site.register(NetWorthSnapshot)
admin.site.register(Watchlist)
admin.site.register(ChatThread)
admin.site.register(ChatMessage)
