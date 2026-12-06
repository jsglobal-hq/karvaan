# Karvaan in a container: standard library only, nothing to install.
#   docker build -t karvaan .
#   docker run -p 8000:8000 -e KARVAAN_DEMO=1 karvaan                # try it with sample data (demo / demo1234)
#   docker run -p 8000:8000 -v karvaan-data:/app/data karvaan        # your own books; the admin password is printed once
FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
VOLUME ["/app/data"]
CMD ["sh", "tools/docker_start.sh"]
