FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .

# Accounts, preferences and the signing key are written here, so a container
# with a volume mounted on it keeps them between restarts.
ENV RFC_STATE_DIR=/var/lib/rfc
RUN mkdir -p /var/lib/rfc

# Hosts supply the port; the server must bind to it and to all interfaces.
ENV PORT=8780
EXPOSE 8780

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s   CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8780')+'/login.html')"

# One worker, several threads: a signed-in browser's working state lives in
# the process, so every request has to reach the same one.
CMD gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120
