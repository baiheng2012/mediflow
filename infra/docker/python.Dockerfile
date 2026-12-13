FROM python:3.12-slim
ARG SERVICE
WORKDIR /app
# librdkafka/psycopg2 都有预编译包，不需要编译工具链
COPY services/${SERVICE}/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/${SERVICE}/ .
RUN useradd -r -u 1001 app && chown -R app /app
USER app