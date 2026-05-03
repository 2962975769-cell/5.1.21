from django.db import models
from django.conf import settings
from django.utils import timezone


class CrawlTask(models.Model):
    STATUS_CHOICES = [
        ('pending', '待执行'),
        ('running', '执行中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('cancelled', '已取消'),
    ]

    TASK_TYPES = [
        ('manual', '手动触发'),
        ('scheduled', '定时任务'),
        ('auto', '自动检测'),
    ]

    name = models.CharField('任务名称', max_length=200)
    description = models.TextField('任务描述', blank=True, null=True)
    
    source = models.ForeignKey(
        'policies.PolicySource',
        on_delete=models.CASCADE,
        related_name='crawl_tasks',
        verbose_name='政策来源'
    )
    
    task_type = models.CharField('任务类型', max_length=20, choices=TASK_TYPES, default='scheduled')
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    
    urls_to_crawl = models.JSONField('待爬取URL', default=list, blank=True, null=True)
    crawled_urls = models.JSONField('已爬取URL', default=list, blank=True, null=True)
    failed_urls = models.JSONField('失败URL', default=list, blank=True, null=True)
    
    start_time = models.DateTimeField('开始时间', blank=True, null=True)
    end_time = models.DateTimeField('结束时间', blank=True, null=True)
    duration_seconds = models.IntegerField('执行时长(秒)', blank=True, null=True)
    
    total_count = models.IntegerField('总数量', default=0)
    success_count = models.IntegerField('成功数量', default=0)
    failed_count = models.IntegerField('失败数量', default=0)
    new_policies_count = models.IntegerField('新增政策数量', default=0)
    updated_policies_count = models.IntegerField('更新政策数量', default=0)
    
    error_message = models.TextField('错误信息', blank=True, null=True)
    
    scheduled_time = models.DateTimeField('计划执行时间', blank=True, null=True)
    trigger_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='crawl_tasks',
        verbose_name='触发人'
    )
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '爬取任务'
        verbose_name_plural = '爬取任务'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.get_status_display()}"


class CrawlLog(models.Model):
    LOG_LEVELS = [
        ('debug', '调试'),
        ('info', '信息'),
        ('warning', '警告'),
        ('error', '错误'),
        ('critical', '严重'),
    ]

    task = models.ForeignKey(
        CrawlTask,
        on_delete=models.CASCADE,
        related_name='logs',
        verbose_name='关联任务',
        blank=True,
        null=True
    )
    source = models.ForeignKey(
        'policies.PolicySource',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='crawl_logs',
        verbose_name='政策来源'
    )
    
    level = models.CharField('日志级别', max_length=20, choices=LOG_LEVELS, default='info')
    message = models.TextField('日志内容')
    url = models.URLField('相关URL', blank=True, null=True)
    
    error_details = models.TextField('错误详情', blank=True, null=True)
    stack_trace = models.TextField('堆栈跟踪', blank=True, null=True)
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('记录时间', auto_now_add=True)

    class Meta:
        verbose_name = '爬取日志'
        verbose_name_plural = '爬取日志'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_level_display()}] {self.message[:100]}"


class CrawledDocument(models.Model):
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('completed', '已完成'),
        ('failed', '处理失败'),
        ('skipped', '已跳过'),
    ]

    task = models.ForeignKey(
        CrawlTask,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='documents',
        verbose_name='关联任务'
    )
    source = models.ForeignKey(
        'policies.PolicySource',
        on_delete=models.CASCADE,
        related_name='crawled_documents',
        verbose_name='政策来源'
    )
    
    url = models.URLField('文档URL')
    title = models.CharField('文档标题', max_length=500)
    summary = models.TextField('文档摘要', blank=True, null=True)
    content = models.TextField('文档内容', blank=True, null=True)
    
    publish_date = models.DateField('发布日期', blank=True, null=True)
    document_type = models.CharField('文档类型', max_length=100, blank=True, null=True)
    policy_number = models.CharField('政策文号', max_length=100, blank=True, null=True)
    
    file_format = models.CharField('文件格式', max_length=20, default='html')
    file_path = models.FileField('文件路径', upload_to='crawled/', blank=True, null=True)
    
    content_hash = models.CharField('内容哈希', max_length=64, blank=True, null=True)
    is_duplicate = models.BooleanField('是否重复', default=False)
    related_policy = models.ForeignKey(
        'policies.Policy',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='crawl_documents',
        verbose_name='关联政策'
    )
    
    status = models.CharField('处理状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    error_message = models.TextField('错误信息', blank=True, null=True)
    
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    crawled_at = models.DateTimeField('爬取时间', auto_now_add=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '爬取文档'
        verbose_name_plural = '爬取文档'
        ordering = ['-crawled_at']
        indexes = [
            models.Index(fields=['url']),
            models.Index(fields=['content_hash']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.title} - {self.get_status_display()}"


class UrlQueue(models.Model):
    PRIORITY_CHOICES = [
        (1, '低'),
        (2, '中'),
        (3, '高'),
        (4, '紧急'),
    ]

    STATUS_CHOICES = [
        ('pending', '待爬取'),
        ('queued', '已入队'),
        ('crawling', '爬取中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('skipped', '已跳过'),
    ]

    source = models.ForeignKey(
        'policies.PolicySource',
        on_delete=models.CASCADE,
        related_name='url_queues',
        verbose_name='政策来源'
    )
    
    url = models.URLField('URL地址', unique=True)
    title = models.CharField('页面标题', max_length=500, blank=True, null=True)
    description = models.TextField('页面描述', blank=True, null=True)
    
    priority = models.IntegerField('优先级', choices=PRIORITY_CHOICES, default=2)
    depth = models.IntegerField('爬取深度', default=0)
    
    parent_url = models.URLField('父级URL', blank=True, null=True)
    anchor_text = models.CharField('锚点文本', max_length=500, blank=True, null=True)
    
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')
    last_crawled_at = models.DateTimeField('最后爬取时间', blank=True, null=True)
    crawl_count = models.IntegerField('爬取次数', default=0)
    
    error_message = models.TextField('错误信息', blank=True, null=True)
    retry_count = models.IntegerField('重试次数', default=0)
    max_retries = models.IntegerField('最大重试次数', default=3)
    
    is_important = models.BooleanField('是否重要', default=False)
    tags = models.JSONField('标签', default=list, blank=True, null=True)
    metadata = models.JSONField('元数据', default=dict, blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = 'URL队列'
        verbose_name_plural = 'URL队列'
        ordering = ['-priority', 'created_at']
        indexes = [
            models.Index(fields=['url']),
            models.Index(fields=['status']),
            models.Index(fields=['priority']),
        ]

    def __str__(self):
        return f"{self.url} - {self.get_status_display()}"


class CrawlSchedule(models.Model):
    FREQUENCY_CHOICES = [
        ('once', '一次性'),
        ('hourly', '每小时'),
        ('daily', '每天'),
        ('weekly', '每周'),
        ('monthly', '每月'),
    ]

    DAY_CHOICES = [
        (0, '周一'),
        (1, '周二'),
        (2, '周三'),
        (3, '周四'),
        (4, '周五'),
        (5, '周六'),
        (6, '周日'),
    ]

    name = models.CharField('计划名称', max_length=200)
    description = models.TextField('计划描述', blank=True, null=True)
    
    source = models.ForeignKey(
        'policies.PolicySource',
        on_delete=models.CASCADE,
        related_name='crawl_schedules',
        verbose_name='政策来源'
    )
    
    frequency = models.CharField('执行频率', max_length=20, choices=FREQUENCY_CHOICES, default='daily')
    scheduled_time = models.TimeField('计划时间', default='08:00:00')
    
    day_of_week = models.IntegerField('周几', choices=DAY_CHOICES, blank=True, null=True)
    day_of_month = models.IntegerField('每月几号', blank=True, null=True)
    
    start_date = models.DateField('开始日期', blank=True, null=True)
    end_date = models.DateField('结束日期', blank=True, null=True)
    
    is_active = models.BooleanField('是否启用', default=True)
    last_run_at = models.DateTimeField('最后执行时间', blank=True, null=True)
    next_run_at = models.DateTimeField('下次执行时间', blank=True, null=True)
    
    run_count = models.IntegerField('执行次数', default=0)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '爬取计划'
        verbose_name_plural = '爬取计划'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.get_frequency_display()}"
