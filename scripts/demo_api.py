"""Loopback-only development wrapper: permit this test app's exact web origins."""
from app.main import create_app
from fastapi.middleware.cors import CORSMiddleware
app=create_app()
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:18081','http://127.0.0.1:18081'],allow_methods=['GET','POST'],allow_headers=['Content-Type','Authorization','X-Safehome-Session','Idempotency-Key'])
