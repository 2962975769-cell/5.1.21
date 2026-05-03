from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse

from .models import (
    CrawlTask, CrawlLog, CrawledDocument, UrlQueue, CrawlSchedule
)


class CrawlLogInline(admin.TabularInline):
    model = CrawlLog
    extra = 0
    fields = ('level', 'message', 'url', 'created_at')
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)


@admin.register(CrawlTask)
class CrawlTaskAdmin(admin.ModelAdmin):
    list_display = ('name', 'source', 'task_type', 'status', 'total_count', 
                    'success_count', 'failed_count', 'start_time', 'duration_display')
    list_filter = ('status', 'task_type', 'source', 'start_time', 'created_at')
    search_fields = ('name', 'description', 'error_message')
    readonly_fields = ('start_time', 'end_time', 'duration_seconds', 
                       'created_at', 'updated_at', 'total_count', 
                       'success_count', 'failed_count', 'new_policies_count',
                       'updated_policies_count')
    inlines = [CrawlLogInline]
    date_hierarchy = 'start_time'
    ordering = ('-created_at',)
    list_per_page = 20
    
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'description', 'source', 'task_type', 'trigger_by')
        }),
        ('执行状态', {
            'fields': ('status', 'start_time', 'end_time', 'duration_seconds')
        }),
        ('统计信息', {
            'fields': ('total_count', 'success_count', 'failed_count', 
                       'new_policies_count', 'updated_policies_count')
        }),
        ('URL信息', {
            'fields': ('urls_to_crawl', 'crawled_urls', 'failed_urls'),
            'classes': ('collapse',)
        }),
        ('错误信息', {
            'fields': ('error_message',),
            'classes': ('collapse',)
        }),
        ('系统信息', {
            'fields': ('created_at', 'updated_at', 'scheduled_time'),
            'classes': ('collapse',)
        }),
    )
    
    def duration_display(self, obj):
        if obj.duration_seconds:
            minutes = obj.duration_seconds // 60
            seconds = obj.duration_seconds % 60
            return f'{minutes}分{seconds}秒'
        return '-'
    duration_display.short_description = '执行时长'
    
    actions = ['retry_task', 'cancel_task']
    
    def retry_task(self, request, queryset):
        from .tasks import retry_failed_task
        count = 0
        for task in queryset.filter(status__in=['failed', 'cancelled']):
            retry_failed_task.delay(task.id)
            count += 1
        self.message_user(request, f'已为 {count} 个任务提交重试请求')
    retry_task.short_description = '重试选中的失败任务'
    
    def cancel_task(self, request, queryset):
        updated = queryset.filter(status__in=['pending', 'running']).update(
            status='cancelled'
        )
        self.message_user(request, f'已取消 {updated} 个任务')
    cancel_task.short_description = '取消选中的任务'


@admin.register(CrawlLog)
class CrawlLogAdmin(admin.ModelAdmin):
    list_display = ('level', 'message_short', 'task', 'source', 'url', 'created_at')
    list_filter = ('level', 'source', 'created_at')
    search_fields = ('message', 'error_details', 'stack_trace', 'url')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    list_per_page = 50
    
    def message_short(self, obj):
        return obj.message[:100] + '...' if len(obj.message) > 100 else obj.message
    message_short.short_description = '日志内容'


@admin.register(CrawledDocument)
class CrawledDocumentAdmin(admin.ModelAdmin):
    list_display = ('title_short', 'source', 'status', 'publish_date', 
                    'is_duplicate', 'related_policy', 'crawled_at')
    list_filter = ('status', 'is_duplicate', 'source', 'publish_date', 'crawled_at')
    search_fields = ('title', 'summary', 'content', 'url', 'policy_number')
    readonly_fields = ('content_hash', 'crawled_at', 'created_at', 'updated_at')
    raw_id_fields = ('task', 'source', 'related_policy')
    date_hierarchy = 'crawled_at'
    ordering = ('-crawled_at',)
    list_per_page = 20
    
    def title_short(self, obj):
        return obj.title[:80] + '...' if obj.title and len(obj.title) > 80 else obj.title or '-'
    title_short.short_description = '标题'
    
    actions = ['create_policy_from_document', 'mark_as_duplicate']
    
    def create_policy_from_document(self, request, queryset):
        from policies.models import Policy, PolicyCategory
        count = 0
        for doc in queryset.filter(status='completed', related_policy__isnull=True):
            try:
                category, _ = PolicyCategory.objects.get_or_create(
                    name='未分类',
                    defaults={'code': 'uncategorized'}
                )
                
                policy = Policy.objects.create(
                    title=doc.title or '未命名政策',
                    summary=doc.summary[:500] if doc.summary else '',
                    content=doc.content or doc.title or '',
                    source=doc.source,
                    category=category,
                    publish_date=doc.publish_date,
                    policy_number=doc.policy_number,
                    url=doc.url,
                    status='draft'
                )
                
                doc.related_policy = policy
                doc.save(update_fields=['related_policy'])
                count += 1
            except Exception as e:
                import logging
                logger = logging.getLogger('crawler')
                logger.error(f"创建政策失败: {e}")
        
        self.message_user(request, f'成功创建 {count} 条政策记录')
    create_policy_from_document.short_description = '从选中文档创建政策'
    
    def mark_as_duplicate(self, request, queryset):
        updated = queryset.update(is_duplicate=True)
        self.message_user(request, f'已标记 {updated} 个文档为重复')
    mark_as_duplicate.short_description = '标记为重复文档'


@admin.register(UrlQueue)
class UrlQueueAdmin(admin.ModelAdmin):
    list_display = ('url_short', 'source', 'status', 'priority', 'crawl_count', 'created_at')
    list_filter = ('status', 'priority', 'source', 'is_important', 'created_at')
    search_fields = ('url', 'title', 'description', 'anchor_text')
    readonly_fields = ('last_crawled_at', 'created_at', 'updated_at')
    raw_id_fields = ('source',)
    date_hierarchy = 'created_at'
    ordering = ('-priority', '-created_at',)
    list_per_page = 50
    
    def url_short(self, obj):
        return obj.url[:60] + '...' if len(obj.url) > 60 else obj.url
    url_short.short_description = 'URL'
    
    actions = ['mark_for_crawl', 'skip_urls', 'reset_urls']
    
    def mark_for_crawl(self, request, queryset):
        updated = queryset.update(
            status='pending',
            retry_count=0
        )
        self.message_user(request, f'已标记 {updated} 个URL待爬取')
    mark_for_crawl.short_description = '标记为待爬取'
    
    def skip_urls(self, request, queryset):
        updated = queryset.update(status='skipped')
        self.message_user(request, f'已跳过 {updated} 个URL')
    skip_urls.short_description = '跳过选中的URL'
    
    def reset_urls(self, request, queryset):
        updated = queryset.update(
            status='pending',
            crawl_count=0,
            retry_count=0,
            last_crawled_at=None
        )
        self.message_user(request, f'已重置 {updated} 个URL')
    reset_urls.short_description = '重置选中的URL'


@admin.register(CrawlSchedule)
class CrawlScheduleAdmin(admin.ModelAdmin):
    list_display = ('name', 'source', 'frequency', 'scheduled_time', 
                    'is_active', 'last_run_at', 'run_count')
    list_filter = ('frequency', 'is_active', 'source', 'last_run_at', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('last_run_at', 'run_count', 'created_at', 'updated_at')
    raw_id_fields = ('source',)
    date_hierarchy = 'last_run_at'
    ordering = ('-created_at',)
    
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'description', 'source')
        }),
        ('调度配置', {
            'fields': ('frequency', 'scheduled_time', 'day_of_week', 'day_of_month')
        }),
        ('时间范围', {
            'fields': ('start_date', 'end_date'),
            'classes': ('collapse',)
        }),
        ('运行状态', {
            'fields': ('is_active', 'last_run_at', 'next_run_at', 'run_count'),
            'classes': ('collapse',)
        }),
        ('系统信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['enable_schedules', 'disable_schedules', 'trigger_schedule']
    
    def enable_schedules(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'已启用 {updated} 个调度计划')
    enable_schedules.short_description = '启用选中的调度计划'
    
    def disable_schedules(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'已禁用 {updated} 个调度计划')
    disable_schedules.short_description = '禁用选中的调度计划'
    
    def trigger_schedule(self, request, queryset):
        from .tasks import execute_crawl_task
        from .task_processor import ScheduleManager
        
        count = 0
        for schedule in queryset.filter(is_active=True):
            task = ScheduleManager.create_task_from_schedule(schedule)
            if task:
                execute_crawl_task.delay(task.id)
                count += 1
        
        self.message_user(request, f'已触发 {count} 个调度计划')
    trigger_schedule.short_description = '立即触发选中的调度计划'
