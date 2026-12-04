import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def check(workers, url):
    deadline = time.monotonic() + 30
    while True:
        try:
            with urlopen(url + "/health", timeout=2) as response:
                if response.status == 200:
                    break
        except (URLError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)

    def submit(limit):
        request = Request(url + "/jobs", json.dumps({"limit": limit}).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=15) as response:
            return json.load(response)

    try:
        submit(-1)
    except HTTPError as error:
        if error.code != 400:
            raise
    else:
        raise AssertionError("Для неверного limit ожидался ответ HTTP 400")

    values = [(0, 0), (1, 0), (2, 1), (30, 10), (1_000_000, 78_498)]
    inputs = values * max(5, workers * 2)
    with ThreadPoolExecutor(max_workers=min(16, len(inputs))) as pool:
        replies = list(pool.map(submit, (limit for limit, _ in inputs)))

    for (limit, expected), reply in zip(inputs, replies):
        assert (reply["limit"], reply["count"]) == (limit, expected), reply
    assert len({reply["request_id"] for reply in replies}) == len(replies)
    counts = Counter(reply["worker"] for reply in replies)
    assert len(counts) == workers, f"Ожидалось работников {workers}, получено {dict(counts)}"
    print(f"Успешно выполнено заданий {len(replies)}. Распределение по {len(counts)} работникам: {dict(counts)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проверка запущенного сервиса лабораторной работы 4.")
    parser.add_argument("workers", type=int, help="число запущенных реплик работников")
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("число работников должно быть положительным")
    check(args.workers, args.url.rstrip("/"))
