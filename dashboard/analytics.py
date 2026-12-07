from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Sum, F, Q, Count, DecimalField, ExpressionWrapper
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import Order, Product, SalesRecord


REVENUE_EXPR = ExpressionWrapper(
    F('quantity') * F('unit_price'),
    output_field=DecimalField(max_digits=15, decimal_places=2),
)

PROFIT_EXPR = ExpressionWrapper(
    (F('unit_price') - F('unit_cost')) * F('quantity'),
    output_field=DecimalField(max_digits=15, decimal_places=2),
)

DATE_RANGE_OPTIONS = [
    ('all', 'All Time'),
    ('this_month', 'This Month'),
    ('last_month', 'Last Month'),
    ('last_3_months', 'Last 3 Months'),
    ('last_6_months', 'Last 6 Months'),
    ('this_year', 'This Year'),
    ('custom', 'Custom Date Range'),
]

CATEGORY_PALETTE = [
    '#834df9',
    '#a59bfc',
    '#2d2787',
    '#6d5ce7',
    '#c4b5fd',
    '#34d399',
    '#fbbf24',
    '#818cf8',
]


def _format_currency(amount):
    return f"₹{Decimal(amount or 0):,.2f}"


def _month_start(d):
    return date(d.year, d.month, 1)


def _add_months(d, delta):
    month_index = (d.year * 12 + (d.month - 1)) + delta
    year, month_zero = divmod(month_index, 12)
    return date(year, month_zero + 1, 1)


def _month_end(d):
    next_month = _add_months(_month_start(d), 1)
    return next_month - timedelta(days=1)


def resolve_date_range(date_range='all', date_from=None, date_to=None, reference_date=None):
    """Resolve named date filter presets or custom bounds into (key, label, start_date, end_date)."""
    today = reference_date or timezone.localdate()
    valid_keys = {k for k, _ in DATE_RANGE_OPTIONS}
    key = date_range if date_range in valid_keys else 'all'

    parsed_from = parse_date(date_from) if isinstance(date_from, str) else date_from
    parsed_to = parse_date(date_to) if isinstance(date_to, str) else date_to

    if key == 'this_month':
        start = _month_start(today)
        end = today
        label = today.strftime('%B %Y')
    elif key == 'last_month':
        last_m = _add_months(_month_start(today), -1)
        start = last_m
        end = _month_end(last_m)
        label = last_m.strftime('%B %Y')
    elif key == 'last_3_months':
        start = _add_months(_month_start(today), -2)
        end = today
        label = 'Last 3 Months'
    elif key == 'last_6_months':
        start = _add_months(_month_start(today), -5)
        end = today
        label = 'Last 6 Months'
    elif key == 'this_year':
        start = date(today.year, 1, 1)
        end = today
        label = f'{today.year} Year-to-Date'
    elif key == 'custom':
        if parsed_from and parsed_to and parsed_from > parsed_to:
            parsed_from, parsed_to = parsed_to, parsed_from
        start = parsed_from
        end = parsed_to
        if start and end:
            label = f"{start.strftime('%d %b %Y')} – {end.strftime('%d %b %Y')}"
        elif start:
            label = f"From {start.strftime('%d %b %Y')}"
        elif end:
            label = f"Up to {end.strftime('%d %b %Y')}"
        else:
            key = 'all'
            label = 'All Time'
    else:
        key = 'all'
        start = None
        end = None
        label = 'All Time'

    return key, label, start, end


def compute_business_analytics(user, date_range='all', date_from=None, date_to=None):
    """
    Compute real KPIs, continuous monthly series, product/category/inventory/order
    breakdowns, and data-driven business observations strictly for the given user.
    """
    range_key, range_label, start_date, end_date = resolve_date_range(
        date_range=date_range,
        date_from=date_from,
        date_to=date_to,
    )

    sales = SalesRecord.objects.filter(owner=user).select_related('product', 'order_item__order').order_by('-sale_date', '-id')
    orders = Order.objects.filter(owner=user)
    products = Product.objects.filter(owner=user).select_related('supplier')

    if start_date:
        sales = sales.filter(sale_date__gte=start_date)
        orders = orders.filter(order_date__gte=start_date)
    if end_date:
        sales = sales.filter(sale_date__lte=end_date)
        orders = orders.filter(order_date__lte=end_date)

    totals = sales.aggregate(
        total_revenue=Sum(REVENUE_EXPR),
        total_profit=Sum(PROFIT_EXPR),
        total_units=Sum('quantity'),
    )
    total_revenue = totals['total_revenue'] or Decimal('0.00')
    total_profit = totals['total_profit'] or Decimal('0.00')
    total_units = totals['total_units'] or 0
    total_sales_transactions = sales.count()
    profit_margin_pct = (
        round(float((total_profit / total_revenue) * 100), 1)
        if total_revenue > 0 else 0.0
    )

    order_totals = orders.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status=Order.STATUS_PENDING)),
        processing=Count('id', filter=Q(status=Order.STATUS_PROCESSING)),
        completed=Count('id', filter=Q(status=Order.STATUS_COMPLETED)),
        cancelled=Count('id', filter=Q(status=Order.STATUS_CANCELLED)),
        total_value=Sum('total_amount'),
        pending_value=Sum('total_amount', filter=Q(status=Order.STATUS_PENDING)),
        processing_value=Sum('total_amount', filter=Q(status=Order.STATUS_PROCESSING)),
        completed_value=Sum('total_amount', filter=Q(status=Order.STATUS_COMPLETED)),
        cancelled_value=Sum('total_amount', filter=Q(status=Order.STATUS_CANCELLED)),
    )
    total_orders = order_totals['total'] or 0
    pending_orders_count = order_totals['pending'] or 0
    processing_orders_count = order_totals['processing'] or 0
    completed_orders_count = order_totals['completed'] or 0
    cancelled_orders_count = order_totals['cancelled'] or 0

    total_order_value = order_totals['total_value'] or Decimal('0.00')
    pending_order_value = order_totals['pending_value'] or Decimal('0.00')
    processing_order_value = order_totals['processing_value'] or Decimal('0.00')
    completed_order_value = order_totals['completed_value'] or Decimal('0.00')
    cancelled_order_value = order_totals['cancelled_value'] or Decimal('0.00')

    order_status_distribution = [
        {
            'status': label,
            'key': status.lower(),
            'count': order_totals[status.lower()] or 0,
            'value': order_totals[f'{status.lower()}_value'] or Decimal('0.00'),
        }
        for status, label in Order.STATUS_CHOICES
    ]
    total_products = products.count()

    avg_sale_value = (
        total_revenue / total_sales_transactions
        if total_sales_transactions > 0 else Decimal('0.00')
    )
    avg_customer_order_value = (
        total_order_value / total_orders
        if total_orders > 0 else Decimal('0.00')
    )

    # Monthly series from actual SalesRecord dates, gap-filled across calendar months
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

    monthly_lookup = {}
    for row in monthly_qs:
        m = row['month']
        if m is None:
            continue
        m_date = m.date() if hasattr(m, 'date') else m
        m_key = _month_start(m_date)
        monthly_lookup[m_key] = {
            'revenue': row['revenue'] or Decimal('0.00'),
            'profit': row['profit'] or Decimal('0.00'),
            'units': row['units'] or 0,
            'transactions': row['transactions'] or 0,
        }

    monthly_data = []
    if monthly_lookup or (range_key != 'all' and start_date and end_date and total_sales_transactions > 0):
        if range_key == 'all' or not (start_date and end_date):
            first_month = min(monthly_lookup.keys())
            last_month = max(monthly_lookup.keys())
        else:
            first_month = _month_start(start_date)
            last_month = _month_start(end_date)
            # Safety guard against extreme multi-decade custom ranges
            if (last_month.year - first_month.year) * 12 + (last_month.month - first_month.month) > 60:
                first_month = min(monthly_lookup.keys()) if monthly_lookup else _add_months(last_month, -11)
                last_month = max(monthly_lookup.keys()) if monthly_lookup else last_month

        cursor = first_month
        while cursor <= last_month:
            stats = monthly_lookup.get(cursor, {
                'revenue': Decimal('0.00'),
                'profit': Decimal('0.00'),
                'units': 0,
                'transactions': 0,
            })
            monthly_data.append({
                'month': cursor,
                'label': cursor.strftime('%b %Y'),
                'short_label': cursor.strftime('%b'),
                'full_label': cursor.strftime('%B %Y'),
                'revenue': stats['revenue'],
                'profit': stats['profit'],
                'units': stats['units'],
                'transactions': stats['transactions'],
            })
            cursor = _add_months(cursor, 1)

    max_monthly_revenue = max((m['revenue'] for m in monthly_data), default=Decimal('0.00'))
    max_monthly_profit = max((abs(m['profit']) for m in monthly_data), default=Decimal('0.00'))
    max_monthly_units = max((m['units'] for m in monthly_data), default=0)

    for idx, m in enumerate(monthly_data):
        m['revenue_pct'] = (
            max(4, round((m['revenue'] / max_monthly_revenue) * 100))
            if max_monthly_revenue > 0 and m['revenue'] > 0 else 0
        )
        m['profit_pct'] = (
            max(4, round((abs(m['profit']) / max_monthly_profit) * 100))
            if max_monthly_profit > 0 and m['profit'] != 0 else 0
        )
        m['is_loss'] = m['profit'] < 0
        m['units_pct'] = (
            max(4, round((m['units'] / max_monthly_units) * 100))
            if max_monthly_units > 0 and m['units'] > 0 else 0
        )
        m['units_share'] = (
            round((m['units'] / total_units) * 100, 1)
            if total_units > 0 else 0.0
        )
        if idx > 0:
            prev_rev = monthly_data[idx - 1]['revenue']
            if prev_rev > 0:
                m['mom_pct'] = round(float(((m['revenue'] - prev_rev) / prev_rev) * 100), 1)
            else:
                m['mom_pct'] = None
        else:
            m['mom_pct'] = None

    avg_monthly_revenue = (
        total_revenue / len(monthly_data)
        if monthly_data else Decimal('0.00')
    )
    avg_units_per_month = (
        round(total_units / len(monthly_data), 1)
        if monthly_data else 0.0
    )
    best_units_month = (
        max(monthly_data, key=lambda m: (m['units'], m['revenue']))
        if monthly_data else None
    )

    # Product performance from SalesRecord
    product_perf_rows = (
        sales.annotate(product_label=Coalesce('product__product_name', 'product_name'))
        .values('product_id', 'product_label')
        .annotate(
            units=Sum('quantity'),
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
        )
        .order_by('-revenue', '-units')
    )
    product_perf = []
    max_product_rev = Decimal('0.00')
    for row in product_perf_rows:
        row['product_name'] = row.pop('product_label')
        rev = row['revenue'] or Decimal('0.00')
        prof = row['profit'] or Decimal('0.00')
        if rev > max_product_rev:
            max_product_rev = rev
        row['margin_pct'] = round(float((prof / rev) * 100), 1) if rev > 0 else 0.0
        row['share'] = round(float((rev / total_revenue) * 100), 1) if total_revenue > 0 else 0.0
        product_perf.append(row)

    for row in product_perf:
        row['bar_pct'] = (
            max(8, round(float((row['revenue'] / max_product_rev) * 100)))
            if max_product_rev > 0 and row['revenue'] > 0 else 0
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
    category_performance_rows = (
        sales.annotate(category_label=Coalesce('product__category', 'category'))
        .values('category_label')
        .annotate(
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
            units=Sum('quantity'),
        )
        .order_by('-revenue')
    )
    category_performance = []
    for idx, row in enumerate(category_performance_rows):
        row['category'] = row.pop('category_label')
        rev = row['revenue'] or Decimal('0.00')
        prof = row['profit'] or Decimal('0.00')
        row['share'] = (
            round(float((rev / total_revenue) * 100), 1)
            if total_revenue > 0 else 0.0
        )
        row['margin_pct'] = (
            round(float((prof / rev) * 100), 1)
            if rev > 0 else 0.0
        )
        row['color'] = CATEGORY_PALETTE[idx % len(CATEGORY_PALETTE)]
        category_performance.append(row)

    highest_revenue_category = category_performance[0] if category_performance else None

    # Daily sales trend (recent active sales days, sorted chronologically)
    daily_rows = list(
        sales.values('sale_date')
        .annotate(
            revenue=Sum(REVENUE_EXPR),
            profit=Sum(PROFIT_EXPR),
            units=Sum('quantity'),
            transactions=Count('id'),
        )
        .order_by('-sale_date')[:14]
    )
    daily_rows.reverse()
    max_daily_rev = max((d['revenue'] or Decimal('0.00') for d in daily_rows), default=Decimal('0.00'))
    daily_sales_trend = []
    for d in daily_rows:
        rev = d['revenue'] or Decimal('0.00')
        daily_sales_trend.append({
            'sale_date': d['sale_date'],
            'label': d['sale_date'].strftime('%d %b'),
            'full_label': d['sale_date'].strftime('%d %b %Y'),
            'revenue': rev,
            'profit': d['profit'] or Decimal('0.00'),
            'units': d['units'] or 0,
            'transactions': d['transactions'] or 0,
            'pct': max(6, round(float((rev / max_daily_rev) * 100))) if max_daily_rev > 0 and rev > 0 else 0,
        })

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
    total_stock_units = products.aggregate(total=Sum('stock_quantity'))['total'] or 0
    out_of_stock_list = list(products.filter(stock_quantity=0).order_by('product_name'))
    low_stock_list = list(
        products.filter(
            stock_quantity__gte=1,
            stock_quantity__lte=Product.LOW_STOCK_THRESHOLD,
        ).order_by('stock_quantity', 'product_name')
    )
    restock_products_list = list(
        products.filter(stock_quantity__lte=Product.LOW_STOCK_THRESHOLD).order_by('stock_quantity', 'product_name')
    )
    out_of_stock_count = len(out_of_stock_list)
    low_stock_count = len(low_stock_list)
    in_stock_count = products.filter(stock_quantity__gt=Product.LOW_STOCK_THRESHOLD).count()

    # Slow-moving products from catalogue (0 or lowest units sold in selected sales scope)
    sold_units_by_pid = {
        row['product_id']: row['units']
        for row in product_perf
        if row.get('product_id')
    }
    slow_moving_products = []
    for p in products:
        u_sold = sold_units_by_pid.get(p.id, 0)
        if u_sold <= 2:
            slow_moving_products.append({
                'product': p,
                'units_sold': u_sold,
                'stock_quantity': p.stock_quantity,
            })
    slow_moving_products.sort(key=lambda item: (item['units_sold'], -item['stock_quantity']))

    # Dynamic recommendations & structured business observations
    recommendations = []

    if total_sales_transactions == 0:
        recommendations.append({
            'title': 'Start Recording Sales',
            'metric': '0 sales in period',
            'text': 'No sales records found for this selection. Add sales records or complete customer orders to unlock revenue trends, top products, and profit insights.',
            'action': 'Add a sales record or adjust the date filter above.',
            'tone': 'info',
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
                    metric_badge = f"+{pct}% MoM"
                    action_text = f"Keep momentum in {curr['label']} by ensuring stock availability on top sellers."
                    tone = 'positive'
                elif pct < 0:
                    trend_text = (
                        f"Your revenue decreased by {abs(pct)}% in {curr['label']} "
                        f"({_format_currency(curr['revenue'])}) compared with {prev['label']} "
                        f"({_format_currency(prev['revenue'])})."
                    )
                    metric_badge = f"-{abs(pct)}% MoM"
                    action_text = "Review slower products and follow up on pending customer orders."
                    tone = 'negative'
                else:
                    trend_text = (
                        f"Revenue remained steady in {curr['label']} at "
                        f"{_format_currency(curr['revenue'])} compared with {prev['label']}."
                    )
                    metric_badge = "0.0% MoM"
                    action_text = "Explore upselling complementary categories to lift average order value."
                    tone = 'info'
            else:
                trend_text = (
                    f"{curr['label']} generated {_format_currency(curr['revenue'])} "
                    f"across {curr['units']} unit(s) sold following {_format_currency(prev['revenue'])} in {prev['label']}."
                )
                metric_badge = _format_currency(curr['revenue'])
                action_text = "Continue recording sales consistently across calendar months."
                tone = 'positive' if curr['revenue'] > 0 else 'info'
            recommendations.append({
                'title': 'Monthly Revenue Movement',
                'metric': metric_badge,
                'text': trend_text,
                'action': action_text,
                'tone': tone,
                'icon': '📈',
            })
        else:
            only_month = monthly_data[0]
            recommendations.append({
                'title': 'Monthly Data Building',
                'metric': only_month['label'],
                'text': (
                    f"You have sales recorded for {only_month['label']} "
                    f"({_format_currency(only_month['revenue'])}). Record sales across at least two months to compare growth."
                ),
                'action': 'Keep tracking monthly sales to unlock month-over-month comparisons.',
                'tone': 'info',
                'icon': '📈',
            })

        if best_selling_product:
            recommendations.append({
                'title': 'Best-Performing Product',
                'metric': f"{best_selling_product['units']} units ({best_selling_product['share']}%)",
                'text': (
                    f"Your best-selling product is {best_selling_product['product_name']} "
                    f"with {best_selling_product['units']} units sold and "
                    f"{_format_currency(best_selling_product['revenue'])} in revenue."
                ),
                'action': 'Keep this hero item well-stocked and feature it in bundles.',
                'tone': 'positive',
                'icon': '🏆',
            })

        if most_profitable_product:
            recommendations.append({
                'title': 'Top Profit Contributor',
                'metric': f"{_format_currency(most_profitable_product['profit'])} profit",
                'text': (
                    f"{most_profitable_product['product_name']} generated the highest total profit at "
                    f"{_format_currency(most_profitable_product['profit'])} ({most_profitable_product['margin_pct']}% margin)."
                ),
                'action': 'Prioritise marketing and repeat orders for high-margin products.',
                'tone': 'positive',
                'icon': '💎',
            })

        if highest_revenue_category:
            recommendations.append({
                'title': 'Leading Category',
                'metric': f"{highest_revenue_category['share']}% share",
                'text': (
                    f"{highest_revenue_category['category']} is your highest-revenue category, "
                    f"contributing {highest_revenue_category['share']}% "
                    f"({_format_currency(highest_revenue_category['revenue'])}) of total revenue."
                ),
                'action': 'Expand variety or complementary accessories in this category.',
                'tone': 'info',
                'icon': '🗂️',
            })

        if least_selling_product:
            recommendations.append({
                'title': 'Slowest-Moving Product',
                'metric': f"{least_selling_product['units']} units sold",
                'text': (
                    f"{least_selling_product['product_name']} has the lowest sales volume "
                    f"({least_selling_product['units']} units). Consider promotions or bundling."
                ),
                'action': 'Test seasonal discounts or pair it with a top-performing product.',
                'tone': 'warning',
                'icon': '🔎',
            })

    if out_of_stock_count > 0 or low_stock_count > 0:
        recommendations.append({
            'title': 'Inventory Attention Needed',
            'metric': f"{out_of_stock_count} out · {low_stock_count} low",
            'text': (
                f"You currently have {out_of_stock_count} out-of-stock product(s) and "
                f"{low_stock_count} low-stock product(s) in your catalogue."
            ),
            'action': 'Contact your suppliers to restock depleted items before losing orders.',
            'tone': 'warning',
            'icon': '📦',
        })

    if pending_orders_count > 0 or processing_orders_count > 0:
        recommendations.append({
            'title': 'Pending Customer Orders',
            'metric': f"{pending_orders_count + processing_orders_count} open ({_format_currency(pending_order_value + processing_order_value)})",
            'text': (
                f"You have {pending_orders_count} pending and {processing_orders_count} processing order(s) "
                f"worth {_format_currency(pending_order_value + processing_order_value)} awaiting completion."
            ),
            'action': 'Fulfil open orders and mark them Completed to recognise their revenue.',
            'tone': 'info',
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
        'date_range': range_key,
        'date_range_label': range_label,
        'date_range_options': DATE_RANGE_OPTIONS,
        'filter_date_from': start_date.isoformat() if start_date else '',
        'filter_date_to': end_date.isoformat() if end_date else '',
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'profit_margin_pct': profit_margin_pct,
        'total_units': total_units,
        'total_sales_transactions': total_sales_transactions,
        'total_orders': total_orders,
        'pending_orders': pending_orders_count,
        'processing_orders': processing_orders_count,
        'completed_orders': completed_orders_count,
        'cancelled_orders': cancelled_orders_count,
        'total_order_value': total_order_value,
        'pending_order_value': pending_order_value,
        'processing_order_value': processing_order_value,
        'completed_order_value': completed_order_value,
        'cancelled_order_value': cancelled_order_value,
        'order_status_distribution': order_status_distribution,
        'total_products': total_products,
        'total_stock_units': total_stock_units,
        'in_stock_products': in_stock_count,
        'low_stock_products': low_stock_count,
        'out_of_stock_products': out_of_stock_count,
        'low_stock_list': low_stock_list,
        'out_of_stock_list': out_of_stock_list,
        'restock_products_list': restock_products_list,
        'slow_moving_products': slow_moving_products[:6],
        'avg_order_value': avg_sale_value,
        'avg_customer_order_value': avg_customer_order_value,
        'avg_monthly_revenue': avg_monthly_revenue,
        'avg_units_per_month': avg_units_per_month,
        'best_units_month': best_units_month,
        'monthly_data': monthly_data,
        'daily_sales_trend': daily_sales_trend,
        'product_rankings': product_perf,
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
