import logging
from celery import shared_task
from django.utils import timezone

from nlp_parser.models import NLPTask
from nlp_parser.task_processor import NLPTaskProcessor, BatchProcessor


logger = logging.getLogger('nlp_parser')


@shared_task
def execute_nlp_task(task_id: int):
    try:
        task = NLPTask.objects.get(id=task_id)
    except NLPTask.DoesNotExist:
        logger.error(f"NLP任务不存在: task_id={task_id}")
        return False
    
    processor = NLPTaskProcessor(task)
    success = processor.process()
    
    return success


@shared_task
def process_new_policies_for_nlp():
    logger.info("开始处理新政策的NLP分析...")
    
    count = BatchProcessor.process_new_policies()
    
    logger.info(f"已为 {count} 个政策创建NLP处理任务")
    
    return count


@shared_task
def retry_failed_nlp_tasks():
    logger.info("重试失败的NLP任务...")
    
    failed_tasks = NLPTask.objects.filter(
        status='failed',
        retry_count__lt=3
    )
    
    count = 0
    for task in failed_tasks:
        task.status = 'pending'
        task.retry_count = (task.retry_count or 0) + 1
        task.error_message = None
        task.save(update_fields=['status', 'retry_count', 'error_message'])
        
        execute_nlp_task.delay(task.id)
        count += 1
    
    logger.info(f"已重试 {count} 个失败的NLP任务")
    
    return count


@shared_task
def process_policy_full_async(policy_id: int):
    from policies.models import Policy
    
    try:
        policy = Policy.objects.get(id=policy_id)
    except Policy.DoesNotExist:
        logger.error(f"政策不存在: policy_id={policy_id}")
        return False
    
    task_types = [
        'keyword_extraction',
        'clause_extraction',
        'entity_recognition',
        'rule_extraction',
        'sentiment_analysis',
        'classification',
    ]
    
    task_ids = []
    for task_type in task_types:
        task = NLPTask.objects.create(
            policy=policy,
            task_type=task_type,
            status='pending',
        )
        
        execute_nlp_task.delay(task.id)
        task_ids.append(task.id)
    
    logger.info(f"已为政策 {policy_id} 创建了 {len(task_ids)} 个NLP任务")
    
    return task_ids
