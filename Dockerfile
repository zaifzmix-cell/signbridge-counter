FROM python:3.12-slim
WORKDIR /app
COPY server.py index.html ./
ENV PORT=7860
EXPOSE 7860
CMD ["python3", "server.py"]
