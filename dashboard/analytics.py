from decimal import Decimal
from django.db.models import Sum, F, Count, DecimalField, ExpressionWrapper
from django.db.models.functions import TruncMonth

from .models import Order, Product, SalesRecord


REVENUE_EXPR = ExpressionWrapper(
    F('quantity') * F('unit_price'),
    output_field=DecimalField(max_digits=15, decimal_places=2),
)

PROFIT_EXPR = ExpressionWrapper(
    (F('unit_price') - F('unit_cost')) * F('quantity'),
    output_field=DecimalField(max_digits=15, decimal_places=2),
)


def _format_currency(amount):
    return f"₹{Decimal(amount or 0):,.2f}"


def compute_business_analytics(user):
    """
    Compute real KPIs, monthly series, product/category breakdowns, and
    data-driven business insights strictly for the given user.
    """
    sales = SalesRecord.objects.filter(owner=user).order_by('-sale_date', '-id')
    products = Product.objects.filter(owner=user)
    orders = Order.objects.filter(owner=user)

    totals = sales.aggregate(
        total_revenue=Sum(REVENUE_EXPR),
        total_profit=Sum(PROFIT_EXPR),
        total_units=Sum('quantity'),
    )
    total_revenue = totals['total_revenue'] or Decimal('0.00')
    total_profit = totals['total_profit'] or Decimal('0.00')
    total_units = totals['total_units'] or 0
    total_sales_transactions = sales.count()

    total_orders = orders.count()
    total_products = products.count()

    avg_sale_value = (
        total_revenue / total_sales_transactions
        if total_sales_transactions > 0 else Decimal('0.00')
    )
    avg_customer_order_value = Decimal('0.00')
    if total_orders > 0:
        order_total_sum = orders.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        avg_customer_order_value = order_total_sum / total_orders

    # Monthly series from actual SalesRecord dates
    monthly_qs = (
        sales.annotate(month=TruncMonth('sale_date'))
        .values('month')
        .annotate(
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
            units=Sum('quantity'),
            transactions=Count('id'),
        )
        .order_by('month')
    )

    monthly_data = []
    for row in monthly_qs:
        if row['month'] is None:
            continue
        monthly_data.append({
            'month': row['month'],
            'label': row['month'].strftime('%b %Y'),
            'revenue': row['revenue'] or Decimal('0.00'),
            'profit': row['profit'] or Decimal('0.00'),
            'units': row['units'] or 0,
            'transactions': row['transactions'] or 0,
        })

    max_monthly_revenue = max((m['revenue'] for m in monthly_data), default=Decimal('0.00'))
    max_monthly_profit = max((abs(m['profit']) for m in monthly_data), default=Decimal('0.00'))
    max_monthly_units = max((m['units'] for m in monthly_data), default=0)

    for m in monthly_data:
        m['revenue_pct'] = (
            max(6, round((m['revenue'] / max_monthly_revenue) * 100))
            if max_monthly_revenue > 0 and m['revenue'] > 0 else 0
        )
        m['profit_pct'] = (
            max(6, round((abs(m['profit']) / max_monthly_profit) * 100))
            if max_monthly_profit > 0 and m['profit'] != 0 else 0
        )
        m['is_loss'] = m['profit'] < 0
        m['units_pct'] = (
            max(6, round((m['units'] / max_monthly_units) * 100))
            if max_monthly_units > 0 and m['units'] > 0 else 0
        )

    # Product performance from SalesRecord
    product_perf = list(
        sales.values('product_name')
        .annotate(
            units=Sum('quantity'),
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
        )
        .order_by('-revenue', '-units')
    )
    top_products = product_perf[:5]

    best_selling_product = (
        max(product_perf, key=lambda p: (p['units'], p['revenue']))
        if product_perf else None
    )
    least_selling_product = (
        min(product_perf, key=lambda p: (p['units'], p['revenue']))
        if len(product_perf) >= 2 else None
    )
    most_profitable_product = (
        max(product_perf, key=lambda p: p['profit'])
        if product_perf else None
    )
    best_seller_name = best_selling_product['product_name'] if best_selling_product else '—'

    # Category performance
    category_performance = list(
        sales.values('category')
        .annotate(
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
            units=Sum('quantity'),
        )
        .order_by('-revenue')
    )
    for cat in category_performance:
        cat['share'] = (
            round(float((cat['revenue'] / total_revenue) * 100), 1)
            if total_revenue > 0 else 0
        )

    highest_revenue_category = category_performance[0] if category_performance else None

    # Highest sales day
    highest_sales_day = (
        sales.values('sale_date')
        .annotate(
            revenue=Sum(REVENUE_EXPR),
            units=Sum('quantity'),
            transactions=Count('id'),
        )
        .order_by('-revenue', '-sale_date')
        .first()
    )

    # Revenue extremes and month-over-month comparison
    highest_revenue_month = (
        max(monthly_data, key=lambda m: m['revenue']) if monthly_data else None
    )
    lowest_revenue_month = (
        min(monthly_data, key=lambda m: m['revenue']) if len(monthly_data) >= 2 else None
    )

    revenue_growth_pct = None
    monthly_comparison = None
    if len(monthly_data) >= 2:
        prev_month = monthly_data[-2]
        curr_month = monthly_data[-1]
        rev_delta = curr_month['revenue'] - prev_month['revenue']
        units_delta = curr_month['units'] - prev_month['units']
        if prev_month['revenue'] > 0:
            revenue_growth_pct = round(
                float((rev_delta / prev_month['revenue']) * 100), 1
            )
        monthly_comparison = {
            'previous': prev_month,
            'current': curr_month,
            'revenue_delta': rev_delta,
            'units_delta': units_delta,
            'growth_pct': revenue_growth_pct,
        }

    # Inventory & Order operational signals
    out_of_stock_count = products.filter(stock_quantity=0).count()
    low_stock_count = products.filter(
        stock_quantity__gte=1,
        stock_quantity__lte=Product.LOW_STOCK_THRESHOLD,
    ).count()
    pending_orders_count = orders.filter(status=Order.STATUS_PENDING).count()

    # Dynamic recommendations & concise dashboard insight strings
    recommendations = []

    if total_sales_transactions == 0:
        recommendations.append({
            'title': 'Start Recording Sales',
            'text': 'No sales records found yet. Add sales records to unlock revenue trends, top products, and profit insights.',
            'icon': '📝',
        })
    else:
        if monthly_comparison is not None:
            curr = monthly_comparison['current']
            prev = monthly_comparison['previous']
            if monthly_comparison['growth_pct'] is not None:
                pct = monthly_comparison['growth_pct']
                if pct > 0:
                    trend_text = (
                        f"Your revenue increased by {pct}% in {curr['label']} "
                        f"({_format_currency(curr['revenue'])}) compared with {prev['label']} "
                        f"({_format_currency(prev['revenue'])})."
                    )
                elif pct < 0:
                    trend_text = (
                        f"Your revenue decreased by {abs(pct)}% in {curr['label']} "
                        f"({_format_currency(curr['revenue'])}) compared with {prev['label']} "
                        f"({_format_currency(prev['revenue'])})."
                    )
                else:
                    trend_text = (
                        f"Revenue remained steady in {curr['label']} at "
                        f"{_format_currency(curr['revenue'])} compared with {prev['label']}."
                    )
            else:
                trend_text = (
                    f"{curr['label']} generated {_format_currency(curr['revenue'])} "
                    f"across {curr['units']} unit(s) sold."
                )
            recommendations.append({
                'title': 'Monthly Revenue Movement',
                'text': trend_text,
                'icon': '📈',
            })
        else:
            only_month = monthly_data[0]
            recommendations.append({
                'title': 'Monthly Data Building',
                'text': (
                    f"You have sales recorded for {only_month['label']} "
                    f"({_format_currency(only_month['revenue'])}). Record sales across at least two months to compare growth."
                ),
                'icon': '📈',
            })

        if best_selling_product:
            recommendations.append({
                'title': 'Best-Performing Product',
                'text': (
                    f"Your best-selling product is {best_selling_product['product_name']} "
                    f"with {best_selling_product['units']} units sold and "
                    f"{_format_currency(best_selling_product['revenue'])} in revenue."
                ),
                'icon': '🏆',
            })

        if most_profitable_product:
            recommendations.append({
                'title': 'Top Profit Contributor',
                'text': (
                    f"{most_profitable_product['product_name']} generated the highest total profit at "
                    f"{_format_currency(most_profitable_product['profit'])}."
                ),
                'icon': '💎',
            })

        if highest_revenue_category:
            recommendations.append({
                'title': 'Leading Category',
                'text': (
                    f"{highest_revenue_category['category']} is your highest-revenue category, "
                    f"contributing {highest_revenue_category['share']}% "
                    f"({_format_currency(highest_revenue_category['revenue'])}) of total revenue."
                ),
                'icon': '🗂️',
            })

        if least_selling_product:
            recommendations.append({
                'title': 'Slowest-Moving Product',
                'text': (
                    f"{least_selling_product['product_name']} has the lowest sales volume "
                    f"({least_selling_product['units']} units). Consider promotions or bundling."
                ),
                'icon': '🔎',
            })

    if out_of_stock_count > 0 or low_stock_count > 0:
        recommendations.append({
            'title': 'Inventory Attention Needed',
            'text': (
                f"You currently have {out_of_stock_count} out-of-stock product(s) and "
                f"{low_stock_count} low-stock product(s) in your catalogue."
            ),
            'icon': '📦',
        })

    if pending_orders_count > 0:
        recommendations.append({
            'title': 'Pending Customer Orders',
            'text': f"You have {pending_orders_count} pending order(s) awaiting processing.",
            'icon': '🧾',
        })

    # Concise 4-card overview summaries (real data or clear insufficient-data message)
    if total_sales_transactions == 0:
        insight_revenue = "No sales records yet. Record a sale to see your revenue summary."
        insight_best_product = "No product sales recorded yet."
        insight_change = "Add sales across multiple months to track month-over-month changes."
        insight_pattern = "Category and peak-day patterns will appear once sales are recorded."
    else:
        if highest_revenue_month:
            insight_revenue = (
                f"Highest revenue month: {highest_revenue_month['label']} "
                f"with {_format_currency(highest_revenue_month['revenue'])}."
            )
        else:
            insight_revenue = f"Total revenue recorded: {_format_currency(total_revenue)}."

        if best_selling_product:
            insight_best_product = (
                f"{best_selling_product['product_name']} leads with "
                f"{best_selling_product['units']} units sold ({_format_currency(best_selling_product['revenue'])})."
            )
        else:
            insight_best_product = "No product sales recorded yet."

        if monthly_comparison is not None:
            insight_change = recommendations[0]['text']
        else:
            insight_change = "Insufficient monthly history: record sales in another month to compare growth."

        if highest_revenue_category and highest_sales_day:
            insight_pattern = (
                f"{highest_revenue_category['category']} drives {highest_revenue_category['share']}% of revenue; "
                f"peak day was {highest_sales_day['sale_date'].strftime('%d %b %Y')} "
                f"({_format_currency(highest_sales_day['revenue'])})."
            )
        elif highest_revenue_category:
            insight_pattern = (
                f"{highest_revenue_category['category']} is your top category "
                f"({highest_revenue_category['share']}% of revenue)."
            )
        else:
            insight_pattern = "Insufficient pattern data."

    return {
        'sales': sales,
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'total_units': total_units,
        'total_sales_transactions': total_sales_transactions,
        'total_orders': total_orders,
        'total_products': total_products,
        'avg_order_value': avg_sale_value,
        'avg_customer_order_value': avg_customer_order_value,
        'monthly_data': monthly_data,
        'top_products': top_products,
        'best_seller': best_seller_name,
        'best_selling_product': best_selling_product,
        'least_selling_product': least_selling_product,
        'most_profitable_product': most_profitable_product,
        'category_performance': category_performance,
        'highest_revenue_category': highest_revenue_category,
        'highest_sales_day': highest_sales_day,
        'highest_revenue_month': highest_revenue_month,
        'lowest_revenue_month': lowest_revenue_month,
        'revenue_growth_pct': revenue_growth_pct,
        'monthly_comparison': monthly_comparison,
        'recommendations': recommendations,
        'insight_revenue': insight_revenue,
        'insight_best_product': insight_best_product,
        'insight_change': insight_change,
        'insight_pattern': insight_pattern,
    }
