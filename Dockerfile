FROM python:3.12-slim
COPY index.html server.py szl-holo-v2.css szl-holo-v2.js /app/
WORKDIR /app
EXPOSE 7860
CMD ["python", "server.py"]
