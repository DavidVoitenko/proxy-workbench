FROM python:3.12-slim
COPY panel.py /opt/proxy_workbench/panel.py
HEALTHCHECK --interval=30s --timeout=20s --start-period=15s --retries=3 CMD ["python3", "-I", "-B", "/opt/proxy_workbench/panel.py", "--healthcheck"]
CMD ["python3", "-I", "-B", "/opt/proxy_workbench/panel.py"]
