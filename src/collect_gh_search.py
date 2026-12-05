"""Шаг 1: недельные счётчики новых репозиториев через GitHub Search API.

Запуск:
    export GITHUB_TOKEN=ghp_...
    pip install requests pandas pyarrow
    python collect_gh_search.py

Можно прерывать и запускать снова: готовые недели пропускаются,
недели с incomplete_results перезапрашиваются.
"""
import os
import time
import datetime as dt
import requests
import pandas as pd

URL = "https://api.github.com/search/repositories"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
}
START = dt.date(2015, 1, 5)          # понедельник
RAW = "raw/gh_search/counts.csv"
STAGED = "staged/gh_search.parquet"
SLEEP = 2.1                          # лимит поиска ~30 запросов/мин

# метрика -> доп. условие запроса (форки в поиске исключены по умолчанию)
METRICS = {
    "new_repos": "",
    "new_repos_nonempty": "size:>0",
}
# сегмент -> доп. условие (потом сюда добавим языки и AI-топики)
SEGMENTS = {
    "all": "",
}
COLUMNS = ["week_start", "source", "metric", "segment", "value",
           "incomplete", "method", "fetched_at"]


def search_count(q, retries=6):
    """Один запрос с per_page=1, возвращает (total_count, incomplete_results)."""
    params = {"q": q, "per_page": 1}
    for attempt in range(retries):
        try:
            r = requests.get(URL, headers=HEADERS, params=params, timeout=30)
        except requests.RequestException as e:
            wait = 5 * (attempt + 1)
            print(f"Сеть: {e}. Повтор через {wait} сек")
            time.sleep(wait)
            continue

        if r.status_code == 200:
            time.sleep(SLEEP)
            j = r.json()
            return j["total_count"], bool(j.get("incomplete_results"))

        if r.status_code in (403, 429):
            if r.headers.get("Retry-After"):
                wait = int(r.headers["Retry-After"]) + 2
            elif r.headers.get("X-RateLimit-Remaining") == "0":
                wait = max(int(r.headers["X-RateLimit-Reset"]) - int(time.time()) + 2, 10)
            else:
                wait = 60
            print(f"Лимит API. Ждём {wait} сек...")
            time.sleep(wait)
            continue

        print(f"Ошибка {r.status_code}: {r.text[:200]}")
        time.sleep(5)
    raise RuntimeError(f"Не удалось выполнить запрос: {q}")


def count_range(d1, d2, extra):
    """Счёт за диапазон дат. Если ответ неполный, повторяем, затем бьём на дни."""
    q = f"created:{d1.isoformat()}..{d2.isoformat()} {extra}".strip()
    for _ in range(3):
        total, incomplete = search_count(q)
        if not incomplete:
            return total, False, "week" if d1 != d2 else "day"
        time.sleep(5)
    if d1 == d2:
        return total, True, "day"
    total, flag = 0, False
    d = d1
    while d <= d2:
        t, i, _ = count_range(d, d, extra)
        total += t
        flag |= i
        d += dt.timedelta(days=1)
    return total, flag, "days"


def last_full_week_start(today=None):
    today = today or dt.date.today()
    this_monday = today - dt.timedelta(days=today.weekday())
    return this_monday - dt.timedelta(days=7)


def load_done():
    if not os.path.exists(RAW):
        return set()
    df = pd.read_csv(RAW)
    df = df[~df["incomplete"]]
    return set(zip(df["week_start"], df["metric"], df["segment"]))


def stage():
    df = pd.read_csv(RAW)
    df = (df.sort_values("fetched_at")
            .drop_duplicates(["week_start", "metric", "segment"], keep="last")
            .sort_values(["week_start", "metric", "segment"]))
    os.makedirs(os.path.dirname(STAGED), exist_ok=True)
    df[COLUMNS].to_parquet(STAGED, index=False)
    print(f"staged: {len(df)} строк -> {STAGED}, "
          f"неполных: {int(df['incomplete'].sum())}")


def main():
    os.makedirs(os.path.dirname(RAW), exist_ok=True)
    done = load_done()
    last = last_full_week_start()
    week, n = START, 0
    while week <= last:
        end = week + dt.timedelta(days=6)
        for metric, m_extra in METRICS.items():
            for seg, s_extra in SEGMENTS.items():
                key = (week.isoformat(), metric, seg)
                if key in done:
                    continue
                extra = f"{m_extra} {s_extra}".strip()
                total, incomplete, method = count_range(week, end, extra)
                row = pd.DataFrame([{
                    "week_start": week.isoformat(), "source": "gh_search",
                    "metric": metric, "segment": seg, "value": total,
                    "incomplete": incomplete, "method": method,
                    "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                }])
                row.to_csv(RAW, mode="a", header=not os.path.exists(RAW), index=False)
                n += 1
                if n % 20 == 0:
                    print(f"[{week}] {metric}/{seg}: {total}  (запросов-строк: {n})")
        week += dt.timedelta(days=7)
    stage()


if __name__ == "__main__":
    main()
