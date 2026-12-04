import json
import queue
import threading
import time
import uuid
from concurrent.futures import Future
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pika

from common import QUEUE, TIMEOUT, connect, job_limit


class BrokerUnavailable(Exception):
    pass


class BrokerRPC:
    def __init__(self):
        self.requests = queue.Queue(maxsize=128)
        self.ready = threading.Event()

    def submit(self, limit):
        if not self.ready.is_set():
            raise BrokerUnavailable("Брокер недоступен")
        future = Future()
        try:
            self.requests.put_nowait((uuid.uuid4().hex, limit, future))
        except queue.Full as error:
            raise BrokerUnavailable("Очередь API заполнена") from error
        try:
            return future.result(timeout=TIMEOUT)
        except TimeoutError:
            future.cancel()
            return None

    def run(self):
        while True:
            pending = {}

            def on_reply(channel, method, properties, body):
                request_id = properties.correlation_id
                future = pending.pop(request_id, None)
                if future is not None and future.set_running_or_notify_cancel():
                    try:
                        future.set_result({"request_id": request_id, **json.loads(body)})
                    except (ValueError, TypeError):
                        future.set_exception(BrokerUnavailable("Некорректный ответ работника"))

            try:
                with connect() as connection:
                    channel = connection.channel()
                    channel.queue_declare(QUEUE, durable=True)
                    replies = channel.queue_declare(queue="", exclusive=True).method.queue
                    channel.basic_consume(replies, on_reply, auto_ack=True)
                    channel.confirm_delivery()
                    self.ready.set()
                    while True:
                        for _ in range(16):
                            try:
                                request_id, limit, future = self.requests.get_nowait()
                            except queue.Empty:
                                break
                            if future.cancelled():
                                continue
                            pending[request_id] = future
                            channel.basic_publish(
                                exchange="", routing_key=QUEUE, mandatory=True,
                                body=json.dumps({"limit": limit}),
                                properties=pika.BasicProperties(
                                    reply_to=replies, correlation_id=request_id,
                                    content_type="application/json",
                                    expiration=str(TIMEOUT * 1000),
                                ),
                            )
                        connection.process_data_events(time_limit=0.05)
                        for request_id in list(pending):
                            if pending[request_id].cancelled():
                                del pending[request_id]
            except (pika.exceptions.AMQPError, OSError) as error:
                self.ready.clear()
                for future in pending.values():
                    if future.set_running_or_notify_cancel():
                        future.set_exception(BrokerUnavailable("Брокер недоступен"))
                while True:
                    try:
                        _, _, future = self.requests.get_nowait()
                    except queue.Empty:
                        break
                    if future.set_running_or_notify_cancel():
                        future.set_exception(BrokerUnavailable("Брокер недоступен"))
                print(f"RabbitMQ: повторное подключение: {error!r}", flush=True)
                time.sleep(1)


RPC = BrokerRPC()


class API(BaseHTTPRequestHandler):
    timeout = 10

    def send_json(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            if RPC.ready.is_set():
                self.send_json(HTTPStatus.OK, {"status": "ok"})
            else:
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Брокер недоступен"})
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Адрес не найден"})

    def do_POST(self):
        if self.path != "/jobs":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Адрес не найден"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1024:
                raise ValueError("Размер тела запроса должен быть от 1 до 1024 байт")
            limit = job_limit(json.loads(self.rfile.read(length)))
        except (ValueError, TimeoutError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        try:
            result = RPC.submit(limit)
        except BrokerUnavailable as error:
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(error)})
            return
        if result is None:
            self.send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": "Истекло время ожидания ответа работника"})
        else:
            self.send_json(HTTPStatus.OK, result)


class HTTPServer(ThreadingHTTPServer):
    request_queue_size = 64


if __name__ == "__main__":
    threading.Thread(target=RPC.run, name="broker-rpc", daemon=True).start()
    with HTTPServer(("0.0.0.0", 8080), API) as server:
        print("Сервер запущен на порту 8080", flush=True)
        server.serve_forever()
