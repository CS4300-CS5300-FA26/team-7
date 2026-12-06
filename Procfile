web: gunicorn crateproject.wsgi 
release: python manage.py migrate && python manage.py collectstatic --noinput
