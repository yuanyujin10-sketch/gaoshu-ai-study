#!/usr/bin/env python3
"""Cloudflare R2 下载分发工具。

用途：
  - 把安装包/资源上传到 R2（S3 兼容接口）；
  - 输出公开下载 URL；
  - 对 R2 自定义域名做下载测速（冷缓存/热缓存）。

凭据只从环境变量或 --env-file 读取，不写入日志、不打印值：
  R2_ACCOUNT_ID
  R2_BUCKET
  R2_ACCESS_KEY_ID
  R2_SECRET_ACCESS_KEY
  R2_PUBLIC_BASE_URL      例如 https://downloads.viberteach.com

示例：
  python tools/r2_publish.py check
  python tools/r2_publish.py upload --file dist\\GaoshuAI-Setup-Offline-1.1.8.exe
  python tools/r2_publish.py --dry-run upload --file dist\\GaoshuAI-Setup-Offline-1.1.8.exe
  python tools/r2_publish.py speed-test --url https://downloads.viberteach.com/downloads/GaoshuAI-Setup-Offline-1.1.8.exe --range-mb 100 --rounds 2
"""
from __future__ import annotations

import argparse
import hashlib
import mimetypes
import os
import sys
import time
import uuid
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

DEFAULT_PREFIX = "downloads"
DEFAULT_CACHE_CONTROL = "public, max-age=31536000, immutable"


def load_env_file(path: str | None) -> None:
    if not path:
        return
    env_path = Path(path)
    if not env_path.is_file():
        raise SystemExit(f"env 文件不存在：{env_path}")
    for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _env(name: str, *, required: bool = True) -> str:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise SystemExit(f"缺少环境变量 {name}（放到环境变量或 --env-file，不要提交到仓库）")
    return value


def _s3_client():
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise SystemExit("需要先安装 R2 发布工具依赖：pip install -r requirements-r2.txt")
    account_id = _env("R2_ACCOUNT_ID")
    endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
    session = boto3.session.Session(
        aws_access_key_id=_env("R2_ACCESS_KEY_ID"),
        aws_secret_access_key=_env("R2_SECRET_ACCESS_KEY"),
        aws_session_token=_env("R2_SESSION_TOKEN", required=False) or None,
    )
    return session.client(
        "s3",
        endpoint_url=endpoint,
        region_name="auto",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


def _public_url(base: str, key: str) -> str:
    if not base:
        return "r2://" + key
    return base.rstrip("/") + "/" + quote(key, safe="/")


class _Progress:
    def __init__(self, size: int) -> None:
        self.size = size
        self.last = -1

    def __call__(self, amount: int) -> None:
        if not self.size:
            return
        pct = int(amount * 100 / self.size)
        if pct >= self.last + 5:
            self.last = pct
            print(f"  上传 {pct}%", flush=True)


def cmd_check(_args: argparse.Namespace) -> int:
    names = ["R2_ACCOUNT_ID", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_PUBLIC_BASE_URL"]
    for name in names:
        print(f"{name}: {'已设置' if os.environ.get(name, '').strip() else '未设置'}")
    try:
        import boto3  # noqa: F401
        print("boto3: 已安装")
    except ImportError:
        print("boto3: 未安装（上传需要；测速不需要）")
    return 0


def cmd_upload(args: argparse.Namespace) -> int:
    files = [Path(value) for value in args.file]
    if not files:
        raise SystemExit("至少提供一个 --file")
    if args.key and len(files) != 1:
        raise SystemExit("--key 只能和一个 --file 一起使用")
    bucket = _env("R2_BUCKET", required=False)
    public_base = os.environ.get("R2_PUBLIC_BASE_URL", "").strip() or args.public_base_url
    client = None if args.dry_run else _s3_client()
    prefix = args.prefix.strip().strip("/")
    if args.dry_run and not bucket:
        bucket = "(dry-run)"
    if not bucket:
        raise SystemExit("缺少环境变量 R2_BUCKET")

    for path in files:
        if not path.is_file():
            raise SystemExit(f"文件不存在：{path}")
        key = args.key.strip().lstrip("/") if args.key else f"{prefix}/{path.name}"
        parts = PurePosixPath(key).parts
        if ".." in parts or key.startswith("/") or not key:
            raise SystemExit(f"非法对象 key：{key}")
        size = path.stat().st_size
        digest = sha256_file(path)
        content_type = args.content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        cache_control = args.cache_control or DEFAULT_CACHE_CONTROL
        url = _public_url(public_base, key)
        print(f"{'[DRY-RUN] ' if args.dry_run else ''}上传：{path}")
        print(f"  key={key}")
        print(f"  size={size} sha256={digest}")
        print(f"  content_type={content_type}")
        print(f"  cache_control={cache_control}")
        print(f"  url={url}")
        if args.dry_run:
            continue
        extra = {
            "ContentType": content_type,
            "CacheControl": cache_control,
            "Metadata": {"sha256": digest},
        }
        if args.content_disposition:
            extra["ContentDisposition"] = args.content_disposition
        client.upload_file(str(path), bucket, key, ExtraArgs=extra, Callback=_Progress(size))
        print("  完成")
    return 0


def _append_query(url: str, key: str, value: str) -> str:
    parts = urlsplit(url)
    query = dict()
    if parts.query:
        from urllib.parse import parse_qsl
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query[key] = value
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def cmd_speed_test(args: argparse.Namespace) -> int:
    for url in args.url:
        for round_no in range(1, args.rounds + 1):
            target = _append_query(url, "r2test", uuid.uuid4().hex) if args.cold else url
            headers = {"User-Agent": "GaoshuAI-R2Test/1.0"}
            if args.no_cache:
                headers["Cache-Control"] = "no-cache"
            if args.range_mb:
                headers["Range"] = f"bytes=0-{args.range_mb * 1024 * 1024 - 1}"
            started = time.monotonic()
            try:
                request = Request(target, headers=headers)
                with urlopen(request, timeout=args.timeout) as response:
                    cf_cache = response.headers.get("cf-cache-status") or "-"
                    content_type = response.headers.get("Content-Type") or "-"
                    total = 0
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if args.range_mb and total >= args.range_mb * 1024 * 1024:
                            break
                elapsed = max(time.monotonic() - started, 0.0001)
                print(
                    f"{url} round={round_no} cold={bool(args.cold)} "
                    f"bytes={total} seconds={elapsed:.2f} "
                    f"MB/s={total / 1024 / 1024 / elapsed:.2f} "
                    f"cf-cache-status={cf_cache} content-type={content_type}"
                )
            except Exception as exc:
                print(f"{url} round={round_no} ERROR: {exc}", file=sys.stderr)
                return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cloudflare R2 下载分发工具")
    parser.add_argument("--env-file", help="KEY=VALUE 格式的 R2 凭据文件（不要提交 Git）")
    parser.add_argument("--dry-run", action="store_true", help="只检查文件/计算哈希，不连接 R2")
    parser.add_argument("--public-base-url", default="", help="公开下载域名，例如 https://downloads.viberteach.com")

    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="检查环境变量和 boto3 是否就绪（不打印凭据值）")
    check.set_defaults(func=cmd_check)

    upload = sub.add_parser("upload", help="上传文件到 R2")
    upload.add_argument("--file", action="append", required=True)
    upload.add_argument("--key", help="单个文件的对象 key；不写时用 --prefix/文件名")
    upload.add_argument("--prefix", default=DEFAULT_PREFIX)
    upload.add_argument("--content-type")
    upload.add_argument("--cache-control", default=DEFAULT_CACHE_CONTROL)
    upload.add_argument("--content-disposition")
    upload.set_defaults(func=cmd_upload)

    speed = sub.add_parser("speed-test", help="通过公开 HTTPS 地址测下载速度")
    speed.add_argument("--url", action="append", required=True)
    speed.add_argument("--range-mb", type=int, default=64, help="只测前 N MB，0 表示整个文件；默认 64")
    speed.add_argument("--rounds", type=int, default=2)
    speed.add_argument("--cold", action="store_true", help="每轮加随机查询参数，制造缓存未命中")
    speed.add_argument("--no-cache", action="store_true", help="发送 Cache-Control: no-cache，模拟浏览器强制回源")
    speed.add_argument("--timeout", type=float, default=60)
    speed.set_defaults(func=cmd_speed_test)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    load_env_file(args.env_file)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
