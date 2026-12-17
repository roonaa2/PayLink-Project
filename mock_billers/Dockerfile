FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "httpx>=0.27,<1" "pydantic>=2.8,<3"

COPY ./mock_billers ./mock_billers

EXPOSE 9000

CMD ["uvicorn", "mock_billers.app:app", "--host", "0.0.0.0", "--port", "9000"]
