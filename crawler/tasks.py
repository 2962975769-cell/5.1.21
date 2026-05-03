import logging
from celery import shared_task
from django.utils import timezone

from .models import CrawlTask, CrawlSchedule
from .task_processor import CrawlTaskProcessor, ScheduleManager


logger = logging.getLogger('crawler')


@shared_task
def execute_crawl_task(task_id: int):
    try:
        task = CrawlTask.objects.get(id=task_id)
    except CrawlTask.DoesNotExist:
        logger.error(f"爬取任务不存在: task_id={task_id}")
        return False
    
    processor = CrawlTaskProcessor(task)
    success = processor.process()
    
    return success


@shared_task
def check_and_execute_scheduled_tasks():
    logger.info("检查定时爬取任务...")
    
    due_schedules = ScheduleManager.get_due_schedules()
    
    for schedule in due_schedules:
        logger.info(f"创建定时爬取任务: {schedule.name}")
        task = ScheduleManager.create_task_from_schedule(schedule)
        
        if task:
            execute_crawl_task.delay(task.id)
    
    return len(due_schedules)


@shared_task
def manual_crawl(source_id: int, user_id: int = None):
    from policies.models import PolicySource
    from django.contrib.auth import get_user_model
    
    try:
        source = PolicySource.objects.get(id=source_id)
    except PolicySource.DoesNotExist:
        logger.error(f"政策来源不存在: source_id={source_id}")
        return False
    
    User = get_user_model()
    trigger_by = None
    if user_id:
        try:
            trigger_by = User.objects.get(id=user_id)
        except User.DoesNotExist:
            pass
    
    task = CrawlTask.objects.create(
        name=f"手动爬取 - {source.name} - {timezone.now().strftime('%Y-%m-%d %H:%M')}",
        source=source,
        task_type='manual',
        status='pending',
        trigger_by=trigger_by,
    )
    
    execute_crawl_task.delay(task.id)
    
    return task.id


@shared_task
def retry_failed_task(task_id: int):
    try:
        task = CrawlTask.objects.get(id=task_id)
    except CrawlTask.DoesNotExist:
        logger.error(f"爬取任务不存在: task_id={task_id}")
        return False
    
    if task.status not in ['failed', 'cancelled']:
        logger.warning(f"任务状态不允许重试: task_id={task_id}, status={task.status}")
        return False
    
    task.status = 'pending'
    task.error_message = None
    task.retry_count = (task.retry_count or 0) + 1
    task.save(update_fields=['status', 'error_message', 'retry_count'])
    
    execute_crawl_task.delay(task.id)
    
    return True


@shared_task
def crawl_all_sources():
    from policies.models import PolicySource
    
    sources = PolicySource.objects.filter(enabled=True)
    
    task_ids = []
    for source in sources:
        task = CrawlTask.objects.create(
            name=f"批量爬取 - {source.name} - {timezone.now().strftime('%Y-%m-%d %H:%M')}",
            source=source,
            task_type='auto',
            status='pending',
        )
        
        execute_crawl_task.delay(task.id)
        task_ids.append(task.id)
    
    logger.info(f"已为 {len(task_ids)} 个政策来源创建爬取任务")
    
    return task_ids
