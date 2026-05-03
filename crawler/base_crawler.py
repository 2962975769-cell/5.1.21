import hashlib
import logging
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, List, Optional, Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from django.utils import timezone

from policies.models import PolicySource, Policy, PolicyCategory
from .models import CrawlTask, CrawlLog, CrawledDocument, UrlQueue


logger = logging.getLogger('crawler')


class BaseCrawler(ABC):
    def __init__(self, source: PolicySource):
        self.source = source
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        })
        self.visited_urls = set()
        self.found_urls = []

    def get(self, url: str, params: Optional[Dict] = None, timeout: int = 30) -> Optional[requests.Response]:
        try:
            response = self.session.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            response.encoding = self._detect_encoding(response)
            return response
        except requests.RequestException as e:
            logger.error(f"请求失败: {url}, 错误: {e}")
            return None

    def _detect_encoding(self, response: requests.Response) -> str:
        if response.encoding and response.encoding.lower() != 'iso-8859-1':
            return response.encoding
        
        content_type = response.headers.get('Content-Type', '')
        if 'charset=' in content_type:
            match = re.search(r'charset=([\w-]+)', content_type)
            if match:
                return match.group(1)
        
        soup = BeautifulSoup(response.content, 'lxml')
        meta_charset = soup.find('meta', {'charset': True})
        if meta_charset:
            return meta_charset.get('charset')
        
        meta_content = soup.find('meta', {'http-equiv': 'Content-Type'})
        if meta_content:
            content = meta_content.get('content', '')
            match = re.search(r'charset=([\w-]+)', content)
            if match:
                return match.group(1)
        
        return 'utf-8'

    @abstractmethod
    def get_list_pages(self) -> List[str]:
        pass

    @abstractmethod
    def parse_list_page(self, html: str, base_url: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def parse_detail_page(self, html: str, url: str) -> Dict[str, Any]:
        pass

    def extract_links(self, html: str, base_url: str) -> List[str]:
        soup = BeautifulSoup(html, 'lxml')
        links = []
        for a_tag in soup.find_all('a', href=True):
            href = a_tag['href']
            if href.startswith('#') or href.startswith('javascript:'):
                continue
            full_url = urljoin(base_url, href)
            if self._is_valid_url(full_url):
                links.append(full_url)
        return links

    def _is_valid_url(self, url: str) -> bool:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        if parsed.scheme not in ['http', 'https']:
            return False
        return True

    def extract_text(self, soup: BeautifulSoup, selector: str, default: str = '') -> str:
        element = soup.select_one(selector)
        return element.get_text(strip=True) if element else default

    def extract_texts(self, soup: BeautifulSoup, selector: str) -> List[str]:
        elements = soup.select(selector)
        return [e.get_text(strip=True) for e in elements]

    def parse_date(self, date_str: str) -> Optional[datetime]:
        if not date_str:
            return None
        
        date_str = date_str.strip()
        
        patterns = [
            r'(\d{4})年(\d{1,2})月(\d{1,2})日',
            r'(\d{4})-(\d{1,2})-(\d{1,2})',
            r'(\d{4})/(\d{1,2})/(\d{1,2})',
            r'(\d{4})\.(\d{1,2})\.(\d{1,2})',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, date_str)
            if match:
                try:
                    return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
                except ValueError:
                    continue
        
        return None

    def calculate_content_hash(self, content: str) -> str:
        return hashlib.sha256(content.encode('utf-8')).hexdigest()

    def log(self, task: Optional[CrawlTask], level: str, message: str, 
            url: Optional[str] = None, error_details: Optional[str] = None):
        log_levels = ['debug', 'info', 'warning', 'error', 'critical']
        if level not in log_levels:
            level = 'info'
        
        log_entry = CrawlLog.objects.create(
            task=task,
            source=self.source,
            level=level,
            message=message,
            url=url,
            error_details=error_details
        )
        
        log_method = getattr(logger, level)
        log_method(f"[{self.source.name}] {message}")
        
        return log_entry


class GenericCrawler(BaseCrawler):
    def __init__(self, source: PolicySource):
        super().__init__(source)
        self.config = self._get_source_config()

    def _get_source_config(self) -> Dict:
        return {
            'list_selectors': [
                '.news-list li',
                '.policy-list li',
                '.article-list li',
                'ul.news-list li',
                'div.list-item',
            ],
            'title_selectors': [
                'a',
                '.title a',
                'h3 a',
                '.news-title a',
            ],
            'date_selectors': [
                '.date',
                '.time',
                '.publish-date',
                'span.date',
            ],
            'content_selectors': [
                '.content',
                '.article-content',
                '.news-content',
                '#content',
                '.detail-content',
            ],
            'title_page_selectors': [
                'h1',
                '.title',
                '.article-title',
                'h1.title',
            ],
        }

    def get_list_pages(self) -> List[str]:
        base_url = self.source.url
        list_pages = [base_url]
        
        for page in range(2, 6):
            page_url = self._generate_page_url(base_url, page)
            if page_url:
                list_pages.append(page_url)
        
        return list_pages

    def _generate_page_url(self, base_url: str, page: int) -> Optional[str]:
        parsed = urlparse(base_url)
        
        if 'page' in parsed.path.lower() or 'index' in parsed.path.lower():
            new_path = re.sub(r'(_\d+)?\.', f'_{page}.', parsed.path)
            if new_path == parsed.path:
                new_path = parsed.path.replace('.', f'_{page}.')
            return f"{parsed.scheme}://{parsed.netloc}{new_path}"
        
        return None

    def parse_list_page(self, html: str, base_url: str) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html, 'lxml')
        items = []
        
        for selector in self.config['list_selectors']:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    item = self._parse_list_item(elem, base_url)
                    if item and item.get('url'):
                        items.append(item)
                break
        
        return items

    def _parse_list_item(self, elem: BeautifulSoup, base_url: str) -> Optional[Dict[str, Any]]:
        title = None
        url = None
        date = None
        
        for selector in self.config['title_selectors']:
            a_tag = elem.select_one(selector)
            if a_tag and a_tag.get('href'):
                title = a_tag.get_text(strip=True)
                url = urljoin(base_url, a_tag['href'])
                break
        
        if not url:
            a_tag = elem.find('a', href=True)
            if a_tag:
                title = a_tag.get_text(strip=True)
                url = urljoin(base_url, a_tag['href'])
        
        for selector in self.config['date_selectors']:
            date_elem = elem.select_one(selector)
            if date_elem:
                date = date_elem.get_text(strip=True)
                break
        
        if not title or not url:
            return None
        
        return {
            'title': title,
            'url': url,
            'date_str': date,
            'date': self.parse_date(date) if date else None,
        }

    def parse_detail_page(self, html: str, url: str) -> Dict[str, Any]:
        soup = BeautifulSoup(html, 'lxml')
        
        title = None
        for selector in self.config['title_page_selectors']:
            title_elem = soup.select_one(selector)
            if title_elem:
                title = title_elem.get_text(strip=True)
                break
        
        if not title:
            title_elem = soup.find('title')
            title = title_elem.get_text(strip=True) if title_elem else ''
        
        content = None
        for selector in self.config['content_selectors']:
            content_elem = soup.select_one(selector)
            if content_elem:
                content = self._clean_content(content_elem)
                break
        
        if not content:
            content = self._extract_main_content(soup)
        
        publish_date = self._extract_publish_date(soup)
        policy_number = self._extract_policy_number(soup, title, content)
        
        return {
            'title': title,
            'content': content,
            'publish_date': publish_date,
            'policy_number': policy_number,
            'url': url,
            'raw_html': html,
        }

    def _clean_content(self, element: BeautifulSoup) -> str:
        for script in element(["script", "style"]):
            script.decompose()
        
        text = element.get_text(separator='\n', strip=True)
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = '\n'.join(chunk for chunk in chunks if chunk)
        
        return text

    def _extract_main_content(self, soup: BeautifulSoup) -> str:
        body = soup.find('body')
        if body:
            return self._clean_content(body)
        return ''

    def _extract_publish_date(self, soup: BeautifulSoup) -> Optional[datetime]:
        patterns = [
            r'发布时间[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})',
            r'发文时间[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})',
            r'(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})\s*发布',
            r'日期[：:]\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})',
        ]
        
        text = str(soup)
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return self.parse_date(match.group(1))
        
        meta_date = soup.find('meta', {'name': re.compile(r'date|time', re.I)})
        if meta_date:
            content = meta_date.get('content', '')
            return self.parse_date(content)
        
        return None

    def _extract_policy_number(self, soup: BeautifulSoup, title: str, content: str) -> Optional[str]:
        patterns = [
            r'([\w]+〔\d{4}〕\d+号)',
            r'([\w]+\[\d{4}\]\d+号)',
            r'([\w]+〔\d{4}〕第\d+号)',
            r'([\w]+\[\d{4}\]第\d+号)',
            r'([A-Za-z]+〔\d{4}〕\d+号)',
            r'([A-Za-z]+\[\d{4}\]\d+号)',
        ]
        
        all_text = f"{title} {content}"
        
        for pattern in patterns:
            match = re.search(pattern, all_text)
            if match:
                return match.group(1)
        
        return None
