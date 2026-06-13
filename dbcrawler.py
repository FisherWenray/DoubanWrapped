from __future__ import annotations

import argparse
import logging
import re
import sys
import time
import bs4
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import pandas as pd
import requests
from bs4 import BeautifulSoup

PAGE_SIZE = 15
DEFAULT_DELAY_SECONDS = 1.5
DEFAULT_PERSON_ID = ""
DEFAULT_HEADERS = {
    "Referer": "https://www.douban.com/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0.0.0 Safari/537.36"
    ),
}

STATE_MAPPING = {
    "wish": {"movie": "想看", "music": "想听", "book": "想读"},
    "do": {"movie": "在看", "music": "在听", "book": "在读"},
    "collect": {"movie": "看过", "music": "听过", "book": "读过"},
}

STATES = ["wish", "do", "collect"]


@dataclass(frozen=True)
class CategorySpec:
    aliases: tuple[str, ...]
    site_name: str
    output_name: str
    columns: tuple[str, ...]
    build_url: Callable[[str, str, int], str]
    parse_items: Callable[[BeautifulSoup], list[dict]]
    fetch_details: Callable[[requests.Session, str, float], dict] | None = None


def normalize_person_id(raw_value: str) -> str:
    match = re.search(r"/people/([^/?#]+)/?", raw_value)
    if match:
        return match.group(1)
    return raw_value.strip()


def build_movie_url(person_id: str, state: str, start: int) -> str:
    return (
        f"https://movie.douban.com/people/{person_id}/{state}"
        f"?start={start}&sort=time&rating=all&mode=grid&type=all&filter=all"
    )


def build_music_url(person_id: str, state: str, start: int) -> str:
    return (
        f"https://music.douban.com/people/{person_id}/{state}"
        f"?start={start}&sort=time&rating=all&filter=all&mode=grid"
    )


def build_book_url(person_id: str, state: str, start: int) -> str:
    return (
        f"https://book.douban.com/people/{person_id}/{state}"
        f"?start={start}&sort=time&rating=all&filter=all&mode=grid"
    )


def parse_movie_or_music_items(soup: BeautifulSoup) -> list[dict]:
    rows: list[dict] = []
    for item in soup.find_all("div", class_="item comment-item"):
        title_li = item.find("li", class_="title")
        if title_li is None:
            continue

        title_tag = title_li.find("em")
        link_tag = title_li.find("a", href=True)
        if title_tag is None or link_tag is None:
            continue
            
        title = title_tag.get_text(strip=True)
        link = link_tag["href"].strip()
        
        # 日期
        date_tag = item.find("span", class_="date")
        date_str = date_tag.get_text(strip=True) if date_tag else ""

        # 标签
        tags_tag = item.find("span", class_="tags")
        tags = tags_tag.get_text(strip=True) if tags_tag else ""
        if tags.startswith("标签:"):
            tags = tags[3:].strip()
            
        # 评分
        rating_span = item.find("span", class_=re.compile(r"^rating\d+-t$"))
        rating = ""
        if rating_span:
            # e.g. class="rating4-t"
            m = re.search(r"rating(\d)-t", " ".join(rating_span.get("class", [])))
            if m:
                rating = m.group(1) + "星"

        # 短评
        comment_tag = item.find("span", class_="comment")
        comment = comment_tag.get_text(strip=True) if comment_tag else ""

        rows.append({
            "title": title,
            "date": date_str,
            "tags": tags,
            "rating": rating,
            "comment": comment,
            "link": link
        })
    return rows


def parse_music_items(soup: BeautifulSoup) -> list[dict]:
    rows: list[dict] = []
    for item in soup.find_all("div", class_="item comment-item"):
        title_li = item.find("li", class_="title")
        if title_li is None:
            continue

        title_tag = title_li.find("em")
        link_tag = title_li.find("a", href=True)
        if title_tag is None or link_tag is None:
            continue
            
        title = title_tag.get_text(strip=True)
        link = link_tag["href"].strip()
        
        # 日期
        date_tag = item.find("span", class_="date")
        date_str = date_tag.get_text(strip=True) if date_tag else ""

        # 标签
        tags_tag = item.find("span", class_="tags")
        tags = tags_tag.get_text(strip=True) if tags_tag else ""
        if tags.startswith("标签:"):
            tags = tags[3:].strip()
            
        # 评分
        rating_span = item.find("span", class_=re.compile(r"^rating\d+-t$"))
        rating = ""
        if rating_span:
            m = re.search(r"rating(\d)-t", " ".join(rating_span.get("class", [])))
            if m:
                rating = m.group(1) + "星"

        # 短评
        comment_tag = item.find("span", class_="comment")
        comment = comment_tag.get_text(strip=True) if comment_tag else ""

        # 音乐特有简介属性解析
        intro_tag = item.find("li", class_="intro") or item.find("div", class_="intro") or item.find("p", class_="intro")
        intro_text = intro_tag.get_text(strip=True) if intro_tag else ""
        
        music_attrs = {}
        if intro_text:
            parts = [p.strip() for p in intro_text.split("/")]
            # 根据常见的格式推断：[表演者] / [发行时间] / [专辑类型] / [介质] / [流派] / [出版者]
            if len(parts) > 0:
                music_attrs["表演者"] = parts[0]
            
            for part in parts[1:]:
                if re.match(r'^\d{4}(?:-\d{1,2}-\d{1,2})?$', part):
                    music_attrs["发行时间"] = part
                elif part in ("单曲", "专辑", "EP", "精选", "合辑", "Live", "原声", "Bootleg"):
                    music_attrs["专辑类型"] = part
                elif part in ("数字(Digital)", "CD", "Audio CD", "黑胶", "卡带", "Vinyl", "流媒体") or "CD" in part:
                    music_attrs["介质"] = part
                elif re.search(r'(公司|唱片|Records|Music|Studio|Ltd|厂牌|独立|文化|企划|传媒)', part, re.I):
                    music_attrs["出版者"] = part
                else:
                    # 剩下的非数字字符串假定为流派
                    if "流派" not in music_attrs:
                        music_attrs["流派"] = part

        rows.append({
            "title": title,
            "date": date_str,
            "tags": tags,
            "rating": rating,
            "comment": comment,
            "link": link,
            **music_attrs
        })
    return rows


def fetch_music_details(session: requests.Session, url: str, timeout_seconds: float) -> dict:
    try:
        html = fetch_page(session, url, timeout_seconds)
        soup = BeautifulSoup(html, "html.parser")
        info = soup.find("div", id="info")
        details = {}
        if not info:
            return details
            
        current_key = None
        current_value_parts = []

        for element in info.descendants:
            if isinstance(element, bs4.element.NavigableString):
                text = element.strip()
                if not text:
                    continue
                if ':' in text or '：' in text:
                    if ':' in text:
                        k, v = text.split(':', 1)
                    else:
                        k, v = text.split('：', 1)
                    k = k.strip()
                    v = v.strip()
                    if current_key:
                        details[current_key] = " ".join(current_value_parts).strip()
                    current_key = k
                    current_value_parts = [v] if v else []
                else:
                    if current_key:
                        current_value_parts.append(text)
        if current_key:
            details[current_key] = " ".join(current_value_parts).strip()
                
        return details
    except Exception as e:
        logging.warning("fetch_music_details 抓取详情异常 %s: %s", url, e)
        return {}


def parse_book_items(soup: BeautifulSoup) -> list[dict]:
    rows: list[dict] = []
    for item in soup.find_all("li", class_="subject-item"):
        title_tag = item.select_one("h2 a[href]")
        if title_tag is None:
            continue

        title = title_tag.get("title") or title_tag.get_text(" ", strip=True)
        title = title.strip()
        link = title_tag["href"].strip()
        
        # 日期
        date_tag = item.find("span", class_="date")
        date_str = date_tag.get_text(strip=True) if date_tag else ""
        
        # 标签
        tags_tag = item.find("span", class_="tags")
        tags = tags_tag.get_text(strip=True) if tags_tag else ""
        if tags.startswith("标签:"):
            tags = tags[3:].strip()
            
        # 评分
        rating_span = item.find("span", class_=re.compile(r"^rating\d+-t$"))
        rating = ""
        if rating_span:
            m = re.search(r"rating(\d)-t", " ".join(rating_span.get("class", [])))
            if m:
                rating = m.group(1) + "星"
                
        # 短评
        comment_tag = item.find("p", class_="comment")
        comment = comment_tag.get_text(strip=True) if comment_tag else ""

        rows.append({
            "title": title,
            "date": date_str,
            "tags": tags,
            "rating": rating,
            "comment": comment,
            "link": link
        })
    return rows


def fetch_movie_details(session: requests.Session, url: str, timeout_seconds: float) -> dict:
    try:
        html = fetch_page(session, url, timeout_seconds)
        soup = BeautifulSoup(html, "html.parser")
        info = soup.find("div", id="info")
        details = {}
        if not info:
            return details
            
        for pl in info.find_all('span', class_='pl'):
            key = pl.get_text(strip=True).replace(':', '').replace('：', '')
            vp = []
            node = pl.next_sibling
            while node and getattr(node, 'name', '') != 'br' and (not hasattr(node, 'get') or node.get('class') != ['pl']):
                if isinstance(node, bs4.element.NavigableString):
                    t = node.strip()
                    if t and t not in (':', '：'):
                        vp.append(t)
                elif getattr(node, 'name', '') == 'a':
                    vp.append(node.get_text(strip=True))
                elif getattr(node, 'name', '') == 'span' and node.get('class') == ['attrs']:
                    vp.append(node.get_text(strip=True))
                elif getattr(node, 'name', '') == 'span' and node.has_attr('property'):
                    vp.append(node.get_text(strip=True))
                node = node.next_sibling
            if key:
                details[key] = ' '.join(vp).strip()
                
        return details
    except Exception as e:
        logging.warning("fetch_movie_details 抓取详情异常 %s: %s", url, e)
        return {}


def fetch_book_details(session: requests.Session, url: str, timeout_seconds: float) -> dict:
    try:
        html = fetch_page(session, url, timeout_seconds)
        soup = BeautifulSoup(html, "html.parser")
        info = soup.find("div", id="info")
        details = {}
        if not info:
            return details
            
        for pl in info.find_all('span', class_='pl'):
            key = pl.get_text(strip=True).replace(':', '').replace('：', '')
            vp = []
            node = pl.next_sibling
            while node and getattr(node, 'name', '') != 'br' and (not hasattr(node, 'get') or node.get('class') != ['pl']):
                if isinstance(node, bs4.element.NavigableString):
                    t = node.strip()
                    if t and t not in (':', '：'):
                        vp.append(t)
                elif getattr(node, 'name', '') == 'a':
                    vp.append(node.get_text(strip=True))
                node = node.next_sibling
            if key:
                details[key] = ' '.join(vp).strip()
                
        return details
    except Exception as e:
        logging.warning("fetch_book_details 抓取详情异常 %s: %s", url, e)
        return {}


CATEGORY_SPECS = {
    "movie": CategorySpec(
        aliases=("movie", "film"),
        site_name="movie",
        output_name="filmdb.xlsx",
        columns=("名称", "想看日期", "在看日期", "看过日期", "标签", "个人评分", "短评", "导演", "编剧", "主演", "类型", "制片国家/地区", "语言", "上映日期", "首播", "片长", "单集片长", "集数", "又名", "IMDb", "豆瓣详情地址"),
        build_url=build_movie_url,
        parse_items=parse_movie_or_music_items,
        fetch_details=fetch_movie_details,
    ),
    "music": CategorySpec(
        aliases=("music", "muisc"),
        site_name="music",
        output_name="musicdb.xlsx",
        columns=("名称", "想听日期", "在听日期", "听过日期", "标签", "个人评分", "短评", "表演者", "流派", "专辑类型", "介质", "发行时间", "出版者", "豆瓣详情地址"),
        build_url=build_music_url,
        parse_items=parse_music_items,
        fetch_details=fetch_music_details,
    ),
    "book": CategorySpec(
        aliases=("book",),
        site_name="book",
        output_name="bookdb.xlsx",
        columns=("名称", "想读日期", "在读日期", "读过日期", "标签", "个人评分", "短评", "作者", "译者", "出版社", "出版年", "页数", "定价", "装帧", "ISBN", "豆瓣详情地址"),
        build_url=build_book_url,
        parse_items=parse_book_items,
        fetch_details=fetch_book_details,
    ),
}


ALIAS_TO_CATEGORY = {
    alias: canonical
    for canonical, spec in CATEGORY_SPECS.items()
    for alias in spec.aliases
}


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    return session


def fetch_page(session: requests.Session, url: str, timeout: float) -> str:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text


def collect_category(
    session: requests.Session,
    person_id: str,
    category: str,
    delay_seconds: float,
    timeout_seconds: float,
    max_pages: int | None,
) -> list[list[str]]:
    spec = CATEGORY_SPECS[category]
    all_rows: list[list[str]] = []
    
    for state in STATES:
        status_text = STATE_MAPPING[state][category]
        page_index = 0
        while True:
            if max_pages is not None and page_index >= max_pages:
                break

            start = page_index * PAGE_SIZE
            url = spec.build_url(person_id, state, start)
            logging.info("抓取 %s [%s] 第 %s 页: %s", spec.site_name, status_text, page_index + 1, url)
            html = fetch_page(session, url, timeout_seconds)
            soup = BeautifulSoup(html, "html.parser")
            rows_dicts = spec.parse_items(soup)
            if not rows_dicts:
                logging.info("%s [%s] 第 %s 页没有数据，停止抓取。", spec.site_name, status_text, page_index + 1)
                break

            for d in rows_dicts:
                # 抓取详情页属性
                if spec.fetch_details and d.get("link"):
                    logging.info("  -> 抓取详情页: %s", d["link"])
                    try:
                        # 强行休眠，极度防封，详情页请求间隔更长
                        if delay_seconds > 0:
                            time.sleep(max(delay_seconds, 2.5))
                        details = spec.fetch_details(session, d["link"], timeout_seconds)
                        if details:
                            d.update(details)
                    except Exception as exc:
                        logging.warning("详情页抓取失败 %s: %s", d["link"], exc)

                row_data = []
                for col in spec.columns:
                    if col in ("想看日期", "想读日期", "想听日期"):
                        row_data.append(d.get("date", "") if state == "wish" else "")
                    elif col in ("在看日期", "在读日期", "在听日期"):
                        row_data.append(d.get("date", "") if state == "do" else "")
                    elif col in ("看过日期", "读过日期", "听过日期"):
                        row_data.append(d.get("date", "") if state == "collect" else "")
                    elif col == "名称":
                        row_data.append(d.get("title", ""))
                    elif col == "标签":
                        row_data.append(d.get("tags", ""))
                    elif col == "个人评分":
                        row_data.append(d.get("rating", ""))
                    elif col == "短评":
                        row_data.append(d.get("comment", ""))
                    elif col == "豆瓣详情地址":
                        row_data.append(d.get("link", ""))
                    else:
                        row_data.append(d.get(col, ""))
                all_rows.append(row_data)
                
            logging.info("%s [%s] 第 %s 页抓到 %s 条。", spec.site_name, status_text, page_index + 1, len(rows_dicts))
            page_index += 1

            if delay_seconds > 0:
                time.sleep(delay_seconds)

    return all_rows


def write_excel(
    rows: Iterable[list[str]],
    columns: tuple[str, ...],
    latest_path: Path,
    archive_dir: Path | None,
) -> None:
    df = pd.DataFrame(list(rows), columns=columns)
    latest_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(latest_path, index=False)

    if archive_dir is not None:
        archive_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        archive_name = f"{latest_path.stem}-{timestamp}{latest_path.suffix}"
        df.to_excel(archive_dir / archive_name, index=False)


def parse_categories(raw_values: Iterable[str]) -> list[str]:
    normalized: list[str] = []
    for value in raw_values:
        lowered = value.strip().lower()
        if lowered == "all":
            return list(CATEGORY_SPECS.keys())
        category = ALIAS_TO_CATEGORY.get(lowered)
        if category is None:
            valid = ", ".join(sorted(set(ALIAS_TO_CATEGORY)))
            raise argparse.ArgumentTypeError(f"不支持的分类: {value}。可用值: {valid}, all")
        if category not in normalized:
            normalized.append(category)
    if not normalized:
        return list(CATEGORY_SPECS.keys())
    return normalized


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="抓取豆瓣读书、电影、音乐收藏并导出 Excel。")
    parser.add_argument(
        "--person-id",
        required=True,
        help="豆瓣个人 ID，支持直接传数字或完整 people 链接。这是必须提供的参数。",
    )
    parser.add_argument(
        "--cookie",
        default="",
        help="您的豆瓣 Cookie（抓取大量数据或详情页时强烈建议提供，以防被拦截）。",
    )
    parser.add_argument(
        "--categories",
        nargs="+",
        default=["all"],
        help="要抓取的分类，可选: book movie music film muisc all",
    )
    parser.add_argument(
        "--output-dir",
        default="exports/latest",
        help="最新导出文件目录，默认 exports/latest。",
    )
    parser.add_argument(
        "--archive-dir",
        default="exports/archive",
        help="归档目录。传空字符串可关闭归档，默认 exports/archive。",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=DEFAULT_DELAY_SECONDS,
        help="每页请求间隔秒数，默认 1.5。",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=30.0,
        help="单次请求超时秒数，默认 30。",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="最多抓取多少页，默认不限制。",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="日志级别，默认 INFO。",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    person_id = normalize_person_id(args.person_id)
    categories = parse_categories(args.categories)
    latest_dir = Path(args.output_dir).resolve()
    archive_dir = Path(args.archive_dir).resolve() if args.archive_dir else None

    session = build_session()
    if args.cookie:
        session.headers.update({"Cookie": args.cookie})
        
    failed_categories: list[str] = []

    for category in categories:
        spec = CATEGORY_SPECS[category]
        try:
            rows = collect_category(
                session=session,
                person_id=person_id,
                category=category,
                delay_seconds=args.delay_seconds,
                timeout_seconds=args.timeout_seconds,
                max_pages=args.max_pages,
            )
            if not rows:
                logging.warning("%s 没有抓到数据，跳过写入。", spec.site_name)
                failed_categories.append(category)
                continue

            latest_path = latest_dir / spec.output_name
            category_archive_dir = archive_dir / category if archive_dir is not None else None
            write_excel(rows, spec.columns, latest_path, category_archive_dir)
            logging.info("%s 导出完成: %s", spec.site_name, latest_path)
        except requests.HTTPError as exc:
            logging.error("%s 抓取失败，HTTP 错误: %s", spec.site_name, exc)
            failed_categories.append(category)
        except requests.RequestException as exc:
            logging.error("%s 抓取失败，请求异常: %s", spec.site_name, exc)
            failed_categories.append(category)
        except Exception as exc:  # noqa: BLE001
            logging.exception("%s 抓取失败: %s", spec.site_name, exc)
            failed_categories.append(category)

    if failed_categories and len(failed_categories) == len(categories):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
