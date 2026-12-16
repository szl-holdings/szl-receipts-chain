FROM python:3.12-slim
COPY index.html /app/index.html
COPY server.py /app/server.py
WORKDIR /app
EXPOSE 7860
CMD ["python", "server.py"]
