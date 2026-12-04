from django.contrib import admin
from .models import SalesRecord, BusinessProfile, Product, Supplier, Order, OrderItem

admin.site.register(SalesRecord)
admin.site.register(BusinessProfile)
admin.site.register(Product)
admin.site.register(Supplier)
admin.site.register(Order)
admin.site.register(OrderItem)
