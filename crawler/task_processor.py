import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from django.utils import timezone
from django.db import transaction

from policies.models import PolicySource, Policy, PolicyCategory
from .models import CrawlTask, CrawlLog, CrawledDocument, UrlQueue, CrawlSchedule
from .base_crawler import GenericCrawler


logger = logging.getLogger('crawler')


class CrawlTaskProcessor:
    def __init__(self, task: CrawlTask):
        self.task = task
        self.source = task.source
        self.crawler = GenericCrawler(self.source)
        self.stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'new': 0,
            'updated': 0,
        }

    def process(self) -> bool:
        self.task.status = 'running'
        self.task.start_time = timezone.now()
        self.task.save(update_fields=['status', 'start_time'])
        
        self.crawler.log(self.task, 'info', f"开始爬取任务: {self.task.name}")
        
        try:
            list_pages = self.crawler.get_list_pages()
            self.crawler.log(self.task, 'info', f"获取到 {len(list_pages)} 个列表页")
            
            all_items = []
            for page_url in list_pages:
                items = self._process_list_page(page_url)
                all_items.extend(items)
            
            self.crawler.log(self.task, 'info', f"从列表页解析到 {len(all_items)} 个政策条目")
            
            for item in all_items:
                self._process_detail_page(item)
            
            self._finalize_task(success=True)
            return True
            
        except Exception as e:
            self.crawler.log(self.task, 'error', f"爬取任务失败: {str(e)}", error_details=str(e))
            self._finalize_task(success=False, error=str(e))
            return False

    def _process_list_page(self, page_url: str) -> List[Dict[str, Any]]:
        self.crawler.log(self.task, 'debug', f"处理列表页: {page_url}")
        
        response = self.crawler.get(page_url)
        if not response:
            self.crawler.log(self.task, 'warning', f"无法访问列表页: {page_url}")
            return []
        
        items = self.crawler.parse_list_page(response.text, page_url)
        self.stats['total'] += len(items)
        
        return items

    def _process_detail_page(self, item: Dict[str, Any]) -> Optional[CrawledDocument]:
        url = item.get('url')
        if not url:
            return None
        
        if url in self.crawler.visited_urls:
            self.crawler.log(self.task, 'debug', f"URL已处理，跳过: {url}")
            return None
        
        self.crawler.visited_urls.add(url)
        
        existing_doc = CrawledDocument.objects.filter(url=url).first()
        if existing_doc and existing_doc.status == 'completed':
            self.crawler.log(self.task, 'debug', f"文档已存在，跳过: {url}")
            return existing_doc
        
        self.crawler.log(self.task, 'info', f"处理详情页: {item.get('title', url)}")
        
        response = self.crawler.get(url)
        if not response:
            self.crawler.log(self.task, 'warning', f"无法访问详情页: {url}")
            self.stats['failed'] += 1
            return None
        
        try:
            detail_data = self.crawler.parse_detail_page(response.text, url)
            
            content_hash = self.crawler.calculate_content_hash(
                detail_data.get('content', '') or detail_data.get('raw_html', '')
            )
            
            if existing_doc:
                if existing_doc.content_hash == content_hash:
                    existing_doc.status = 'completed'
                    existing_doc.save(update_fields=['status'])
                    self.crawler.log(self.task, 'debug', f"内容未变化，跳过: {url}")
                    return existing_doc
                else:
                    doc = existing_doc
                    self.stats['updated'] += 1
            else:
                doc = CrawledDocument(
                    task=self.task,
                    source=self.source,
                    url=url,
                )
                self.stats['new'] += 1
            
            doc.title = detail_data.get('title') or item.get('title') or ''
            doc.summary = detail_data.get('summary', '')
            doc.content = detail_data.get('content', '')
            doc.publish_date = detail_data.get('publish_date') or item.get('date')
            doc.policy_number = detail_data.get('policy_number', '')
            doc.content_hash = content_hash
            doc.status = 'completed'
            doc.metadata = {
                'raw_html_length': len(detail_data.get('raw_html', '')),
                'list_item': item,
            }
            
            doc.save()
            self.stats['success'] += 1
            
            policy = self._create_or_update_policy(doc)
            if policy:
                doc.related_policy = policy
                doc.save(update_fields=['related_policy'])
            
            return doc
            
        except Exception as e:
            self.crawler.log(self.task, 'error', f"处理详情页失败: {url}, 错误: {str(e)}")
            self.stats['failed'] += 1
            
            if existing_doc:
                existing_doc.status = 'failed'
                existing_doc.error_message = str(e)
                existing_doc.save(update_fields=['status', 'error_message'])
            
            return None

    def _create_or_update_policy(self, doc: CrawledDocument) -> Optional[Policy]:
        if not doc.title:
            return None
        
        existing_policy = Policy.objects.filter(
            title=doc.title,
            source=self.source
        ).first()
        
        if existing_policy and existing_policy.publish_date == doc.publish_date:
            return existing_policy
        
        category = self._get_or_create_category(doc)
        
        policy, created = Policy.objects.get_or_create(
            title=doc.title,
            source=self.source,
            defaults={
                'summary': doc.summary[:500] if doc.summary else '',
                'content': doc.content or doc.title,
                'category': category,
                'publish_date': doc.publish_date,
                'region': self._extract_region(doc),
                'url': doc.url,
                'policy_number': doc.policy_number,
            }
        )
        
        if not created:
            policy.content = doc.content or policy.content
            policy.summary = doc.summary[:500] if doc.summary else policy.summary
            policy.publish_date = doc.publish_date or policy.publish_date
            policy.policy_number = doc.policy_number or policy.policy_number
            policy.save()
        
        return policy

    def _get_or_create_category(self, doc: CrawledDocument) -> Optional[PolicyCategory]:
        title = doc.title or ''
        content = doc.content or ''
        
        category_keywords = {
            '购房资格': ['购房资格', '限购', '购房条件', '资格审核'],
            '首付比例': ['首付', '首付比例', '首付款比例'],
            '贷款利率': ['利率', '贷款利率', 'LPR', '基准利率'],
            '税费政策': ['税费', '契税', '个税', '增值税', '税收'],
            '贷款政策': ['贷款', '公积金', '商贷', '组合贷'],
            '市场调控': ['调控', '楼市调控', '房地产调控'],
        }
        
        all_text = f"{title} {content}"
        
        for category_name, keywords in category_keywords.items():
            for keyword in keywords:
                if keyword in all_text:
                    category, _ = PolicyCategory.objects.get_or_create(
                        name=category_name,
                        defaults={'code': category_name}
                    )
                    return category
        
        return None

    def _extract_region(self, doc: CrawledDocument) -> Optional[str]:
        title = doc.title or ''
        content = doc.content or ''
        
        region_keywords = [
            ('北京', ['北京', '北京市']),
            ('上海', ['上海', '上海市']),
            ('广州', ['广州', '广州市']),
            ('深圳', ['深圳', '深圳市']),
            ('杭州', ['杭州', '杭州市']),
            ('南京', ['南京', '南京市']),
            ('成都', ['成都', '成都市']),
            ('武汉', ['武汉', '武汉市']),
            ('西安', ['西安', '西安市']),
            ('重庆', ['重庆', '重庆市']),
            ('天津', ['天津', '天津市']),
            ('苏州', ['苏州', '苏州市']),
            ('郑州', ['郑州', '郑州市']),
            ('长沙', ['长沙', '长沙市']),
            ('青岛', ['青岛', '青岛市']),
            ('厦门', ['厦门', '厦门市']),
            ('济南', ['济南', '济南市']),
            ('沈阳', ['沈阳', '沈阳市']),
            ('大连', ['大连', '大连市']),
        ]
        
        all_text = f"{title} {content}"
        
        for region_name, keywords in region_keywords:
            for keyword in keywords:
                if keyword in all_text:
                    return region_name
        
        return '全国'

    def _finalize_task(self, success: bool = True, error: Optional[str] = None):
        self.task.end_time = timezone.now()
        
        if self.task.start_time:
            duration = self.task.end_time - self.task.start_time
            self.task.duration_seconds = int(duration.total_seconds())
        
        self.task.total_count = self.stats['total']
        self.task.success_count = self.stats['success']
        self.task.failed_count = self.stats['failed']
        self.task.new_policies_count = self.stats['new']
        self.task.updated_policies_count = self.stats['updated']
        
        if success:
            self.task.status = 'completed'
        else:
            self.task.status = 'failed'
            self.task.error_message = error
        
        self.task.save()
        
        self.source.last_crawl_time = timezone.now()
        self.source.save(update_fields=['last_crawl_time'])
        
        self.crawler.log(
            self.task, 
            'info', 
            f"爬取任务完成: 总计{self.stats['total']}, 成功{self.stats['success']}, "
            f"失败{self.stats['failed']}, 新增{self.stats['new']}, 更新{self.stats['updated']}"
        )


class ScheduleManager:
    @staticmethod
    def create_task_from_schedule(schedule: CrawlSchedule) -> Optional[CrawlTask]:
        if not schedule.is_active:
            return None
        
        task = CrawlTask.objects.create(
            name=f"{schedule.name} - {timezone.now().strftime('%Y-%m-%d %H:%M')}",
            description=schedule.description,
            source=schedule.source,
            task_type='scheduled',
            status='pending',
            scheduled_time=timezone.now(),
        )
        
        schedule.last_run_at = timezone.now()
        schedule.run_count += 1
        schedule.save(update_fields=['last_run_at', 'run_count'])
        
        return task

    @staticmethod
    def get_due_schedules() -> List[CrawlSchedule]:
        now = timezone.now()
        due_schedules = []
        
        schedules = CrawlSchedule.objects.filter(is_active=True)
        
        for schedule in schedules:
            if ScheduleManager._is_due(schedule, now):
                due_schedules.append(schedule)
        
        return due_schedules

    @staticmethod
    def _is_due(schedule: CrawlSchedule, now: datetime) -> bool:
        if schedule.start_date and now.date() < schedule.start_date:
            return False
        
        if schedule.end_date and now.date() > schedule.end_date:
            return False
        
        last_run = schedule.last_run_at
        scheduled_time = schedule.scheduled_time
        
        if schedule.frequency == 'once':
            return last_run is None
        
        elif schedule.frequency == 'hourly':
            if last_run is None:
                return True
            return (now - last_run) >= timedelta(hours=1)
        
        elif schedule.frequency == 'daily':
            if last_run is None:
                return now.time() >= scheduled_time
            
            if last_run.date() < now.date() and now.time() >= scheduled_time:
                return True
            
            return False
        
        elif schedule.frequency == 'weekly':
            if schedule.day_of_week is None:
                return False
            
            if last_run is None:
                return now.weekday() == schedule.day_of_week and now.time() >= scheduled_time
            
            if (now.weekday() == schedule.day_of_week and 
                now.time() >= scheduled_time and
                (now - last_run) >= timedelta(days=6)):
                return True
            
            return False
        
        elif schedule.frequency == 'monthly':
            if schedule.day_of_month is None:
                return False
            
            if last_run is None:
                return now.day == schedule.day_of_month and now.time() >= scheduled_time
            
            if (now.day == schedule.day_of_month and
                now.time() >= scheduled_time and
                (now - last_run) >= timedelta(days=27)):
                return True
            
            return False
        
        return False
