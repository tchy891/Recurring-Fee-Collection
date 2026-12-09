"""The app as a WSGI application, for a host that runs it for us.

Nothing of its own: the application is the one in web.py, which is the same
object `python web.py` serves on a laptop. Hosts look for a file of this name,
and for an application called `app` inside it.

    gunicorn wsgi:app          a server of our own - Render, Railway, Docker
    vercel                     a serverless host, which imports it per request

Run it directly and it serves locally, exactly as web.py does.
"""
from web import app, main          # noqa: F401  (app is what a host imports)

if __name__ == "__main__":
    main()
