FROM python:3.12-slim
RUN pip install --no-cache-dir "kaggle>=2.2" six
WORKDIR /app
COPY kgpu.py ./
COPY kernel ./kernel
ENV KGPU_HOME=/root/.kgpu
ENTRYPOINT ["python", "/app/kgpu.py"]
CMD ["--help"]
