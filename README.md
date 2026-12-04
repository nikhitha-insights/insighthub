# InsightHub – Business Analytics Platform

InsightHub is a Django-based full-stack web application designed to manage and analyse sales records. It provides a centralized platform for storing sales information and viewing business-related insights.

## Features

- **Sales Record Management:** Create, view, update and delete sales records.
- **Sales Analytics:** View sales-related information through an analytics dashboard.
- **Database Management:** Store and manage records using Django ORM.
- **Pagination:** Display sales records across multiple pages.
- **Calculated Metrics:** Calculate total sales and profit using sales data.
- **Authentication:** Restrict access to protected application features.

## Technologies Used

- Python
- Django
- HTML
- CSS
- SQLite
- Django ORM
- Git and GitHub

## Project Structure

```text
insighthub/
│
├── dashboard/
│   ├── migrations/
│   ├── models.py
│   ├── forms.py
│   ├── views.py
│   └── tests.py
│
├── insighthub/
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── manage.py
├── requirements.txt
└── README.md
```

## Installation

1. Clone the repository.
2. Create and activate a Python virtual environment.
3. Install the required dependencies:

```bash
pip install -r requirements.txt
```

4. Apply database migrations:

```bash
python manage.py migrate
```

5. Start the development server:

```bash
python manage.py runserver
```

6. Open the local application in your browser at `http://127.0.0.1:8000/`.

## Version Control

The project uses Git for version control.

- `main`: Stable application version.
- `development`: Branch for new features, improvements and testing.

Completed changes are committed in the development branch and merged into the main branch.