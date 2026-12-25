FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 BIND=0.0.0.0
COPY server.py rules.py copybook.py ACTIONS-NURSE-LICENSE ./
COPY public/ public/
COPY tests/ tests/
COPY checks/offline.py checks/offline.py
CMD ["python","server.py"]
