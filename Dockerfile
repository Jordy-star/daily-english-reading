FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir edge-tts
COPY app.py generate_audio.py generate_lesson.py ./
COPY static ./static
EXPOSE 8000
CMD ["python3", "app.py"]
