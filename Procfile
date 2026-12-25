web: cd backend && python manage.py migrate && python manage.py create_initial_data && gunicorn placement_arena.wsgi:application --workers 2 --threads 4 --worker-class gthread --timeout 60
