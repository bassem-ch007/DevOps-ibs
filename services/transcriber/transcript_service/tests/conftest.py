import os

# config.py checks these on import; set dummy values so tests never need real secrets.
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["RABBITMQ_URL"] = "amqp://guest:guest@localhost:5672/devops_ibs"
