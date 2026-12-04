import json
import math
import socket
import time

import pika

from common import QUEUE, connect, job_limit

WORKER = socket.gethostname()


def count_primes(limit):
    if limit < 2:
        return 0

    is_prime = bytearray(b"\x01") * (limit + 1)
    is_prime[0] = is_prime[1] = 0
    for prime in range(2, math.isqrt(limit) + 1):
        if is_prime[prime]:
            for multiple in range(prime * prime, limit + 1, prime):
                is_prime[multiple] = 0
    return sum(is_prime)


def process_job(channel, method, properties, body):
    try:
        limit = job_limit(json.loads(body))
        if not properties.reply_to or not properties.correlation_id:
            raise ValueError("Не задан reply_to или correlation_id")
    except ValueError as error:
        print(f"{WORKER}: ошибка в задании: {error}", flush=True)
        channel.basic_reject(method.delivery_tag, requeue=False)
        return

    result = {"limit": limit, "count": count_primes(limit), "worker": WORKER}
    try:
        channel.basic_publish(
            exchange="", routing_key=properties.reply_to, mandatory=True,
            body=json.dumps(result),
            properties=pika.BasicProperties(
                correlation_id=properties.correlation_id,
                content_type="application/json",
            ),
        )
    except pika.exceptions.UnroutableError:
        print(f"{WORKER}: клиент отключился ({properties.correlation_id})", flush=True)
    channel.basic_ack(method.delivery_tag)
    print(f"{WORKER}: выполнено задание {properties.correlation_id} (limit={limit})", flush=True)


if __name__ == "__main__":
    while True:
        try:
            with connect() as connection:
                channel = connection.channel()
                channel.queue_declare(QUEUE, durable=True)
                channel.basic_qos(prefetch_count=1)
                channel.confirm_delivery()
                channel.basic_consume(QUEUE, process_job)
                print(f"{WORKER}: ожидание заданий", flush=True)
                channel.start_consuming()
        except (pika.exceptions.AMQPError, OSError) as error:
            print(f"{WORKER}: повторное подключение: {error}", flush=True)
            time.sleep(2)
