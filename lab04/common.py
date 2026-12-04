import os

import pika
from pika.adapters.utils.connection_workflow import AMQPConnectorStackTimeout

QUEUE = "prime-jobs"
TIMEOUT = 8
MAX_LIMIT = 2_000_000


def connect():
    parameters = pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "rabbitmq"),
        credentials=pika.PlainCredentials(
            os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"]
        ),
        socket_timeout=3,
        stack_timeout=5,
        blocked_connection_timeout=5,
        heartbeat=30,
    )
    try:
        return pika.BlockingConnection(parameters)
    except AMQPConnectorStackTimeout as error:
        raise pika.exceptions.AMQPConnectionError(str(error)) from error


def job_limit(payload):
    if not isinstance(payload, dict) or set(payload) != {"limit"}:
        raise ValueError('Ожидается объект {"limit": целое число}')
    limit = payload["limit"]
    if type(limit) is not int or not 0 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit должен быть целым числом от 0 до {MAX_LIMIT}")
    return limit
