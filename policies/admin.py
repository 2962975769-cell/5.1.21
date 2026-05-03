from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse

from .models import (
    PolicySource, PolicyCategory, Policy, PolicyClause, PolicyRule,
    PolicyTag, PolicyAnalysis
)


class PolicyClauseInline(admin.TabularInline):
    model = PolicyClause
    extra = 0
    fields = ('clause_number', 'title', 'importance_score', 'created_at')
    readonly_fields = ('created_at',)


class PolicyRuleInline(admin.TabularInline):
    model = PolicyRule
    extra = 0
    fields = ('rule_type', 'rule_name', 'is_active', 'priority', 'effective_date')
    readonly_fields = ('created_at',)


@admin.register(PolicySource)
class PolicySourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'url', 'enabled', 'crawl_frequency_minutes', 'last_crawl_time', 'created_at')
    list_filter = ('enabled', 'created_at')
    search_fields = ('name', 'url', 'description')
    readonly_fields = ('last_crawl_time', 'created_at', 'updated_at')
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'url', 'description')
        }),
        ('爬取配置', {
            'fields': ('enabled', 'crawl_frequency_minutes')
        }),
        ('系统信息', {
            'fields': ('last_crawl_time', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['enable_sources', 'disable_sources', 'trigger_crawl']
    
    def enable_sources(self, request, queryset):
        updated = queryset.update(enabled=True)
        self.message_user(request, f'成功启用 {updated} 个政策来源')
    enable_sources.short_description = '启用选中的政策来源'
    
    def disable_sources(self, request, queryset):
        updated = queryset.update(enabled=False)
        self.message_user(request, f'成功禁用 {updated} 个政策来源')
    disable_sources.short_description = '禁用选中的政策来源'
    
    def trigger_crawl(self, request, queryset):
        from crawler.tasks import manual_crawl
        for source in queryset:
            manual_crawl.delay(source.id, request.user.id)
        self.message_user(request, f'已为 {queryset.count()} 个政策来源触发爬取任务')
    trigger_crawl.short_description = '触发选中来源的爬取任务'


@admin.register(PolicyCategory)
class PolicyCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'parent', 'policy_count', 'created_at')
    list_filter = ('parent', 'created_at')
    search_fields = ('name', 'code', 'description')
    readonly_fields = ('created_at', 'updated_at')
    
    def policy_count(self, obj):
        return obj.policies.count()
    policy_count.short_description = '政策数量'


@admin.register(Policy)
class PolicyAdmin(admin.ModelAdmin):
    list_display = ('title', 'policy_number', 'source', 'category', 'publish_date', 
                    'is_important', 'status', 'views_count', 'created_at')
    list_filter = ('status', 'is_important', 'category', 'source', 'publish_date', 'created_at')
    search_fields = ('title', 'summary', 'content', 'policy_number', 'region')
    readonly_fields = ('views_count', 'created_at', 'updated_at')
    inlines = [PolicyClauseInline, PolicyRuleInline]
    date_hierarchy = 'publish_date'
    ordering = ('-publish_date', '-created_at')
    list_per_page = 20
    
    fieldsets = (
        ('基本信息', {
            'fields': ('title', 'policy_number', 'summary', 'content')
        }),
        ('来源与分类', {
            'fields': ('source', 'category', 'tags')
        }),
        ('时间与区域', {
            'fields': ('publish_date', 'effective_date', 'expire_date', 'region')
        }),
        ('状态与链接', {
            'fields': ('status', 'is_important', 'url', 'file_path')
        }),
        ('系统信息', {
            'fields': ('views_count', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['mark_important', 'mark_unimportant', 'publish_policies', 'archive_policies',
               'run_nlp_analysis', 'generate_risk_assessment']
    
    def mark_important(self, request, queryset):
        updated = queryset.update(is_important=True)
        self.message_user(request, f'成功标记 {updated} 条政策为重要')
    mark_important.short_description = '标记为重要政策'
    
    def mark_unimportant(self, request, queryset):
        updated = queryset.update(is_important=False)
        self.message_user(request, f'成功取消标记 {updated} 条政策为重要')
    mark_unimportant.short_description = '取消重要政策标记'
    
    def publish_policies(self, request, queryset):
        updated = queryset.update(status='published')
        self.message_user(request, f'成功发布 {updated} 条政策')
    publish_policies.short_description = '发布选中政策'
    
    def archive_policies(self, request, queryset):
        updated = queryset.update(status='archived')
        self.message_user(request, f'成功归档 {updated} 条政策')
    archive_policies.short_description = '归档选中政策'
    
    def run_nlp_analysis(self, request, queryset):
        from nlp_parser.tasks import process_policy_full_async
        for policy in queryset:
            process_policy_full_async.delay(policy.id)
        self.message_user(request, f'已为 {queryset.count()} 条政策提交NLP分析任务')
    run_nlp_analysis.short_description = '运行NLP分析'
    
    def generate_risk_assessment(self, request, queryset):
        from risk_engine.tasks import generate_policy_alerts
        for policy in queryset:
            generate_policy_alerts.delay(policy.id)
        self.message_user(request, f'已为 {queryset.count()} 条政策提交风险预警生成任务')
    generate_risk_assessment.short_description = '生成风险预警'


@admin.register(PolicyClause)
class PolicyClauseAdmin(admin.ModelAdmin):
    list_display = ('policy_title', 'clause_number', 'title', 'importance_score', 'extracted_at')
    list_filter = ('extracted_at', 'created_at')
    search_fields = ('policy__title', 'title', 'content')
    readonly_fields = ('extracted_at', 'created_at', 'updated_at')
    raw_id_fields = ('policy',)
    
    def policy_title(self, obj):
        return obj.policy.title if obj.policy else '-'
    policy_title.short_description = '所属政策'
    policy_title.admin_order_field = 'policy__title'


@admin.register(PolicyRule)
class PolicyRuleAdmin(admin.ModelAdmin):
    list_display = ('rule_name', 'rule_type', 'policy_title', 'is_active', 'priority', 
                    'effective_date', 'created_at')
    list_filter = ('rule_type', 'is_active', 'effective_date', 'created_at')
    search_fields = ('rule_name', 'rule_description', 'policy__title')
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('policy', 'clause')
    date_hierarchy = 'effective_date'
    
    def policy_title(self, obj):
        return obj.policy.title if obj.policy else '-'
    policy_title.short_description = '所属政策'
    policy_title.admin_order_field = 'policy__title'


@admin.register(PolicyTag)
class PolicyTagAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'category', 'policy_count', 'importance_score', 'created_at')
    list_filter = ('category', 'created_at')
    search_fields = ('name', 'code', 'description')
    readonly_fields = ('created_at', 'updated_at')
    filter_horizontal = ('policies',)
    
    def policy_count(self, obj):
        return obj.policies.count()
    policy_count.short_description = '关联政策数'


@admin.register(PolicyAnalysis)
class PolicyAnalysisAdmin(admin.ModelAdmin):
    list_display = ('policy_title', 'analysis_type', 'confidence_score', 'analyzed_by', 'analyzed_at')
    list_filter = ('analysis_type', 'analyzed_at', 'created_at')
    search_fields = ('policy__title', 'summary', 'risk_assessment', 'opportunity_assessment')
    readonly_fields = ('analyzed_at', 'created_at', 'updated_at')
    raw_id_fields = ('policy', 'analyzed_by')
    date_hierarchy = 'analyzed_at'
    
    def policy_title(self, obj):
        return obj.policy.title if obj.policy else '-'
    policy_title.short_description = '所属政策'
    policy_title.admin_order_field = 'policy__title'
