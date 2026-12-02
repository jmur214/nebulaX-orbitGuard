FROM nebulax-python-base:latest
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
# Binds UDP 2234 for the downlink and serves the operator API on 8000.
CMD ["python", "-u", "main.py"]
