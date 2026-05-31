"""
HTTP 请求工具 — 封装 requests，支持重试与响应校验
"""
import time
from typing import Optional

import requests
from config import TIMEOUT
from utils.log_util import log


class HttpClient:
    """通用 HTTP 客户端，支持指数退避重试"""

    def __init__(self, timeout: int = TIMEOUT, max_retries: int = 2):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()

    def _request(
        self,
        method: str,
        url: str,
        params: Optional[dict] = None,
        json: Optional[dict] = None,
        headers: Optional[dict] = None,
        retries: Optional[int] = None,
    ) -> requests.Response:
        retries = retries if retries is not None else self.max_retries
        last_exc: Optional[Exception] = None

        for attempt in range(retries + 1):
            try:
                log.info(f"{method} 请求 | URL: {url} | 参数: {params or json}")
                resp = self.session.request(
                    method=method, url=url, params=params,
                    json=json, headers=headers, timeout=self.timeout,
                )
                log.info(
                    f"响应 | 状态码: {resp.status_code} | "
                    f"耗时: {resp.elapsed.total_seconds():.2f}s | "
                    f"内容: {resp.text[:300]}"
                )
                return resp
            except requests.Timeout as e:
                last_exc = e
                log.warning(f"请求超时 (第{attempt + 1}次): {url}")
            except requests.ConnectionError as e:
                last_exc = e
                log.warning(f"连接失败 (第{attempt + 1}次): {url}")

            if attempt < retries:
                wait = 2 ** attempt
                log.info(f"等待 {wait}s 后重试...")
                time.sleep(wait)

        log.error(f"请求最终失败: {url} - {last_exc}")
        raise last_exc  # type: ignore[misc]

    def get(self, url: str, params: Optional[dict] = None, **kwargs) -> requests.Response:
        return self._request("GET", url, params=params, **kwargs)

    def post(self, url: str, json: Optional[dict] = None, **kwargs) -> requests.Response:
        return self._request("POST", url, json=json, **kwargs)

    def put(self, url: str, json: Optional[dict] = None, **kwargs) -> requests.Response:
        return self._request("PUT", url, json=json, **kwargs)

    def delete(self, url: str, **kwargs) -> requests.Response:
        return self._request("DELETE", url, **kwargs)

    def close(self):
        self.session.close()


def assert_status(response: requests.Response, expected: int, msg: str = ""):
    assert response.status_code == expected, (
        msg or f"期望状态码 {expected}，实际 {response.status_code}，响应: {response.text[:300]}"
    )


def assert_json_contains(response: requests.Response, key: str, msg: str = ""):
    data = response.json()
    assert key in data, (
        msg or f"响应中缺少字段 '{key}'，响应: {response.text[:300]}"
    )
    return data


def assert_response_time(response: requests.Response, max_seconds: float = 5.0, msg: str = ""):
    elapsed = response.elapsed.total_seconds()
    assert elapsed <= max_seconds, (
        msg or f"响应超时: {elapsed:.2f}s > {max_seconds}s"
    )


http_client = HttpClient()
